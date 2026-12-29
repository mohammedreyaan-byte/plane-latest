# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from django.urls import path

from plane.app.views.integration import (
    GithubIssuePullRequestsEndpoint,
    GithubProjectPullRequestsEndpoint,
    GithubRepositoriesEndpoint,
    GithubRepositorySyncEndpoint,
    GitlabIssueMergeRequestsEndpoint,
    GitlabProjectMergeRequestsEndpoint,
    GitlabProjectSyncEndpoint,
    GitlabRepositoriesEndpoint,
    TokenAppIntegrationListEndpoint,
    TokenWorkspaceIntegrationConnectEndpoint,
    TokenWorkspaceIntegrationDeleteEndpoint,
    TokenWorkspaceIntegrationListEndpoint,
)

# Token-based GitHub/GitLab integration routes live alongside the OAuth routes
# in ``urls/gmc_features.py``. The ``token-`` prefix and URL names keep the two
# connection flows separate so existing OAuth clients and tests stay intact.
urlpatterns = [
    path("integrations/token/", TokenAppIntegrationListEndpoint.as_view(), name="token-app-integrations"),
    path(
        "workspaces/<str:slug>/token-integrations/",
        TokenWorkspaceIntegrationListEndpoint.as_view(),
        name="token-workspace-integrations",
    ),
    path(
        "workspaces/<str:slug>/token-integrations/<str:provider>/",
        TokenWorkspaceIntegrationConnectEndpoint.as_view(),
        name="token-workspace-integration-connect",
    ),
    path(
        "workspaces/<str:slug>/workspace-integrations/<uuid:pk>/provider/",
        TokenWorkspaceIntegrationDeleteEndpoint.as_view(),
        name="token-workspace-integration-delete",
    ),
    path(
        "workspaces/<str:slug>/workspace-integrations/<uuid:integration_id>/github-repositories/",
        GithubRepositoriesEndpoint.as_view(),
        name="github-repositories",
    ),
    path(
        "workspaces/<str:slug>/workspace-integrations/<uuid:integration_id>/gitlab-repositories/",
        GitlabRepositoriesEndpoint.as_view(),
        name="gitlab-repositories",
    ),
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/workspace-integrations/<uuid:integration_id>/github-repository-sync/",
        GithubRepositorySyncEndpoint.as_view(),
        name="github-repository-sync",
    ),
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/workspace-integrations/<uuid:integration_id>/github-repository-sync/<uuid:sync_id>/",
        GithubRepositorySyncEndpoint.as_view(),
        name="github-repository-sync-delete",
    ),
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/workspace-integrations/<uuid:integration_id>/gitlab-project-sync/",
        GitlabProjectSyncEndpoint.as_view(),
        name="gitlab-project-sync",
    ),
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/workspace-integrations/<uuid:integration_id>/gitlab-project-sync/<uuid:sync_id>/",
        GitlabProjectSyncEndpoint.as_view(),
        name="gitlab-project-sync-delete",
    ),
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/github-pull-requests/",
        GithubProjectPullRequestsEndpoint.as_view(),
        name="github-project-pull-requests",
    ),
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/issues/<uuid:issue_id>/github-pull-requests/",
        GithubIssuePullRequestsEndpoint.as_view(),
        name="github-issue-pull-requests",
    ),
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/gitlab-merge-requests/",
        GitlabProjectMergeRequestsEndpoint.as_view(),
        name="gitlab-project-merge-requests",
    ),
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/issues/<uuid:issue_id>/gitlab-merge-requests/",
        GitlabIssueMergeRequestsEndpoint.as_view(),
        name="gitlab-issue-merge-requests",
    ),
]
