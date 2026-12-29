/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import useSWR from "swr";
import type { TGithubPullRequestsResponse } from "@plane/types";
import { Collapsible } from "@plane/ui";
import { PullRequestList } from "@/components/integration/github/pull-request-list";
import { IntegrationService } from "@/services/integrations";
import { ProjectService } from "@/services/project";

const projectService = new ProjectService();
const integrationService = new IntegrationService();

type Props = {
  workspaceSlug: string;
  projectId: string;
  issueId: string;
};

export function IssueGithubPullRequests({ workspaceSlug, projectId, issueId }: Props) {
  const [isOpen, setIsOpen] = useState(false);
  // Check that GitHub is connected and this project has a linked repository
  // before asking for pull requests. This avoids a needless 404 request on
  // work items of projects without a linked repository.
  const { data: workspaceIntegrations } = useSWR(
    workspaceSlug ? `PROJECT_TOKEN_INTEGRATIONS_${workspaceSlug}` : null,
    () => (workspaceSlug ? integrationService.getTokenWorkspaceIntegrationsList(workspaceSlug) : null),
    { revalidateOnFocus: false, shouldRetryOnError: false }
  );
  const githubIntegration = Array.isArray(workspaceIntegrations)
    ? workspaceIntegrations.find((item) => item.integration_detail?.provider === "github")
    : undefined;
  const syncKey = githubIntegration ? `PROJECT_REPOSITORY_SYNC_github_${githubIntegration.id}_${projectId}` : null;
  const { data: syncs } = useSWR(
    syncKey,
    () =>
      githubIntegration
        ? projectService.getProjectRepositorySync(workspaceSlug, projectId, githubIntegration.id, "github")
        : null,
    { revalidateOnFocus: false, shouldRetryOnError: false }
  );
  const hasLinkedRepository = Array.isArray(syncs) && syncs.length > 0;
  const fullKey = hasLinkedRepository ? `GITHUB_ISSUE_PR_${workspaceSlug}_${projectId}_${issueId}` : null;
  const { data } = useSWR<TGithubPullRequestsResponse>(
    fullKey,
    () => projectService.getIssuePullRequests(workspaceSlug, projectId, issueId),
    { revalidateOnFocus: false, shouldRetryOnError: false }
  );

  const pullRequests = data?.pull_requests ?? [];
  if (pullRequests.length === 0) return null;

  return (
    <Collapsible
      isOpen={isOpen}
      onToggle={() => setIsOpen((current) => !current)}
      buttonClassName="w-full"
      title={
        <div className="flex items-center justify-between py-2">
          <span className="text-13 font-medium text-primary">Pull requests</span>
          <span className="text-11 text-tertiary">{pullRequests.length}</span>
        </div>
      }
    >
      <div className="pb-3">
        <PullRequestList workspaceSlug={workspaceSlug} projectId={projectId} issueId={issueId} preloaded={data} />
      </div>
    </Collapsible>
  );
}
