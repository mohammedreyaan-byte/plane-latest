# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Django imports
from django.db import models

# Module imports
from plane.db.models.project import ProjectBaseModel


class GitlabProjectSync(ProjectBaseModel):
    """One linked GitLab project for a GMC Jira project."""

    gitlab_project_id = models.BigIntegerField()
    name = models.CharField(max_length=500)
    path_with_namespace = models.CharField(max_length=500)
    owner = models.CharField(max_length=500)
    url = models.URLField(null=True)
    credentials = models.JSONField(default=dict)
    actor = models.ForeignKey("db.User", related_name="gitlab_user_syncs", on_delete=models.CASCADE)
    workspace_integration = models.ForeignKey(
        "db.WorkspaceIntegration", related_name="gitlab_project_syncs", on_delete=models.CASCADE
    )

    def __str__(self):
        return f"{self.path_with_namespace} <{self.project.name}>"

    class Meta:
        unique_together = ["workspace", "gitlab_project_id"]
        verbose_name = "GitLab Project Sync"
        verbose_name_plural = "GitLab Project Syncs"
        db_table = "gitlab_project_syncs"
        ordering = ("-created_at",)
