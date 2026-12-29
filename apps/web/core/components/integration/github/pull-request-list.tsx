/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import useSWR from "swr";
import type { TGithubPullRequest, TGithubPullRequestsResponse } from "@plane/types";
import { ProjectService } from "@/services/project";

const projectService = new ProjectService();

const stateLabels: Record<string, string> = {
  open: "Open",
  merged: "Merged",
  closed: "Closed",
  unknown: "Unknown",
};

const stateClasses: Record<string, string> = {
  open: "bg-success-primary/10 text-success-primary",
  merged: "bg-accent-primary/10 text-accent-primary",
  closed: "bg-danger-primary/10 text-danger-primary",
  unknown: "bg-layer-2 text-tertiary",
};

type Props = {
  workspaceSlug: string;
  projectId: string;
  issueId?: string;
  provider?: "github" | "gitlab";
  limit?: number;
  quiet?: boolean;
  preloaded?: TGithubPullRequestsResponse;
};

function PullRequestRow({ pullRequest }: { pullRequest: TGithubPullRequest }) {
  const state = pullRequest.state in stateLabels ? pullRequest.state : "unknown";
  return (
    <div className="flex flex-col gap-1 rounded-sm border border-subtle bg-surface-2 px-2.5 py-2">
      <div className="flex min-w-0 items-center gap-2">
        <span className={`flex-shrink-0 rounded-sm px-1.5 py-0.5 text-10 font-medium ${stateClasses[state]}`}>
          {pullRequest.draft && state === "open" ? "Draft" : stateLabels[state]}
        </span>
        <a
          href={pullRequest.url}
          target="_blank"
          rel="noopener noreferrer"
          className="min-w-0 flex-1 truncate text-12 font-medium text-primary hover:underline"
          title={pullRequest.title}
        >
          #{pullRequest.number} {pullRequest.title}
        </a>
      </div>
      <div className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-0.5 text-10 text-tertiary">
        <span className="truncate">by {pullRequest.author}</span>
        {pullRequest.source_branch && (
          <span className="truncate">
            {pullRequest.source_branch}
            {pullRequest.target_branch ? ` → ${pullRequest.target_branch}` : ""}
          </span>
        )}
      </div>
      {pullRequest.linked_work_items.length > 0 && (
        <div className="flex flex-wrap items-center gap-1.5">
          {pullRequest.linked_work_items.map((item) => (
            <a
              key={item.id}
              href={item.url}
              className="max-w-full truncate rounded-sm border border-subtle px-1.5 py-0.5 text-10 text-secondary hover:text-primary"
              title={item.title}
            >
              {item.identifier}
            </a>
          ))}
        </div>
      )}
    </div>
  );
}

export function PullRequestList({
  workspaceSlug,
  projectId,
  issueId,
  provider = "github",
  limit,
  quiet = false,
  preloaded,
}: Props) {
  const isGitlab = provider === "gitlab";
  const shouldFetch = !preloaded && Boolean(workspaceSlug && projectId);
  const key = shouldFetch
    ? issueId
      ? `${isGitlab ? "GITLAB_ISSUE_MR" : "GITHUB_ISSUE_PR"}_${workspaceSlug}_${projectId}_${issueId}`
      : `${isGitlab ? "GITLAB_PROJECT_MR" : "GITHUB_PROJECT_PR"}_${workspaceSlug}_${projectId}`
    : null;

  const { data, error, isLoading } = useSWR<TGithubPullRequestsResponse>(
    key,
    () =>
      isGitlab
        ? issueId
          ? projectService.getIssueMergeRequests(workspaceSlug, projectId, issueId)
          : projectService.getProjectMergeRequests(workspaceSlug, projectId)
        : issueId
          ? projectService.getIssuePullRequests(workspaceSlug, projectId, issueId)
          : projectService.getProjectPullRequests(workspaceSlug, projectId),
    { revalidateOnFocus: false }
  );

  const response = preloaded ?? data;
  const errorMessage =
    error && typeof error === "object" && "error" in error && typeof error.error === "string" ? error.error : null;

  if (!response) {
    if (quiet) return null;
    if (isLoading) {
      return (
        <div className="text-11 text-tertiary">
          {isGitlab ? "Loading merge requests..." : "Loading pull requests..."}
        </div>
      );
    }
    if (errorMessage) return <div className="text-11 text-danger-secondary">{errorMessage}</div>;
    return null;
  }

  const allPullRequests = response.pull_requests ?? [];
  const pullRequests = allPullRequests.slice(0, limit ?? allPullRequests.length);

  if (pullRequests.length === 0) {
    if (quiet) return null;
    return (
      <div className="text-11 text-tertiary">
        {errorMessage ||
          (isGitlab ? "No merge requests found for this project." : "No pull requests found for this repository.")}
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-1.5">
      {pullRequests.map((pullRequest) => (
        <PullRequestRow key={pullRequest.number} pullRequest={pullRequest} />
      ))}
      {allPullRequests.length > pullRequests.length && (
        <p className="text-10 text-tertiary">
          Showing first {pullRequests.length} of {allPullRequests.length}{" "}
          {isGitlab ? "merge requests" : "pull requests"}.
        </p>
      )}
    </div>
  );
}
