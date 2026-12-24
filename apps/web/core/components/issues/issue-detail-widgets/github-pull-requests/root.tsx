/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import useSWR from "swr";
import type { TGithubPullRequestsResponse } from "@plane/types";
import { Collapsible } from "@plane/ui";
import { GithubPullRequestList } from "@/components/integration/github/pull-request-list";
import { ProjectService } from "@/services/project";

const projectService = new ProjectService();

type Props = {
  workspaceSlug: string;
  projectId: string;
  issueId: string;
};

export function IssueGithubPullRequests({ workspaceSlug, projectId, issueId }: Props) {
  const [isOpen, setIsOpen] = useState(false);
  const fullKey = `GITHUB_ISSUE_PR_${workspaceSlug}_${projectId}_${issueId}`;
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
        <GithubPullRequestList workspaceSlug={workspaceSlug} projectId={projectId} issueId={issueId} preloaded={data} />
      </div>
    </Collapsible>
  );
}
