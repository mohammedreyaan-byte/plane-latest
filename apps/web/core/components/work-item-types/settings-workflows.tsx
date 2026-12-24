/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import useSWR from "swr";
import { Button } from "@plane/propel/button";
import { LockIcon } from "@plane/propel/icons";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import { cn } from "@plane/utils";
import { useProjectWorkItemTypes } from "@/hooks/use-work-item-types";
import { ProjectService } from "@/services/project/project.service";
import { workItemTypesService } from "@/services/work-item-types.service";
import type { TWorkflow, TWorkflowErrorBody, TWorkflowTransition } from "@/services/work-item-types.service";
import { CloneWorkflowModal } from "./clone-workflow-modal";

const projectService = new ProjectService();

const ROLES = ["admin", "member", "developer", "qa"] as const;
const REQUIRED_FIELDS = ["assignee", "estimate", "priority", "description", "due_date"] as const;

type Props = { workspaceSlug: string; projectId: string; canManage: boolean };

const errorMessage = (e: unknown, fallback: string) =>
  (e as TWorkflowErrorBody | undefined)?.error?.message ?? fallback;

const toggle = (list: string[], value: string) =>
  list.includes(value) ? list.filter((v) => v !== value) : [...list, value];

function Chip(props: { active: boolean; disabled?: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button
      type="button"
      disabled={props.disabled}
      onClick={props.onClick}
      className={cn(
        "rounded-sm border px-1.5 py-0.5 text-11 transition-colors disabled:cursor-not-allowed",
        props.active ? "border-accent-strong bg-accent-primary/10 text-primary" : "border-subtle text-tertiary"
      )}
    >
      {props.children}
    </button>
  );
}

