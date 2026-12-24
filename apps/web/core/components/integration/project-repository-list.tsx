/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { useParams } from "next/navigation";
import useSWR, { mutate } from "swr";
import { Button } from "@plane/propel/button";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import type { IWorkspaceIntegration, TPartialProject } from "@plane/types";
import { GithubPullRequestList } from "@/components/integration/github/pull-request-list";
import { SelectRepository } from "@/components/integration/github/select-repository";
import { ProjectService } from "@/services/project";

type RepositoryProvider = "github" | "gitlab";

const projectService = new ProjectService();

const syncKey = (integrationId: string, projectId: string) =>
  `INTEGRATION_REPOSITORY_SYNC_${integrationId}_${projectId}`;

function ProjectRepositoryRow({
  slugProp,
  project,
  integration,
  provider,
}: {
  slugProp?: string;
  project: TPartialProject;
  integration: IWorkspaceIntegration;
  provider: RepositoryProvider;
}) {
  const params = useParams();
  const workspaceSlug = slugProp ?? params.workspaceSlug?.toString();
  const [isSaving, setIsSaving] = useState(false);
  const key = workspaceSlug ? syncKey(integration.id, project.id) : null;
  const { data: syncs } = useSWR(key, () =>
    workspaceSlug ? projectService.getProjectRepositorySync(workspaceSlug, project.id, integration.id, provider) : null
  );
  const currentSync = Array.isArray(syncs) && syncs.length > 0 ? syncs[0] : null;
  const repoDetail = currentSync?.repo_detail;
  const currentLabel = repoDetail?.full_name || (repoDetail ? `${repoDetail.owner}/${repoDetail.name}` : null);
  const providerLabel = provider === "gitlab" ? "GitLab" : "GitHub";

  const handleChange = async (repo: any) => {
    if (!workspaceSlug || !repo) return;
    setIsSaving(true);
    try {
      await projectService.syncProjectRepository(workspaceSlug, project.id, integration.id, provider, {
        name: repo.name,
        owner: repo.owner?.login || repo.owner,
        repository_id: repo.id,
        url: repo.html_url,
      });
      if (key) mutate(key);
      setToast({
        type: TOAST_TYPE.SUCCESS,
        title: `${providerLabel} repository linked`,
        message: `${repo.full_name || repo.name} is linked to ${project.name}.`,
      });
    } catch (error: any) {
      setToast({
        type: TOAST_TYPE.ERROR,
        title: "Repository not linked",
        message: error?.error || "The repository could not be linked. Try again.",
      });
    } finally {
      setIsSaving(false);
    }
  };

  const handleUnlink = async () => {
    if (!workspaceSlug || !currentSync?.id) return;
    setIsSaving(true);
    try {
      await projectService.deleteProjectRepositorySync(
        workspaceSlug,
        project.id,
        integration.id,
        provider,
        currentSync.id
      );
      if (key) mutate(key);
      setToast({
        type: TOAST_TYPE.SUCCESS,
        title: "Repository unlinked",
        message: `${project.name} is no longer linked.`,
      });
    } catch (error: any) {
      setToast({
        type: TOAST_TYPE.ERROR,
        title: "Repository not unlinked",
        message: error?.error || "The repository link could not be removed. Try again.",
      });
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <div className="border-t border-subtle py-3 first:border-t-0 first:pt-0">
      <div className="flex min-w-0 items-center justify-between gap-3">
        <div className="min-w-0">
          <div className="truncate text-13 font-medium text-primary">{project.name}</div>
          <div className="text-11 text-tertiary">{project.identifier}</div>
        </div>
        <div className="flex shrink-0 items-center gap-2">
          <SelectRepository
            workspaceSlug={workspaceSlug}
            integration={integration}
            provider={provider}
            value={currentLabel}
            label={currentLabel || "Select repository"}
            onChange={handleChange}
          />
          {currentSync && (
            <Button variant="secondary" size="sm" onClick={handleUnlink} disabled={isSaving} loading={isSaving}>
              Unlink
            </Button>
          )}
        </div>
      </div>
      {currentSync && workspaceSlug && (
        <div className="pt-2.5">
          <GithubPullRequestList workspaceSlug={workspaceSlug} projectId={project.id} limit={5} quiet />
        </div>
      )}
    </div>
  );
}

export function ProjectRepositoryList({
  workspaceSlug: slugProp,
  integration,
  provider,
}: {
  workspaceSlug?: string;
  integration: IWorkspaceIntegration;
  provider: RepositoryProvider;
}) {
  const params = useParams();
  const workspaceSlug = slugProp ?? params.workspaceSlug?.toString();
  const { data: projects, isLoading } = useSWR(workspaceSlug ? ["integration-projects", workspaceSlug] : null, () =>
    workspaceSlug ? projectService.getProjectsLite(workspaceSlug) : null
  );

  if (isLoading) {
    return <div className="text-12 text-tertiary">Loading projects...</div>;
  }
  if (!Array.isArray(projects) || projects.length === 0) {
    return <div className="text-12 text-tertiary">No projects are available to link.</div>;
  }

  return (
    <div>
      <p className="pb-3 text-12 text-tertiary">
        Choose one repository for each project. A repository can be linked to one project.
      </p>
      {projects.map((project) => (
        <ProjectRepositoryRow
          key={project.id}
          slugProp={workspaceSlug}
          project={project}
          integration={integration}
          provider={provider}
        />
      ))}
    </div>
  );
}
