# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from django.urls import path


from plane.app.views import (
    GPTIntegrationEndpoint,
    ProjectDocxIssueDraftsEndpoint,
    ProjectTextIssueDraftsEndpoint,
    WorkspaceAIAskIssuesEndpoint,
    WorkspaceGPTIntegrationEndpoint,
)


urlpatterns = [
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/ai-assistant/",
        GPTIntegrationEndpoint.as_view(),
        name="importer",
    ),
    path(
        "workspaces/<str:slug>/ai-assistant/",
        WorkspaceGPTIntegrationEndpoint.as_view(),
        name="importer",
    ),
    path(
        "workspaces/<str:slug>/ai-ask-issues/",
        WorkspaceAIAskIssuesEndpoint.as_view(),
        name="ai-ask-issues",
    ),
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/ai-issue-drafts-from-docx/",
        ProjectDocxIssueDraftsEndpoint.as_view(),
        name="ai-issue-drafts-from-docx",
    ),
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/ai-issue-drafts-from-text/",
        ProjectTextIssueDraftsEndpoint.as_view(),
        name="ai-issue-drafts-from-text",
    ),
]