/** Project settings: view and edit who can make each state change, per work item type. */
export const WorkflowsSettings = observer(function WorkflowsSettings({ workspaceSlug, projectId, canManage }: Props) {
  const { isEnabled, rows: projectTypes } = useProjectWorkItemTypes(projectId);
  const [selected, setSelected] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [cloneSource, setCloneSource] = useState<TWorkflow | null>(null);
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [previewRole, setPreviewRole] = useState("");

  const { data: project, mutate: mutateProject } = useSWR(`PROJECT_WIP_${projectId}`, () =>
    projectService.getProject(workspaceSlug, projectId)
  );
  const { data: workflows, mutate: mutateWorkflows } = useSWR(isEnabled ? `WORKFLOWS_${projectId}` : null, () =>
    workItemTypesService.listWorkflows(workspaceSlug, projectId)
  );
  const workflowId = selected ?? workflows?.[0]?.id ?? null;
  const { data: workflow, mutate } = useSWR(workflowId ? `WORKFLOW_${workflowId}` : null, () =>
    workItemTypesService.getWorkflow(workspaceSlug, projectId, workflowId!)
  );

  // Admin-only "test as role" preview. It uses one real work item from the selected workflow.
  const { data: previewIssues } = useSWR(
    canManage && previewRole && workflow?.id ? `WORKFLOW_PREVIEW_ISSUES_${workflow.id}` : null,
    () => workItemTypesService.listProjectIssues(workspaceSlug, projectId, workflow?.issue_type ?? undefined)
  );
  const previewIssueId = previewIssues?.[0]?.id;
  const { data: preview, error: previewError } = useSWR(
    canManage && previewRole && workflow?.id && previewIssueId
      ? `WORKFLOW_PREVIEW_${workflow.id}_${previewIssueId}_${previewRole}`
      : null,
    () =>
      workItemTypesService.getWorkflowAllowedTransitions(
        workspaceSlug,
        projectId,
        workflow!.id,
        previewIssueId!,
        previewRole
      )
  );

  if (!isEnabled) {
    return (
      <p className="rounded-md border border-subtle p-4 text-13 text-secondary">
        Turn on work item types for this project first (Settings, Work item types). Workflows apply once types are on.
      </p>
    );
  }

  const stateName = (stateId: string) => workflow?.states?.find((s) => s.state_id === stateId)?.name ?? stateId;

  const run = async (action: () => Promise<unknown>, success?: string) => {
    setBusy(true);
    try {
      await action();
      await mutate();
      if (success) setToast({ type: TOAST_TYPE.SUCCESS, title: "Saved", message: success });
    } catch (e) {
      setToast({ type: TOAST_TYPE.ERROR, title: "Error", message: errorMessage(e, "Something went wrong.") });
    } finally {
      setBusy(false);
    }
  };

  const patch = (t: TWorkflowTransition, data: Partial<TWorkflowTransition>) =>
    run(() => workItemTypesService.updateTransition(workspaceSlug, projectId, workflow!.id, t.id, data));

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center gap-2">
        {workflows?.map((w) => (
          <Chip key={w.id} active={w.id === workflowId} onClick={() => setSelected(w.id)}>
            {w.issue_type_key ? w.name : `${w.name} (project default)`}
          </Chip>
        ))}
        {canManage && workflow && (
          <Button variant="secondary" size="sm" disabled={busy} onClick={() => setCloneSource(workflow)}>
            Clone workflow
          </Button>
        )}
      </div>

      {workflow && (
        <>
          <div className="flex flex-wrap items-center gap-2 text-12 text-secondary">
            <span>States:</span>
            {workflow.states?.map((s) => (
              <span key={s.id} className="rounded-sm bg-layer-1 px-1.5 py-0.5">
                {s.name}
                {s.is_initial ? " (start)" : ""}
                {s.is_final ? " (end)" : ""}
              </span>
            ))}
          </div>

          <div className="space-y-2 rounded-md border border-subtle p-3">
            <div className="flex flex-wrap items-center gap-2 text-12 text-secondary">
              <span className="font-medium text-primary">Work in progress limits</span>
              <span>Leave a limit empty to warn only.</span>
              <Chip
                active={Boolean(project?.board_wip_hard_limit)}
                disabled={!canManage || busy}
                onClick={() =>
                  void run(
                    () =>
                      projectService
                        .updateProject(workspaceSlug, projectId, {
                          board_wip_hard_limit: !project?.board_wip_hard_limit,
                        })
                        .then(() => mutateProject()),
                    "Board WIP policy saved."
                  )
                }
              >
                Hard limit {project?.board_wip_hard_limit ? "on" : "off"}
              </Chip>
            </div>
            <div className="flex flex-wrap items-center gap-3">
              {workflow.states?.map((s) => (
                <label key={`${s.id}-${s.wip_limit ?? "none"}`} className="flex items-center gap-1.5 text-12 text-secondary">
                  <span>{s.name}</span>
                  <input
                    type="number"
                    min={0}
                    disabled={!canManage || busy}
                    defaultValue={s.wip_limit ?? ""}
                    placeholder="off"
                    aria-label={`WIP limit for ${s.name}`}
                    className="w-16 rounded-sm border border-subtle bg-layer-1 px-1.5 py-0.5 text-12 text-primary"
                    onBlur={(e) => {
                      const raw = e.currentTarget.value.trim();
                      const value = raw === "" ? null : Number(raw);
                      if (value !== null && (!Number.isInteger(value) || value < 0)) {
                        setToast({ type: TOAST_TYPE.ERROR, title: "Error", message: "Enter a non-negative whole number." });
                        return;
                      }
                      if (value === s.wip_limit) return;
                      void run(
                        () => workItemTypesService.updateWorkflowState(workspaceSlug, projectId, workflow.id, s.id, { wip_limit: value }),
                        "WIP limit saved."
                      );
                    }}
                  />
                </label>
              ))}
            </div>
          </div>

          <p className="text-12 text-tertiary">
            These rules apply to moves made with the workflow transition action and API. Changing the state
            from a work item&apos;s state menu is not limited by them.
          </p>
          <div className="overflow-x-auto rounded-md border border-subtle">
            <table className="w-full text-left text-13">
              <thead className="bg-layer-1 text-12 text-secondary">
                <tr>
                  <th className="px-3 py-2">Move</th>
                  <th className="px-3 py-2">Who can do it</th>
                  <th className="px-3 py-2">Needs</th>
                  <th className="px-3 py-2" />
                </tr>
              </thead>
              <tbody className="divide-y divide-subtle">
                {workflow.transitions?.map((t) => (
                  <tr key={t.id}>
                    <td className="px-3 py-2 whitespace-nowrap">
                      {stateName(t.from_state_id)} → {stateName(t.to_state_id)}
                    </td>
                    <td className="px-3 py-2">
                      <div className="flex flex-wrap gap-1">
                        {t.allowed_roles.length > 0 && (
                          <span
                            title={`Transition action limited to ${t.allowed_roles.join(", ")}`}
                            className="inline-flex items-center text-tertiary"
                          >
                            <LockIcon className="size-3" />
                          </span>
                        )}
                        {ROLES.map((role) => (
                          <Chip
                            key={role}
                            disabled={!canManage || busy}
                            active={t.allowed_roles.length === 0 || t.allowed_roles.includes(role)}
                            onClick={() => {
                              // An empty list means "any contributor"; make it explicit before removing one role.
                              const base = t.allowed_roles.length === 0 ? [...ROLES] : t.allowed_roles;
                              const next = toggle(base, role);
                              if (next.length === 0) return;
                              void patch(t, { allowed_roles: next });
                            }}
                          >
                            {role}
                          </Chip>
                        ))}
                      </div>
                    </td>
                    <td className="px-3 py-2">
                      <div className="flex flex-wrap gap-1">
                        <Chip
                          disabled={!canManage || busy}
                          active={t.requires_comment}
                          onClick={() => void patch(t, { requires_comment: !t.requires_comment })}
                        >
                          comment
                        </Chip>
                        <Chip
                          disabled={!canManage || busy}
                          active={t.admin_override}
                          onClick={() => void patch(t, { admin_override: !t.admin_override })}
                        >
                          admin override
                        </Chip>
                        {REQUIRED_FIELDS.map((field) => (
                          <Chip
                            key={field}
                            disabled={!canManage || busy}
                            active={t.required_fields.includes(field)}
                            onClick={() => void patch(t, { required_fields: toggle(t.required_fields, field) })}
                          >
                            {field.replace("_", " ")}
                          </Chip>
                        ))}
                      </div>
                    </td>
                    <td className="px-3 py-2 text-right">
                      {canManage && (
                        <button
                          type="button"
                          disabled={busy}
                          className="text-12 text-danger-primary"
                          onClick={() =>
                            run(() =>
                              workItemTypesService.deleteTransition(workspaceSlug, projectId, workflow.id, t.id)
                            )
                          }
                        >
                          Remove
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {canManage && (
            <div className="rounded-md border border-subtle p-3 text-12 text-secondary">
              <div className="flex flex-wrap items-center gap-2">
                <label htmlFor="workflow-preview-role" className="font-medium text-primary">
                  Test as role
                </label>
                <select
                  id="workflow-preview-role"
                  aria-label="Test as role"
                  value={previewRole}
                  onChange={(event) => setPreviewRole(event.target.value)}
                  className="h-8 rounded-md border border-subtle bg-surface-1 px-2 text-13"
                >
                  <option value="">Off</option>
                  {ROLES.map((role) => (
                    <option key={role} value={role}>
                      {role}
                    </option>
                  ))}
                </select>
              </div>
              {previewRole && (
                <div className="mt-2 space-y-1">
                  {previewError ? (
                    <p className="text-danger-primary">{errorMessage(previewError, "Preview unavailable.")}</p>
                  ) : !previewIssueId ? (
                    <p>No work item exists for this type yet.</p>
                  ) : !preview ? (
                    <p>Loading preview…</p>
                  ) : (
                    <>
                      <p>
                        <span className="font-medium text-primary">Allowed as a transition:</span>{" "}
                        {preview.transitions.map((t) => t.to_state_name).join(", ") || "none"}
                      </p>
                      <p>
                        <span className="font-medium text-primary">Not allowed as a transition:</span>{" "}
                        {(preview.denied ?? [])
                          .map((t) => `${t.to_state_name} (${t.reason ?? "restricted"})`)
                          .join("; ") || "none"}
                      </p>
                    </>
                  )}
                </div>
              )}
            </div>
          )}

          {canManage && (
            <div className="flex flex-wrap items-center gap-2">
              {[
                { value: from, set: setFrom, label: "From" },
                { value: to, set: setTo, label: "To" },
              ].map((field) => (
                <select
                  key={field.label}
                  value={field.value}
                  onChange={(e) => field.set(e.target.value)}
                  className="h-8 rounded-md border border-subtle bg-surface-1 px-2 text-13"
                >
                  <option value="">{field.label} state</option>
                  {workflow.states?.map((s) => (
                    <option key={s.id} value={s.state_id}>
                      {s.name}
                    </option>
                  ))}
                </select>
              ))}
              <Button
                variant="secondary"
                size="sm"
                disabled={busy || !from || !to || from === to}
                onClick={() =>
                  run(async () => {
                    await workItemTypesService.createTransition(workspaceSlug, projectId, workflow.id, {
                      from_state_id: from,
                      to_state_id: to,
                      allowed_roles: ["admin", "member"],
                    });
                    setFrom("");
                    setTo("");
                  }, "Move added.")
                }
              >
                Add move
              </Button>
              {workflow.issue_type_key && (
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={busy}
                  onClick={() =>
                    run(
                      () => workItemTypesService.resetWorkflow(workspaceSlug, projectId, workflow.id),
                      "Workflow reset."
                    )
                  }
                >
                  Reset to built-in
                </Button>
              )}
            </div>
          )}
        </>
      )}
      {cloneSource && workflows && (
        <CloneWorkflowModal
          isOpen={Boolean(cloneSource)}
          source={cloneSource}
          projectId={projectId}
          workflows={workflows}
          projectTypes={projectTypes}
          onClose={() => setCloneSource(null)}
          onCreated={async (cloned) => {
            await mutateWorkflows();
            setSelected(cloned.id);
            setToast({ type: TOAST_TYPE.SUCCESS, title: "Workflow cloned", message: `${cloned.name} is ready to configure.` });
          }}
        />
      )}
    </div>
  );
});
