/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import useSWR from "swr";
import type { TGitlabMergeRequestsResponse } from "@plane/types";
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

export function IssueGitlabMergeRequests({ workspaceSlug, projectId, issueId }: Props) {
  const [isOpen, setIsOpen] = useState(false);
  // Check that GitLab is connected and this project has a linked project
  // before asking for merge requests. This avoids a needless 404 request on
  // work items of projects without a linked GitLab project.
  const { data: workspaceIntegrations } = useSWR(
    workspaceSlug ? `PROJECT_TOKEN_INTEGRATIONS_${workspaceSlug}` : null,
    () => (workspaceSlug ? integrationService.getTokenWorkspaceIntegrationsList(workspaceSlug) : null),
    { revalidateOnFocus: false, shouldRetryOnError: false }
  );
  const gitlabIntegration = Array.isArray(workspaceIntegrations)
    ? workspaceIntegrations.find((item) => item.integration_detail?.provider === "gitlab")
    : undefined;
  const syncKey = gitlabIntegration ? `PROJECT_REPOSITORY_SYNC_gitlab_${gitlabIntegration.id}_${projectId}` : null;
  const { data: syncs } = useSWR(
    syncKey,
    () =>
      gitlabIntegration
        ? projectService.getProjectRepositorySync(workspaceSlug, projectId, gitlabIntegration.id, "gitlab")
        : null,
    { revalidateOnFocus: false, shouldRetryOnError: false }
  );
  const hasLinkedRepository = Array.isArray(syncs) && syncs.length > 0;
  const fullKey = hasLinkedRepository ? `GITLAB_ISSUE_MR_${workspaceSlug}_${projectId}_${issueId}` : null;
  const { data } = useSWR<TGitlabMergeRequestsResponse>(
    fullKey,
    () => projectService.getIssueMergeRequests(workspaceSlug, projectId, issueId),
    { revalidateOnFocus: false, shouldRetryOnError: false }
  );

  const mergeRequests = data?.pull_requests ?? [];
  if (mergeRequests.length === 0) return null;

  return (
    <Collapsible
      isOpen={isOpen}
      onToggle={() => setIsOpen((current) => !current)}
      buttonClassName="w-full"
      title={
        <div className="flex items-center justify-between py-2">
          <span className="text-13 font-medium text-primary">Merge requests</span>
          <span className="text-11 text-tertiary">{mergeRequests.length}</span>
        </div>
      }
    >
      <div className="pb-3">
        <PullRequestList
          workspaceSlug={workspaceSlug}
          projectId={projectId}
          issueId={issueId}
          provider="gitlab"
          preloaded={data}
        />
      </div>
    </Collapsible>
  );
}
