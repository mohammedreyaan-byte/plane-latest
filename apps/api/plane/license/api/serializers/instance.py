# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Third party imports
from rest_framework import serializers

# Module imports
from plane.license.models import Instance, SlackIntegration
from plane.license.utils.slack import SlackIntegrationError, get_redirect_uri, is_slack_configured
from plane.app.serializers import BaseSerializer
from plane.app.serializers import UserAdminLiteSerializer


class InstanceSerializer(BaseSerializer):
    primary_owner_details = UserAdminLiteSerializer(source="primary_owner", read_only=True)

    class Meta:
        model = Instance
        fields = "__all__"
        read_only_fields = ["id", "email", "last_checked_at", "is_setup_done"]


class SlackIntegrationStatusSerializer(BaseSerializer):
    """Public status for the instance Slack connection.

    Token fields are intentionally absent: tokens are never returned to clients.
    """

    connected = serializers.SerializerMethodField()
    configured = serializers.SerializerMethodField()
    scopes = serializers.SerializerMethodField()
    connected_by = serializers.SerializerMethodField()
    redirect_uri = serializers.SerializerMethodField()
    error = serializers.CharField(source="last_error", read_only=True)

    class Meta:
        model = SlackIntegration
        fields = [
            "connected",
            "configured",
            "workspace_id",
            "workspace_name",
            "app_id",
            "bot_user_id",
            "scope",
            "scopes",
            "token_type",
            "connected_at",
            "connected_by",
            "token_expires_at",
            "last_refreshed_at",
            "error",
            "redirect_uri",
        ]
        read_only_fields = fields

    def get_connected(self, obj):
        return bool(obj.is_active and obj.access_token)

    def get_configured(self, obj):
        return is_slack_configured()

    def get_scopes(self, obj):
        return [scope for scope in (obj.scope or "").split(",") if scope]

    def get_connected_by(self, obj):
        user = obj.connected_by
        if not user:
            return None
        return {
            "id": str(user.id),
            "display_name": user.display_name or user.email,
            "email": user.email,
        }

    def get_redirect_uri(self, obj):
        try:
            return get_redirect_uri()
        except SlackIntegrationError:
            return ""
