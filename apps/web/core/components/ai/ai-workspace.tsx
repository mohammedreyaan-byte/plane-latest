/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { ElementType } from "react";
import { useEffect, useMemo, useState } from "react";
import { observer } from "mobx-react";
import { useParams, useSearchParams } from "react-router";
import { FileText, Info, Sparkles, WandSparkles } from "lucide-react";
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { cn } from "@plane/utils";
import { AskGmcJiraPanel } from "@/components/ai-ask/ask-panel";
import { IssueDraftsPanel } from "@/components/issues/create-from-docx/panel";
import { useInstance } from "@/hooks/store/use-instance";
import { useProject } from "@/hooks/store/use-project";
import { useUserPermissions } from "@/hooks/store/user";

type TAIWorkspaceFeature = "docx" | "ask" | "text";

const FEATURES: {
  key: TAIWorkspaceFeature;
  label: string;
  description: string;
  icon: ElementType;
}[] = [
  {
    key: "docx",
    label: "From DOCX",
    description: "Create work items from a Word document",
    icon: FileText,
  },
  {
    key: "ask",
    label: "Ask GMC Jira",
    description: "Ask questions about your work items",
    icon: Sparkles,
  },
  {
    key: "text",
    label: "Text to Work Items",
    description: "Create work items from pasted text",
    icon: WandSparkles,
  },
];

function featureFromQuery(value: string | null): TAIWorkspaceFeature {
  if (value === "ask" || value === "text") return value;
  return "docx";
}

