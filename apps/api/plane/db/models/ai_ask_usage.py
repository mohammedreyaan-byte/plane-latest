# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from django.conf import settings
from django.db import models

from .base import BaseModel


class AIAskUsageLog(BaseModel):
    """One row per "Ask GMC Jira" request, for cost control and audit.

    The full question and answer text are never stored. Only the question
    length, the number of source issues used, the provider and model, the
    outcome, and the time are kept, so the log can be used for billing and
    abuse checks without keeping sensitive text.
    """

    workspace = models.ForeignKey(
        "db.Workspace",
        on_delete=models.CASCADE,
        related_name="ai_ask_usage_logs",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="ai_ask_usage_logs",
    )
    question_length = models.PositiveIntegerField(default=0)
    source_issue_count = models.PositiveIntegerField(default=0)
    provider = models.CharField(max_length=50, blank=True, default="")
    model = models.CharField(max_length=128, blank=True, default="")
    outcome = models.CharField(
        max_length=20,
        choices=(
            ("answered", "Answered"),
            ("no_match", "No match"),
            ("error", "Error"),
            ("rate_limited", "Rate limited"),
        ),
        default="answered",
    )

    class Meta:
        verbose_name = "AI Ask Usage Log"
        verbose_name_plural = "AI Ask Usage Logs"
        db_table = "ai_ask_usage_logs"
        ordering = ("-created_at",)
        indexes = [
            models.Index(fields=["workspace", "created_at"], name="ai_ask_ws_time_idx"),
            models.Index(fields=["user", "created_at"], name="ai_ask_user_time_idx"),
        ]

    def __str__(self):
        return f"{self.user} <{self.workspace.slug}> {self.outcome} {self.created_at}"
