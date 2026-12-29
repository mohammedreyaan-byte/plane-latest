/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// All the app integrations that are available
export interface IAppIntegration {
  author: string;
  avatar_url: string | null;
  created_at: string;
  created_by: string | null;
  description: any;
  id: string;
  metadata: any;
  network: number;
  provider: string;
  redirect_url: string;
  title: string;
  updated_at: string;
  updated_by: string | null;
  verified: boolean;
  webhook_secret: string;
  webhook_url: string;
}

export interface IWorkspaceIntegration {
  actor: string;
  api_token: string;
  config: any;
  created_at: string;
  created_by: string;
  id: string;
  integration: string;
  integration_detail: IAppIntegration;
  metadata: any;
  updated_at: string;
  updated_by: string;
  workspace: string;
}

// GitHub pull requests
export interface TGithubLinkedWorkItem {
  id: string;
  identifier: string;
  title: string;
  url: string;
}

export interface TGithubPullRequest {
  number: number;
  title: string;
  state: "open" | "closed" | "merged" | "unknown";
  draft: boolean;
  author: string;
  url: string;
  source_branch: string;
  target_branch: string;
  created_at: string | null;
  updated_at: string | null;
  merged_at: string | null;
  linked_work_items: TGithubLinkedWorkItem[];
}

export interface TGithubRepositorySummary {
  id: number;
  owner: string;
  name: string;
  full_name: string;
  url: string | null;
}

export interface TGithubPullRequestsResponse {
  repository: TGithubRepositorySummary;
  pull_requests: TGithubPullRequest[];
  has_more: boolean;
}

// GitLab merge requests use the same response shape as GitHub pull requests
export type TGitlabMergeRequest = TGithubPullRequest;
export type TGitlabMergeRequestsResponse = TGithubPullRequestsResponse;

// slack integration
export interface ISlackIntegration {
  id: string;
  created_at: string;
  updated_at: string;
  access_token: string;
  scopes: string;
  bot_user_id: string;
  webhook_url: string;
  data: ISlackIntegrationData;
  team_id: string;
  team_name: string;
  created_by: string;
  updated_by: string;
  project: string;
  workspace: string;
  workspace_integration: string;
}

export interface ISlackIntegrationData {
  ok: boolean;
  team: {
    id: string;
    name: string;
  };
  scope: string;
  app_id: string;
  enterprise: any;
  token_type: string;
  authed_user: string;
  bot_user_id: string;
  access_token: string;
  incoming_webhook: {
    url: string;
    channel: string;
    channel_id: string;
    configuration_url: string;
  };
  is_enterprise_install: boolean;
}
