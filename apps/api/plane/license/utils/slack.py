# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Slack OAuth helpers for the instance-level God Mode integration.

All credentials are read from the environment. The helper validates every
outbound URL against Slack's host, never follows redirects, and keeps OAuth
state short-lived, signed and single-use.
"""

# Python imports
import json
import os
import secrets
from datetime import timedelta
from urllib.parse import urlencode, urlparse

# Django imports
from django.conf import settings
from django.core.cache import cache
from django.core import signing
from django.utils import timezone

# Third party imports
import requests

SLACK_AUTHORIZE_URL = "https://slack.com/oauth/v2/authorize"
SLACK_TOKEN_URL = "https://slack.com/api/oauth.v2.access"
SLACK_REVOKE_URL = "https://slack.com/api/auth.revoke"
SLACK_API_HOST = "slack.com"

DEFAULT_SCOPES = ["channels:read", "groups:read", "chat:write", "users:read", "links:read"]

STATE_TTL_SECONDS = 600
STATE_CACHE_PREFIX = "slack_oauth_state:"
STATE_SIGNING_SALT = "plane.slack.oauth.state"

REFRESH_LEEWAY_SECONDS = 120
REQUEST_TIMEOUT_SECONDS = 15


class SlackIntegrationError(Exception):
    """User-safe error raised when Slack integration work cannot continue."""


class SlackConfigurationError(SlackIntegrationError):
    """Raised when Slack OAuth credentials are missing or invalid."""


class SlackOAuthStateError(SlackIntegrationError):
    """Raised when an OAuth state is missing, expired, forged or reused."""


def _env(name, default=""):
    # Prefer the process environment so tests and operators can override values
    # without rebuilding settings, then fall back to Django settings.
    value = os.environ.get(name)
    if value is None:
        value = getattr(settings, name, None)
    if value is None:
        value = default
    return value.strip() if isinstance(value, str) else (value or "")


def get_client_id():
    return _env("SLACK_CLIENT_ID")


def get_client_secret():
    return _env("SLACK_CLIENT_SECRET")


def is_slack_configured():
    return bool(get_client_id() and get_client_secret())


def get_scopes():
    configured = _env("SLACK_OAUTH_SCOPES")
    if configured:
        return [scope.strip() for scope in configured.split(",") if scope.strip()]
    return list(DEFAULT_SCOPES)


def get_redirect_uri():
    configured = _env("SLACK_REDIRECT_URI")
    if configured:
        return configured
    web_url = _env("WEB_URL")
    if not web_url:
        raise SlackConfigurationError("Slack OAuth is not configured: WEB_URL is missing.")
    return f"{web_url.rstrip('/')}/api/instances/integrations/slack/callback/"


def get_admin_origin():
    """Return the trusted origin used to post OAuth results back to the admin UI."""
    candidate = _env("ADMIN_BASE_URL") or _env("WEB_URL")
    if not candidate:
        return ""
    parsed = urlparse(candidate)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return ""
    return f"{parsed.scheme}://{parsed.netloc}"


# ---------------------------------------------------------------------------
# OAuth state
# ---------------------------------------------------------------------------


def create_oauth_state(user_id, instance_id):
    """Create a signed, expiring, single-use OAuth state value."""
    nonce = secrets.token_urlsafe(32)
    payload = {
        "nonce": nonce,
        "uid": str(user_id),
        "iid": str(instance_id),
    }
    cache.set(f"{STATE_CACHE_PREFIX}{nonce}", str(user_id), timeout=STATE_TTL_SECONDS)
    return signing.dumps(payload, salt=STATE_SIGNING_SALT, compress=True)


def consume_oauth_state(state):
    """Validate a signed state once, returning its payload.

    The cache entry is removed before the payload is trusted so a replayed
    callback cannot be consumed a second time even if it arrives concurrently.
    """
    if not state:
        raise SlackOAuthStateError("The Slack authorization state is missing.")

    try:
        payload = signing.loads(state, salt=STATE_SIGNING_SALT, max_age=STATE_TTL_SECONDS)
    except signing.SignatureExpired as exc:
        raise SlackOAuthStateError("The Slack authorization state has expired.") from exc
    except signing.BadSignature as exc:
        raise SlackOAuthStateError("The Slack authorization state is invalid.") from exc

    if not isinstance(payload, dict):
        raise SlackOAuthStateError("The Slack authorization state is invalid.")

    nonce = payload.get("nonce")
    user_id = payload.get("uid")
    if not nonce or not user_id:
        raise SlackOAuthStateError("The Slack authorization state is invalid.")

    cache_key = f"{STATE_CACHE_PREFIX}{nonce}"
    cached_user_id = cache.get(cache_key)
    if cached_user_id is None:
        raise SlackOAuthStateError("The Slack authorization state has expired or was already used.")

    # Claim the state. Redis DELETE returns whether the key existed, which makes
    # this the single-use guard; a missing entry means it was already consumed.
    deleted = cache.delete(cache_key)
    if deleted is False:
        raise SlackOAuthStateError("The Slack authorization state has expired or was already used.")

    if str(cached_user_id) != str(user_id):
        raise SlackOAuthStateError("The Slack authorization state is invalid.")

    return payload


# ---------------------------------------------------------------------------
# Slack API calls
# ---------------------------------------------------------------------------


def _safe_request(method, url, **kwargs):
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname != SLACK_API_HOST:
        raise SlackIntegrationError("The Slack request URL is not allowed.")
    kwargs.setdefault("timeout", REQUEST_TIMEOUT_SECONDS)
    kwargs["allow_redirects"] = False
    try:
        return requests.request(method, url, **kwargs)
    except requests.RequestException as exc:
        raise SlackIntegrationError("Slack could not be reached. Try again shortly.") from exc


def _parse_slack_response(response, action):
    try:
        payload = response.json()
    except ValueError as exc:
        raise SlackIntegrationError(f"Slack returned an invalid response while trying to {action}.") from exc

    if response.status_code >= 400 or not isinstance(payload, dict):
        raise SlackIntegrationError(f"Slack could not {action}. Try again shortly.")

    if not payload.get("ok"):
        code = str(payload.get("error") or "unknown_error")
        # Slack error codes are not secrets, but keep the message bounded and
        # free of provider internals.
        code = "".join(char for char in code if char.isalnum() or char in ("_", "-"))[:64]
        raise SlackIntegrationError(f"Slack could not {action} ({code}).")

    return payload


def _require_credentials():
    client_id = get_client_id()
    client_secret = get_client_secret()
    if not client_id or not client_secret:
        raise SlackConfigurationError(
            "Slack OAuth is not configured. Set SLACK_CLIENT_ID and SLACK_CLIENT_SECRET."
        )
    return client_id, client_secret


def build_authorize_url(state):
    client_id, _ = _require_credentials()
    params = {
        "client_id": client_id,
        "scope": ",".join(get_scopes()),
        "redirect_uri": get_redirect_uri(),
        "state": state,
        "response_type": "code",
    }
    return f"{SLACK_AUTHORIZE_URL}?{urlencode(params)}"


def exchange_code_for_token(code):
    client_id, client_secret = _require_credentials()
    if not code:
        raise SlackIntegrationError("Slack did not return an authorization code.")
    response = _safe_request(
        "POST",
        SLACK_TOKEN_URL,
        data={
            "client_id": client_id,
            "client_secret": client_secret,
            "code": code,
            "redirect_uri": get_redirect_uri(),
        },
        headers={"Accept": "application/json"},
    )
    payload = _parse_slack_response(response, "complete the authorization")
    if not payload.get("access_token"):
        raise SlackIntegrationError("Slack did not return an access token.")
    return payload


def refresh_access_token(refresh_token):
    client_id, client_secret = _require_credentials()
    if not refresh_token:
        raise SlackIntegrationError("The Slack connection cannot be refreshed.")
    response = _safe_request(
        "POST",
        SLACK_TOKEN_URL,
        data={
            "client_id": client_id,
            "client_secret": client_secret,
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
        },
        headers={"Accept": "application/json"},
    )
    payload = _parse_slack_response(response, "refresh the authorization")
    if not payload.get("access_token"):
        raise SlackIntegrationError("Slack did not return a refreshed access token.")
    return payload


def revoke_token(token):
    """Best-effort token revocation. Returns True when Slack accepted it."""
    if not token:
        return False
    response = _safe_request(
        "POST",
        SLACK_REVOKE_URL,
        data={"token": token},
        headers={"Accept": "application/json"},
    )
    try:
        payload = response.json()
    except ValueError:
        return False
    if payload.get("ok"):
        return True
    # A token that Slack already considers revoked is effectively disconnected.
    return payload.get("error") in ("token_revoked", "invalid_auth")


def ensure_valid_token(integration):
    """Return a usable access token, refreshing it shortly before expiry."""
    token = integration.get_access_token()
    if not token:
        raise SlackIntegrationError("Slack is not connected.")

    expires_at = integration.token_expires_at
    if expires_at and expires_at - timezone.now() <= timedelta(seconds=REFRESH_LEEWAY_SECONDS):
        refresh_token = integration.get_refresh_token()
        if not refresh_token:
            raise SlackIntegrationError("The Slack connection has expired. Reconnect Slack.")
        payload = refresh_access_token(refresh_token)
        integration.apply_refresh(payload)
        integration.last_error = ""
        integration.save(
            update_fields=[
                "access_token",
                "refresh_token",
                "token_expires_at",
                "last_refreshed_at",
                "last_error",
                "updated_at",
            ]
        )
        token = integration.get_access_token()

    return token


def slack_error_message(exc):
    """Return a safe, user-facing message for any integration failure."""
    if isinstance(exc, SlackIntegrationError):
        return str(exc)
    return "The Slack request could not be completed."


def build_callback_html(success, message, origin):
    """Render the popup callback page.

    The result is only posted to the configured admin origin, never ``*``. If no
    trusted origin is configured the page simply closes and the admin UI falls
    back to refreshing the status when the popup closes.
    """
    safe_message = json.dumps(message)
    escaped_message = (
        safe_message.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    )
    post_message = ""
    if origin:
        post_message = (
            "if(window.opener){window.opener.postMessage("
            f"{{source:'plane-slack-oauth',success:{str(bool(success)).lower()},message:{escaped_message}}},"
            f"{json.dumps(origin)});}}"
        )
    return (
        "<!doctype html><html><head><meta charset=\"utf-8\"><title>Slack authorization</title></head>"
        "<body style=\"font-family:system-ui,sans-serif;padding:24px;color:#111\">"
        f"<p>{_escape(message)}</p><p id=\"status\">You can close this window.</p>"
        f"<script>{post_message}window.close();</script></body></html>"
    )


def _escape(value):
    return (
        str(value)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&#39;")
    )
