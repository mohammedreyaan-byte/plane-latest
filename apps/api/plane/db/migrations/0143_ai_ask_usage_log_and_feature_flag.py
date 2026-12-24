# Generated for the "Ask GMC Jira" feature: persistent usage log.

import django.db.models.deletion
import uuid
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("db", "0142_service_token_scope"),
    ]

    operations = [
        migrations.CreateModel(
            name="AIAskUsageLog",
            fields=[
                (
                    "created_at",
                    models.DateTimeField(auto_now_add=True, verbose_name="Created At"),
                ),
                (
                    "updated_at",
                    models.DateTimeField(auto_now=True, verbose_name="Last Modified At"),
                ),
                (
                    "deleted_at",
                    models.DateTimeField(blank=True, null=True, verbose_name="Deleted At"),
                ),
                (
                    "id",
                    models.UUIDField(
                        db_index=True,
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                        unique=True,
                    ),
                ),
                ("question_length", models.PositiveIntegerField(default=0)),
                ("source_issue_count", models.PositiveIntegerField(default=0)),
                ("provider", models.CharField(blank=True, default="", max_length=50)),
                ("model", models.CharField(blank=True, default="", max_length=128)),
                (
                    "outcome",
                    models.CharField(
                        choices=[
                            ("answered", "Answered"),
                            ("no_match", "No match"),
                            ("error", "Error"),
                            ("rate_limited", "Rate limited"),
                        ],
                        default="answered",
                        max_length=20,
                    ),
                ),
                (
                    "created_by",
                    models.ForeignKey(
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="%(class)s_created_by",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="Created By",
                    ),
                ),
                (
                    "updated_by",
                    models.ForeignKey(
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="%(class)s_updated_by",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="Last Modified By",
                    ),
                ),
                (
                    "user",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="ai_ask_usage_logs",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "workspace",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="ai_ask_usage_logs",
                        to="db.workspace",
                    ),
                ),
            ],
            options={
                "verbose_name": "AI Ask Usage Log",
                "verbose_name_plural": "AI Ask Usage Logs",
                "db_table": "ai_ask_usage_logs",
                "ordering": ("-created_at",),
            },
        ),
        migrations.AddIndex(
            model_name="aiaskusagelog",
            index=models.Index(fields=["workspace", "created_at"], name="ai_ask_ws_time_idx"),
        ),
        migrations.AddIndex(
            model_name="aiaskusagelog",
            index=models.Index(fields=["user", "created_at"], name="ai_ask_user_time_idx"),
        ),
    ]
