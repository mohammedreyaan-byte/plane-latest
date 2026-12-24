/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

export interface ISlackIntegrationConnectedBy {
  id: string;
  display_name: string;
  email: string;
}

/**
 * Public status of the instance-level Slack connection. Token values are never
 * included in this payload.
 */
export interface ISlackIntegrationStatus {
  connected: boolean;
  configured: boolean;
  workspace_id: string;
  workspace_name: string;
  app_id: string;
  bot_user_id: string;
  scope: string;
  scopes: string[];
  token_type: string;
  connected_at: string | null;
  connected_by: ISlackIntegrationConnectedBy | null;
  token_expires_at: string | null;
  last_refreshed_at: string | null;
  error: string;
  redirect_uri: string;
}

export interface ISlackAuthorizationResponse {
  authorize_url: string;
  redirect_uri: string;
}

export interface ISlackDisconnectResponse {
  disconnected: boolean;
  revoked: boolean;
}
