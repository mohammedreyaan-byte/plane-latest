/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import Link from "next/link";
import useSWR, { mutate } from "swr";
import { CheckCircle2 } from "lucide-react";
import { Button } from "@plane/propel/button";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import type { IWorkspaceIntegration } from "@plane/types";
import { PullRequestList } from "@/components/integration/github/pull-request-list";
import { SelectRepository } from "@/components/integration/github/select-repository";
import { IntegrationService } from "@/services/integrations";
import { ProjectService } from "@/services/project";

type RepositoryProvider = "github" | "gitlab";

const PROVIDERS: RepositoryProvider[] = ["github", "gitlab"];

const PROVIDER_LABELS: Record<RepositoryProvider, string> = {
  github: "GitHub",
  gitlab: "GitLab",
};

const integrationService = new IntegrationService();
const projectService = new ProjectService();

const syncKey = (integrationId: string, projectId: string, provider: RepositoryProvider) =>
  `PROJECT_REPOSITORY_SYNC_${provider}_${integrationId}_${projectId}`;

function ProjectProviderCard({
  workspaceSlug,
  projectId,
  provider,
  integration,
}: {
  workspaceSlug: string;
  projectId: string;
  provider: RepositoryProvider;
  integration?: IWorkspaceIntegration;
}) {
  const [isSaving, setIsSaving] = useState(false);
  const label = PROVIDER_LABELS[provider];

  const { data: syncs } = useSWR(integration ? syncKey(integration.id, projectId, provider) : null, () =>
    integration ? projectService.getProjectRepositorySync(workspaceSlug, projectId, integration.id, provider) : null
  );
  const currentSync = Array.isArray(syncs) && syncs.length > 0 ? syncs[0] : null;
  const repoDetail = currentSync?.repo_detail;
  const currentLabel = repoDetail?.full_name || (repoDetail ? `${repoDetail.owner}/${repoDetail.name}` : null);

  if (!integration) {
    return (
      <div className="rounded-md border border-subtle">
        <div className="border-b border-subtle px-4 py-3">
          <h3 className="text-14 font-medium text-primary">{label}</h3>
        </div>
        <div className="space-y-2 px-4 py-4">
          <p className="text-12 text-secondary">
            {label} is not connected for this workspace. A workspace admin must connect it first.
          </p>
          <Link
            href={`/${workspaceSlug}/settings/integrations/`}
            className="inline-flex text-12 text-accent-primary hover:underline"
          >
            Open workspace integrations
          </Link>
        </div>
      </div>
    );
  }

  const handleChange = async (repo: any) => {
    if (!repo) return;
    setIsSaving(true);
    try {
      await projectService.syncProjectRepository(workspaceSlug, projectId, integration.id, provider, {
        name: repo.name,
        owner: repo.owner?.login || repo.owner,
        repository_id: repo.id,
        url: repo.html_url,
      });
      await mutate(syncKey(integration.id, projectId, provider));
      if (provider === "github") {
        await mutate(`GITHUB_PROJECT_PR_${workspaceSlug}_${projectId}`);
      } else {
        await mutate(`GITLAB_PROJECT_MR_${workspaceSlug}_${projectId}`);
      }
      setToast({
        type: TOAST_TYPE.SUCCESS,
        title: `${label} repository linked`,
        message: `${repo.full_name || repo.name} is linked to this project.`,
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
    if (!currentSync?.id) return;
    setIsSaving(true);
    try {
      await projectService.deleteProjectRepositorySync(
        workspaceSlug,
        projectId,
        integration.id,
        provider,
        currentSync.id
      );
      await mutate(syncKey(integration.id, projectId, provider));
      if (provider === "github") {
        await mutate(`GITHUB_PROJECT_PR_${workspaceSlug}_${projectId}`);
      } else {
        await mutate(`GITLAB_PROJECT_MR_${workspaceSlug}_${projectId}`);
      }
      setToast({
        type: TOAST_TYPE.SUCCESS,
        title: "Repository unlinked",
        message: `This project is no longer linked to a ${label} repository.`,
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

  const accountLabel = integration.metadata?.account_login || integration.metadata?.account_name;

  return (
    <div className="rounded-md border border-subtle" aria-label={`${label} project integration`}>
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-subtle px-4 py-3">
        <div className="flex items-center gap-2">
          <h3 className="text-14 font-medium text-primary">{label}</h3>
          <span className="inline-flex items-center gap-1 rounded-sm bg-success-subtle px-2 py-0.5 text-11 text-success-primary">
            <CheckCircle2 className="size-3.5" aria-hidden="true" />
            Connected
          </span>
        </div>
        {accountLabel && <span className="text-12 text-secondary">as {String(accountLabel)}</span>}
      </div>

      <div className="space-y-3 px-4 py-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <p className="text-13 font-medium text-primary">
              {provider === "github" ? "GitHub repository for this project" : "GitLab project for this project"}
            </p>
            <p className="text-11 text-tertiary">
              One repository can be linked to one project. The link applies only to this project.
            </p>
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

        {currentSync && (
          <div className="border-t border-subtle pt-3">
            <p className="pb-2 text-12 font-medium text-primary">
              {provider === "gitlab" ? "Merge requests" : "Pull requests"}
            </p>
            <PullRequestList workspaceSlug={workspaceSlug} projectId={projectId} provider={provider} limit={10} />
          </div>
        )}
      </div>
    </div>
  );
}

export function ProjectIntegrations({ workspaceSlug, projectId }: { workspaceSlug: string; projectId: string }) {
  const { data: workspaceIntegrations, isLoading } = useSWR(
    workspaceSlug ? `PROJECT_TOKEN_INTEGRATIONS_${workspaceSlug}` : null,
    () => (workspaceSlug ? integrationService.getTokenWorkspaceIntegrationsList(workspaceSlug) : null)
  );

  if (isLoading) {
    return <div className="mt-6 text-12 text-tertiary">Loading integrations...</div>;
  }

  const connected = Array.isArray(workspaceIntegrations) ? workspaceIntegrations : [];
  const integrationFor = (provider: RepositoryProvider) =>
    connected.find((item) => item.integration_detail?.provider === provider);

  return (
    <div className="mt-6 space-y-4" aria-label="Project integrations">
      {PROVIDERS.map((provider) => (
        <ProjectProviderCard
          key={provider}
          workspaceSlug={workspaceSlug}
          projectId={projectId}
          provider={provider}
          integration={integrationFor(provider)}
        />
      ))}
    </div>
  );
}