export const AIWorkspace = observer(function AIWorkspace() {
  const { workspaceSlug } = useParams();
  const slug = workspaceSlug?.toString() ?? "";
  const [searchParams, setSearchParams] = useSearchParams();
  const feature = featureFromQuery(searchParams.get("feature"));
  const { config } = useInstance();
  const { joinedProjectIds, getPartialProjectById } = useProject();
  const { allowPermissions } = useUserPermissions();
  const [selectedProjectId, setSelectedProjectId] = useState<string | null>(null);

  const canUseAI = allowPermissions([EUserPermissions.ADMIN, EUserPermissions.MEMBER], EUserPermissionsLevel.WORKSPACE, slug);

  const projects = useMemo(() => {
    const list = (joinedProjectIds ?? [])
      .map((projectId) => getPartialProjectById(projectId))
      .filter((project): project is NonNullable<typeof project> => Boolean(project));
    return list.filter((project) =>
      allowPermissions(
        [EUserPermissions.ADMIN, EUserPermissions.MEMBER],
        EUserPermissionsLevel.PROJECT,
        slug,
        project.id
      )
    );
  }, [allowPermissions, getPartialProjectById, joinedProjectIds, slug]);

  const queryProject = searchParams.get("project");

  useEffect(() => {
    if (queryProject && projects.some((project) => project.id === queryProject)) {
      setSelectedProjectId((current) => (current === queryProject ? current : queryProject));
    }
  }, [projects, queryProject]);

  useEffect(() => {
    if (!selectedProjectId && projects.length > 0) {
      setSelectedProjectId(projects[0].id);
    }
  }, [projects, selectedProjectId]);

  const selectedProject = projects.find((project) => project.id === selectedProjectId);

  const updateQuery = (updates: { feature?: TAIWorkspaceFeature; project?: string | null }) => {
    const next = new URLSearchParams(searchParams);
    if (updates.feature) next.set("feature", updates.feature);
    if (updates.project !== undefined) {
      if (updates.project) next.set("project", updates.project);
      else next.delete("project");
    }
    setSearchParams(next, { replace: true });
  };

  if (!canUseAI) {
    return (
      <div className="mx-auto w-full max-w-3xl px-4 py-8 sm:px-6">
        <div className="rounded-lg border border-subtle bg-surface-1 p-6">
          <div className="flex items-center gap-2 text-16 font-medium text-primary">
            <Sparkles className="size-5 text-accent-primary" />
            AI
          </div>
          <p className="mt-2 text-13 text-secondary">
            You do not have access to AI features. Ask a workspace admin for access.
          </p>
        </div>
      </div>
    );
  }

  const llmMissing = config !== undefined && !config?.has_llm_configured;
  const askDisabledReason = llmMissing
    ? "AI is not configured. Add an API key and model in God Mode to use Ask GMC Jira."
    : config !== undefined && !config?.is_ai_ask_enabled
      ? "Ask GMC Jira is turned off for this instance."
      : undefined;
  const draftsDisabledReason = llmMissing
    ? "AI is not configured. Add an API key and model in God Mode to use this feature."
    : projects.length === 0
      ? "You need an admin or member role in a project to create work items with AI."
      : undefined;

  return (
    <div className="mx-auto w-full max-w-5xl px-4 py-5 sm:px-6">
      <div className="mb-4">
        <h1 className="text-20 font-semibold text-primary">AI</h1>
        <p className="mt-1 text-13 text-secondary">
          Use AI with your work items. Create work items from a document or pasted text, or ask questions about
          work in this workspace.
        </p>
      </div>

      <div
        role="tablist"
        aria-label="AI features"
        className="mb-4 flex flex-wrap gap-1 rounded-lg border border-subtle bg-layer-1 p-1"
      >
        {FEATURES.map((item) => {
          const Icon = item.icon;
          const isActive = feature === item.key;
          return (
            <button
              key={item.key}
              type="button"
              role="tab"
              id={`ai-tab-${item.key}`}
              aria-selected={isActive}
              aria-controls={`ai-panel-${item.key}`}
              title={item.description}
              onClick={() => updateQuery({ feature: item.key })}
              className={cn(
                "flex flex-1 items-center justify-center gap-1.5 rounded-md px-3 py-2 text-13 font-medium whitespace-nowrap transition-colors sm:flex-none",
                isActive
                  ? "bg-surface-1 text-primary shadow-raised-100"
                  : "text-secondary hover:bg-layer-transparent-hover hover:text-primary"
              )}
            >
              <Icon className="size-4 flex-shrink-0" />
              {item.label}
            </button>
          );
        })}
      </div>

      {feature !== "ask" && (
        <div className="mb-4 flex flex-col gap-1 rounded-lg border border-subtle bg-surface-1 px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
          <label htmlFor="ai-project-select" className="text-13 font-medium text-primary">
            Project
          </label>
          <select
            id="ai-project-select"
            value={selectedProjectId ?? ""}
            disabled={projects.length === 0}
            onChange={(event) => {
              const value = event.target.value || null;
              setSelectedProjectId(value);
              updateQuery({ project: value });
            }}
            className="focus:border-accent-primary w-full rounded-md border border-subtle bg-layer-1 px-3 py-2 text-13 text-primary outline-none disabled:cursor-not-allowed disabled:opacity-60 sm:w-72"
          >
            {projects.length === 0 ? (
              <option value="">No projects available</option>
            ) : (
              projects.map((project) => (
                <option key={project.id} value={project.id}>
                  {project.name}
                </option>
              ))
            )}
          </select>
        </div>
      )}

      <div
        id="ai-panel-docx"
        role="tabpanel"
        aria-labelledby="ai-tab-docx"
        hidden={feature !== "docx"}
        className="overflow-hidden rounded-lg border border-subtle bg-surface-1"
      >
        <IssueDraftsPanel
          key={`docx-${selectedProjectId ?? "none"}`}
          mode="docx"
          workspaceSlug={slug}
          projectId={selectedProject?.id}
          projectName={selectedProject?.name ?? ""}
          disabledReason={draftsDisabledReason}
        />
      </div>

      <div
        id="ai-panel-ask"
        role="tabpanel"
        aria-labelledby="ai-tab-ask"
        hidden={feature !== "ask"}
        className="rounded-lg border border-subtle bg-surface-1 p-5"
      >
        <AskGmcJiraPanel workspaceSlug={slug} disabledReason={askDisabledReason} />
      </div>

      <div
        id="ai-panel-text"
        role="tabpanel"
        aria-labelledby="ai-tab-text"
        hidden={feature !== "text"}
        className="overflow-hidden rounded-lg border border-subtle bg-surface-1"
      >
        <IssueDraftsPanel
          key={`text-${selectedProjectId ?? "none"}`}
          mode="text"
          workspaceSlug={slug}
          projectId={selectedProject?.id}
          projectName={selectedProject?.name ?? ""}
          disabledReason={draftsDisabledReason}
        />
      </div>

      {config !== undefined && !config?.has_llm_configured && (
        <div
          role="status"
          className="mt-4 flex items-start gap-2 rounded-md border border-subtle bg-layer-1 px-3 py-2 text-12 text-secondary"
        >
          <Info className="mt-0.5 size-4 flex-shrink-0 text-tertiary" />
          <p>AI features need an API key and model. A workspace admin can add them in God Mode AI settings.</p>
        </div>
      )}
    </div>
  );
});
