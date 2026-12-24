# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Instance-scoped Slack OAuth endpoints for the God Mode authentication page."""

# Django imports
from django.core.exceptions import ValidationError
from django.http import HttpResponse

# Third party imports
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

# Module imports
from plane.license.api.serializers import SlackIntegrationStatusSerializer
from plane.license.models import Instance, InstanceAdmin, SlackIntegration
from plane.license.utils.slack import (
    SlackConfigurationError,
    SlackIntegrationError,
    SlackOAuthStateError,
    build_authorize_url,
    build_callback_html,
    consume_oauth_state,
    create_oauth_state,
    exchange_code_for_token,
    get_admin_origin,
    get_redirect_uri,
    is_slack_configured,
    revoke_token,
    slack_error_message,
)
from plane.utils.exception_logger import log_exception

from .base import BaseAPIView


def _get_instance():
    return Instance.objects.first()


def _get_integration(instance):
    return SlackIntegration.objects.filter(instance=instance).first()


def _status_payload(instance):
    integration = _get_integration(instance) or SlackIntegration(instance=instance)
    return SlackIntegrationStatusSerializer(integration).data


def _callback_response(success, message):
    return HttpResponse(
        build_callback_html(success, message, get_admin_origin()),
        content_type="text/html",
    )


class SlackIntegrationEndpoint(BaseAPIView):
    """Return the current instance Slack connection status."""

    def get(self, request):
        instance = _get_instance()
        if instance is None:
            return Response(
                {"error": "Instance is not configured"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(_status_payload(instance), status=status.HTTP_200_OK)


class SlackIntegrationAuthorizeEndpoint(BaseAPIView):
    """Create a signed, single-use OAuth state and return the Slack authorize URL."""

    def post(self, request):
        instance = _get_instance()
        if instance is None:
            return Response(
                {"error": "Instance is not configured"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not is_slack_configured():
            return Response(
                {
                    "error": "Slack OAuth is not configured. Set SLACK_CLIENT_ID and SLACK_CLIENT_SECRET.",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            state = create_oauth_state(request.user.id, instance.id)
            authorize_url = build_authorize_url(state)
            redirect_uri = get_redirect_uri()
        except SlackConfigurationError as exc:
            return Response({"error": slack_error_message(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except SlackIntegrationError as exc:
            return Response({"error": slack_error_message(exc)}, status=status.HTTP_400_BAD_REQUEST)

        return Response(
            {"authorize_url": authorize_url, "redirect_uri": redirect_uri},
            status=status.HTTP_200_OK,
        )


class SlackIntegrationCallbackEndpoint(APIView):
    """Unauthenticated Slack redirect target, protected by the signed OAuth state."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        error = request.query_params.get("error")
        code = request.query_params.get("code")
        state = request.query_params.get("state")

        if error:
            return _callback_response(False, "Slack authorization was cancelled.")
        if not code or not state:
            return _callback_response(False, "Slack did not return the required authorization parameters.")

        try:
            payload = consume_oauth_state(state)
        except SlackOAuthStateError as exc:
            return _callback_response(False, slack_error_message(exc))

        try:
            instance = Instance.objects.filter(id=payload.get("iid")).first()
        except (ValidationError, ValueError):
            instance = None
        if instance is None:
            return _callback_response(False, "The instance for this authorization no longer exists.")

        try:
            admin_record = (
                InstanceAdmin.objects.filter(instance=instance, user_id=payload.get("uid"), role__gte=15)
                .select_related("user")
                .first()
            )
        except (ValidationError, ValueError):
            admin_record = None
        if admin_record is None or admin_record.user is None:
            return _callback_response(False, "You no longer have permission to manage this instance.")
        admin_user = admin_record.user

        try:
            token_payload = exchange_code_for_token(code)
            integration = _get_integration(instance)
            if integration is None:
                integration = SlackIntegration(instance=instance)
            integration.mark_connected(token_payload, admin_user)
            integration.save(created_by_id=admin_user.id)
        except SlackIntegrationError as exc:
            log_exception(exc)
            return _callback_response(False, slack_error_message(exc))
        except Exception as exc:  # noqa: BLE001 - never expose provider internals
            log_exception(exc)
            return _callback_response(False, "Slack could not be connected. Try again shortly.")

        workspace = integration.workspace_name or integration.workspace_id or "your Slack workspace"
        return _callback_response(True, f"Slack connected to {workspace}.")


class SlackIntegrationDisconnectEndpoint(BaseAPIView):
    """Revoke the Slack token (best effort) and clear the local connection."""

    def delete(self, request):
        instance = _get_instance()
        if instance is None:
            return Response(
                {"error": "Instance is not configured"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        integration = _get_integration(instance)
        if integration is None:
            return Response({"disconnected": True, "revoked": False}, status=status.HTTP_200_OK)

        revoked = False
        token = integration.get_access_token()
        if token:
            try:
                revoked = revoke_token(token)
            except SlackIntegrationError as exc:
                # Local disconnection must still succeed if Slack is unreachable.
                log_exception(exc)

        integration.clear_tokens()
        integration.workspace_id = ""
        integration.workspace_name = ""
        integration.app_id = ""
        integration.bot_user_id = ""
        integration.authed_user_id = ""
        integration.scope = ""
        integration.token_type = ""
        integration.metadata = {}
        integration.connected_at = None
        integration.last_refreshed_at = None
        integration.save()

        return Response({"disconnected": True, "revoked": revoked}, status=status.HTTP_200_OK)
