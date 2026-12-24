# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Unit/contract tests for the instance-level Slack OAuth integration."""

import pytest
from django.core.cache import cache
from django.utils import timezone

from plane.db.models import User
from plane.license.models import Instance, InstanceAdmin, SlackIntegration
from plane.license.utils.encryption import decrypt_data
from plane.license.utils.slack import SlackIntegrationError, SlackOAuthStateError, create_oauth_state

STATUS_URL = "/api/instances/integrations/slack/"
AUTHORIZE_URL = "/api/instances/integrations/slack/authorize/"
CALLBACK_URL = "/api/instances/integrations/slack/callback/"
DISCONNECT_URL = "/api/instances/integrations/slack/disconnect/"


@pytest.fixture(autouse=True)
def clear_slack_env(monkeypatch):
    """Keep tests deterministic regardless of the developer's local .env."""
    for name in ("SLACK_CLIENT_ID", "SLACK_CLIENT_SECRET", "SLACK_REDIRECT_URI", "SLACK_OAUTH_SCOPES"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def instance(db):
    return Instance.objects.create(
        instance_name="Test Instance",
        instance_id="test-instance-id",
        current_version="1.0.0",
        last_checked_at=timezone.now(),
        domain="http://localhost:6789",
    )


@pytest.fixture
def instance_admin(db, instance, create_user):
    InstanceAdmin.objects.create(instance=instance, user=create_user, role=20, is_verified=True)
    return create_user


@pytest.fixture
def other_user(db):
    return User.objects.create(email="not-an-admin@plane.so", first_name="Not", last_name="Admin")


@pytest.fixture
def slack_env(monkeypatch, settings):
    # The helpers prefer process env over Django settings, and the test env file
    # already defines WEB_URL, so set it explicitly for a deterministic value.
    settings.WEB_URL = "http://localhost:6789"
    monkeypatch.setenv("WEB_URL", "http://localhost:6789")
    monkeypatch.setenv("SLACK_CLIENT_ID", "test-client-id")
    monkeypatch.setenv("SLACK_CLIENT_SECRET", "test-client-secret")
    monkeypatch.delenv("SLACK_REDIRECT_URI", raising=False)
    monkeypatch.delenv("SLACK_OAUTH_SCOPES", raising=False)
    cache.clear()
    return settings


def _token_payload(workspace_id="T123", workspace_name="Acme", access_token="xoxb-secret-token"):
    return {
        "ok": True,
        "access_token": access_token,
        "token_type": "bot",
        "scope": "channels:read,chat:write",
        "bot_user_id": "U_BOT",
        "app_id": "A123",
        "team": {"id": workspace_id, "name": workspace_name},
        "authed_user": {"id": "U_USER"},
        "expires_in": 3600,
        "refresh_token": "xoxe-refresh-token",
    }


def _create_integration(instance, user, workspace_name="Acme"):
    integration = SlackIntegration(instance=instance)
    integration.mark_connected(_token_payload(workspace_name=workspace_name), user)
    integration.save(created_by_id=user.id)
    return integration


class TestSlackAuthorizationBoundaries:
    @pytest.mark.django_db
    def test_status_denied_for_anonymous_and_non_admins(self, api_client, instance, other_user):
        response = api_client.get(STATUS_URL)
        assert response.status_code in (401, 403)

        api_client.force_authenticate(user=other_user)
        response = api_client.get(STATUS_URL)
        assert response.status_code == 403

    @pytest.mark.django_db
    def test_status_available_to_instance_admin(self, api_client, instance_admin):
        api_client.force_authenticate(user=instance_admin)
        response = api_client.get(STATUS_URL)
        assert response.status_code == 200
        body = response.json()
        assert body["connected"] is False
        assert body["configured"] is False

    @pytest.mark.django_db
    def test_authorize_and_disconnect_denied_for_non_admin(self, api_client, instance, other_user):
        api_client.force_authenticate(user=other_user)
        assert api_client.post(AUTHORIZE_URL).status_code == 403
        assert api_client.delete(DISCONNECT_URL).status_code == 403


class TestSlackAuthorize:
    @pytest.mark.django_db
    def test_requires_credentials(self, api_client, instance_admin):
        api_client.force_authenticate(user=instance_admin)
        response = api_client.post(AUTHORIZE_URL)
        assert response.status_code == 400
        assert "not configured" in response.json()["error"].lower()

    @pytest.mark.django_db
    def test_returns_real_slack_authorize_url_with_redirect(self, api_client, instance_admin, slack_env):
        api_client.force_authenticate(user=instance_admin)
        response = api_client.post(AUTHORIZE_URL)
        assert response.status_code == 200
        body = response.json()
        assert body["authorize_url"].startswith("https://slack.com/oauth/v2/authorize?")
        assert "state=" in body["authorize_url"]
        assert "redirect_uri=" in body["authorize_url"]
        assert body["redirect_uri"] == "http://localhost:6789/api/instances/integrations/slack/callback/"


class TestOAuthState:
    @pytest.mark.django_db
    def test_state_is_single_use(self, instance_admin, instance):
        state = create_oauth_state(instance_admin.id, instance.id)
        from plane.license.utils.slack import consume_oauth_state

        payload = consume_oauth_state(state)
        assert payload["uid"] == str(instance_admin.id)
        assert payload["iid"] == str(instance.id)

        with pytest.raises(SlackOAuthStateError):
            consume_oauth_state(state)

    @pytest.mark.django_db
    def test_tampered_state_is_rejected(self, instance_admin, instance):
        from plane.license.utils.slack import consume_oauth_state

        state = create_oauth_state(instance_admin.id, instance.id)
        with pytest.raises(SlackOAuthStateError):
            consume_oauth_state(f"{state}tampered")


class TestSlackCallback:
    @pytest.mark.django_db
    def test_rejects_invalid_state_without_contacting_slack(self, api_client, monkeypatch):
        called = {"exchange": False}

        def fake_exchange(code):
            called["exchange"] = True
            return _token_payload()

        monkeypatch.setattr("plane.license.api.views.slack.exchange_code_for_token", fake_exchange)

        response = api_client.get(CALLBACK_URL, {"code": "abc", "state": "not-a-valid-state"})
        assert response.status_code == 200
        assert "invalid" in response.content.decode().lower()
        assert called["exchange"] is False
        assert SlackIntegration.objects.count() == 0

    @pytest.mark.django_db
    def test_connection_persists_encrypted_tokens_and_is_single_use(
        self, api_client, instance_admin, instance, slack_env, monkeypatch
    ):
        monkeypatch.setattr(
            "plane.license.api.views.slack.exchange_code_for_token",
            lambda code: _token_payload(access_token="xoxb-real-access-secret"),
        )
        state = create_oauth_state(instance_admin.id, instance.id)

        response = api_client.get(CALLBACK_URL, {"code": "abc", "state": state})
        html = response.content.decode()
        assert response.status_code == 200
        assert "slack connected" in html.lower()

        assert SlackIntegration.objects.count() == 1
        integration = SlackIntegration.objects.get()
        assert integration.is_active is True
        assert integration.workspace_id == "T123"
        assert integration.workspace_name == "Acme"
        assert integration.access_token != "xoxb-real-access-secret"
        assert decrypt_data(integration.access_token) == "xoxb-real-access-secret"
        assert integration.refresh_token != "xoxe-refresh-token"
        assert decrypt_data(integration.refresh_token) == "xoxe-refresh-token"
        assert integration.connected_by_id == instance_admin.id

        # Replaying the same state must not create a second connection.
        replay = api_client.get(CALLBACK_URL, {"code": "abc", "state": state})
        assert replay.status_code == 200
        assert "already used" in replay.content.decode().lower() or "expired" in replay.content.decode().lower()
        assert SlackIntegration.objects.count() == 1

    @pytest.mark.django_db
    def test_reconnect_updates_the_same_row(
        self, api_client, instance_admin, instance, slack_env, monkeypatch
    ):
        monkeypatch.setattr(
            "plane.license.api.views.slack.exchange_code_for_token",
            lambda code: _token_payload(workspace_id="T123", workspace_name="Acme"),
        )
        first_state = create_oauth_state(instance_admin.id, instance.id)
        api_client.get(CALLBACK_URL, {"code": "one", "state": first_state})

        monkeypatch.setattr(
            "plane.license.api.views.slack.exchange_code_for_token",
            lambda code: _token_payload(workspace_id="T999", workspace_name="New Workspace"),
        )
        second_state = create_oauth_state(instance_admin.id, instance.id)
        api_client.get(CALLBACK_URL, {"code": "two", "state": second_state})

        assert SlackIntegration.objects.count() == 1
        integration = SlackIntegration.objects.get()
        assert integration.workspace_id == "T999"
        assert integration.workspace_name == "New Workspace"

    @pytest.mark.django_db
    def test_rejects_admin_who_lost_permission(
        self, api_client, instance_admin, instance, slack_env, monkeypatch
    ):
        called = {"exchange": False}

        def fake_exchange(code):
            called["exchange"] = True
            return _token_payload()

        monkeypatch.setattr("plane.license.api.views.slack.exchange_code_for_token", fake_exchange)
        state = create_oauth_state(instance_admin.id, instance.id)
        InstanceAdmin.objects.filter(instance=instance, user=instance_admin).delete()

        response = api_client.get(CALLBACK_URL, {"code": "abc", "state": state})
        assert response.status_code == 200
        assert "permission" in response.content.decode().lower()
        assert called["exchange"] is False
        assert SlackIntegration.objects.count() == 0

    @pytest.mark.django_db
    def test_provider_failure_does_not_persist(self, api_client, instance_admin, instance, slack_env, monkeypatch):
        def failing_exchange(code):
            raise SlackIntegrationError("Slack could not complete the authorization (invalid_code).")

        monkeypatch.setattr("plane.license.api.views.slack.exchange_code_for_token", failing_exchange)
        state = create_oauth_state(instance_admin.id, instance.id)

        response = api_client.get(CALLBACK_URL, {"code": "abc", "state": state})
        assert response.status_code == 200
        assert "invalid_code" in response.content.decode()
        assert SlackIntegration.objects.count() == 0

    @pytest.mark.django_db
    def test_status_never_exposes_tokens(self, api_client, instance_admin, instance):
        _create_integration(instance, instance_admin)
        api_client.force_authenticate(user=instance_admin)

        response = api_client.get(STATUS_URL)
        assert response.status_code == 200
        body = response.json()
        assert body["connected"] is True
        assert body["workspace_name"] == "Acme"
        assert "access_token" not in body
        assert "refresh_token" not in body
        assert "xoxb" not in response.content.decode()


class TestSlackDisconnect:
    @pytest.mark.django_db
    def test_disconnect_revokes_and_clears_tokens(self, api_client, instance_admin, instance, monkeypatch):
        integration = _create_integration(instance, instance_admin)
        received = {"token": None}

        def fake_revoke(token):
            received["token"] = token
            return True

        monkeypatch.setattr("plane.license.api.views.slack.revoke_token", fake_revoke)
        api_client.force_authenticate(user=instance_admin)

        response = api_client.delete(DISCONNECT_URL)
        assert response.status_code == 200
        assert response.json() == {"disconnected": True, "revoked": True}
        assert received["token"] == "xoxb-secret-token"

        integration.refresh_from_db()
        assert integration.access_token == ""
        assert integration.refresh_token == ""
        assert integration.is_active is False
        assert integration.workspace_id == ""
        assert integration.workspace_name == ""

    @pytest.mark.django_db
    def test_disconnect_still_clears_when_revocation_fails(
        self, api_client, instance_admin, instance, monkeypatch
    ):
        integration = _create_integration(instance, instance_admin)

        def failing_revoke(token):
            raise SlackIntegrationError("Slack could not be reached.")

        monkeypatch.setattr("plane.license.api.views.slack.revoke_token", failing_revoke)
        api_client.force_authenticate(user=instance_admin)

        response = api_client.delete(DISCONNECT_URL)
        assert response.status_code == 200
        assert response.json() == {"disconnected": True, "revoked": False}

        integration.refresh_from_db()
        assert integration.access_token == ""
        assert integration.is_active is False

    @pytest.mark.django_db
    def test_disconnect_is_idempotent(self, api_client, instance_admin, instance):
        api_client.force_authenticate(user=instance_admin)
        response = api_client.delete(DISCONNECT_URL)
        assert response.status_code == 200
        assert response.json() == {"disconnected": True, "revoked": False}


class TestSlackModel:
    @pytest.mark.django_db
    def test_tokens_are_encrypted_at_rest(self, instance, instance_admin):
        integration = _create_integration(instance, instance_admin)
        integration.refresh_from_db()
        assert integration.access_token.startswith("gAAAA")
        assert integration.refresh_token.startswith("gAAAA")
        assert decrypt_data(integration.access_token) == "xoxb-secret-token"

    @pytest.mark.django_db
    def test_clear_tokens_removes_sensitive_state(self, instance, instance_admin):
        integration = _create_integration(instance, instance_admin)
        integration.clear_tokens()
        assert integration.access_token == ""
        assert integration.refresh_token == ""
        assert integration.is_active is False
