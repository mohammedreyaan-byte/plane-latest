# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
from datetime import timedelta
from enum import Enum

# Django imports
from django.db import models
from django.conf import settings
from django.utils import timezone

# Module imports
from plane.db.models import BaseModel

ROLE_CHOICES = ((20, "Admin"),)


class InstanceEdition(Enum):
    PLANE_COMMUNITY = "PLANE_COMMUNITY"


class Instance(BaseModel):
    # General information
    instance_name = models.CharField(max_length=255)
    whitelist_emails = models.TextField(blank=True, null=True)
    instance_id = models.CharField(max_length=255, unique=True)
    current_version = models.CharField(max_length=255)
    latest_version = models.CharField(max_length=255, null=True, blank=True)
    edition = models.CharField(max_length=255, default=InstanceEdition.PLANE_COMMUNITY.value)
    domain = models.TextField(blank=True)
    # Instance specifics
    last_checked_at = models.DateTimeField()
    namespace = models.CharField(max_length=255, blank=True, null=True)
    # telemetry and support
    is_telemetry_enabled = models.BooleanField(default=True)
    is_support_required = models.BooleanField(default=True)
    # is setup done
    is_setup_done = models.BooleanField(default=False)
    # signup screen
    is_signup_screen_visited = models.BooleanField(default=False)
    is_verified = models.BooleanField(default=False)
    is_test = models.BooleanField(default=False)
    # field for validating if the current version is deprecated
    is_current_version_deprecated = models.BooleanField(default=False)

    class Meta:
        verbose_name = "Instance"
        verbose_name_plural = "Instances"
        db_table = "instances"
        ordering = ("-created_at",)


class InstanceAdmin(BaseModel):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="instance_owner",
    )
    instance = models.ForeignKey(Instance, on_delete=models.CASCADE, related_name="admins")
    role = models.PositiveIntegerField(choices=ROLE_CHOICES, default=20)
    is_verified = models.BooleanField(default=False)

    class Meta:
        unique_together = ["instance", "user"]
        verbose_name = "Instance Admin"
        verbose_name_plural = "Instance Admins"
        db_table = "instance_admins"
        ordering = ("-created_at",)


class InstanceConfiguration(BaseModel):
    # The instance configuration variables
    key = models.CharField(max_length=100, unique=True)
    value = models.TextField(null=True, blank=True, default=None)
    category = models.TextField()
    is_encrypted = models.BooleanField(default=False)

    class Meta:
        verbose_name = "Instance Configuration"
        verbose_name_plural = "Instance Configurations"
        db_table = "instance_configurations"
        ordering = ("-created_at",)


class SlackIntegration(BaseModel):
    """Instance-level Slack OAuth connection used by the God Mode authentication page.

    Tokens are stored encrypted and are never serialized. Only one connection can
    exist per instance; reconnecting updates this record instead of creating a
    duplicate.
    """

    instance = models.OneToOneField(Instance, on_delete=models.CASCADE, related_name="slack_integration")
    workspace_id = models.CharField(max_length=255, blank=True, default="")
    workspace_name = models.CharField(max_length=255, blank=True, default="")
    app_id = models.CharField(max_length=255, blank=True, default="")
    bot_user_id = models.CharField(max_length=255, blank=True, default="")
    authed_user_id = models.CharField(max_length=255, blank=True, default="")
    scope = models.TextField(blank=True, default="")
    token_type = models.CharField(max_length=50, blank=True, default="")
    access_token = models.TextField(blank=True, default="")
    refresh_token = models.TextField(blank=True, default="")
    token_expires_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=False)
    connected_at = models.DateTimeField(null=True, blank=True)
    connected_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="slack_integrations_connected",
    )
    last_refreshed_at = models.DateTimeField(null=True, blank=True)
    last_error = models.TextField(blank=True, default="")
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        verbose_name = "Slack Integration"
        verbose_name_plural = "Slack Integrations"
        db_table = "instance_slack_integrations"
        ordering = ("-created_at",)

    def set_access_token(self, value):
        from plane.license.utils.encryption import encrypt_data

        self.access_token = encrypt_data(value) if value else ""

    def get_access_token(self):
        from plane.license.utils.encryption import decrypt_data

        return decrypt_data(self.access_token) if self.access_token else ""

    def set_refresh_token(self, value):
        from plane.license.utils.encryption import encrypt_data

        self.refresh_token = encrypt_data(value) if value else ""

    def get_refresh_token(self):
        from plane.license.utils.encryption import decrypt_data

        return decrypt_data(self.refresh_token) if self.refresh_token else ""

    def clear_tokens(self):
        self.access_token = ""
        self.refresh_token = ""
        self.token_expires_at = None
        self.is_active = False
        self.last_error = ""

    def mark_connected(self, payload, connected_by):
        """Map a Slack ``oauth.v2.access`` payload onto this record."""
        payload = payload or {}
        team = payload.get("team") or {}
        enterprise = payload.get("enterprise") or {}
        authed_user = payload.get("authed_user") or {}

        self.workspace_id = str(team.get("id") or enterprise.get("id") or "")
        self.workspace_name = str(team.get("name") or enterprise.get("name") or "")
        self.app_id = str(payload.get("app_id") or "")
        self.bot_user_id = str(payload.get("bot_user_id") or "")
        self.authed_user_id = str(authed_user.get("id") or "")
        self.token_type = str(payload.get("token_type") or "")
        scope = payload.get("scope") or ""
        self.scope = ",".join(scope) if isinstance(scope, (list, tuple)) else str(scope)

        self.set_access_token(payload.get("access_token") or "")
        self.set_refresh_token(payload.get("refresh_token") or "")
        self.token_expires_at = None
        expires_in = payload.get("expires_in")
        if isinstance(expires_in, int) and expires_in > 0:
            self.token_expires_at = timezone.now() + timedelta(seconds=expires_in)

        self.metadata = {
            "is_enterprise_install": bool(payload.get("is_enterprise_install")),
            "enterprise_id": str(enterprise.get("id") or ""),
        }
        self.is_active = bool(self.access_token)
        self.last_error = ""
        self.connected_at = timezone.now()
        self.connected_by = connected_by

    def apply_refresh(self, payload):
        payload = payload or {}
        self.set_access_token(payload.get("access_token") or "")
        refresh_token = payload.get("refresh_token")
        if refresh_token:
            self.set_refresh_token(refresh_token)
        self.token_expires_at = None
        expires_in = payload.get("expires_in")
        if isinstance(expires_in, int) and expires_in > 0:
            self.token_expires_at = timezone.now() + timedelta(seconds=expires_in)
        self.last_refreshed_at = timezone.now()


class ChangeLog(BaseModel):
    """Change Log model to store the release changelogs made in the application."""

    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    version = models.CharField(max_length=255)
    tags = models.JSONField(default=list)
    release_date = models.DateTimeField(null=True)
    is_release_candidate = models.BooleanField(default=False)

    class Meta:
        verbose_name = "Change Log"
        verbose_name_plural = "Change Logs"
        db_table = "changelogs"
        ordering = ("-created_at",)
