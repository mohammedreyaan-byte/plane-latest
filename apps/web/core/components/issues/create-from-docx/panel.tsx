/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect, useRef, useState } from "react";
import { observer } from "mobx-react";
import { FileText, Loader2, Sparkles, Trash2, Upload } from "lucide-react";
import { ISSUE_PRIORITIES } from "@plane/constants";
import { Button } from "@plane/propel/button";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import type { TIssue } from "@plane/types";
import { useCycle } from "@/hooks/store/use-cycle";
import type { TDocxIssueDraftsResponse } from "@/services/ai.service";
import { AIService } from "@/services/ai.service";
import { IssueService } from "@/services/issue/issue.service";
import type { TIssueDraftItem } from "./utils";
import { createDraftsSequentially, getPendingDrafts, toDescriptionHtml, toDraftItem, validateDocxFile } from "./utils";

export type TIssueDraftsMode = "docx" | "text";
type DraftItem = TIssueDraftItem;
type CycleOption = { id: string; name: string; isCurrent: boolean };

const MAX_TEXT_CHARS = 60_000;
const aiService = new AIService();
const issueService = new IssueService();

type Props = {
  mode: TIssueDraftsMode;
  workspaceSlug: string;
  projectId: string | undefined;
  projectName: string;
  onClose?: () => void;
  disabledReason?: string;
};

export const IssueDraftsPanel = observer(function IssueDraftsPanel(props: Props) {
  const { mode, workspaceSlug, projectId, projectName, onClose, disabledReason } = props;
  const isDocx = mode === "docx";
  const idPrefix = `ai-${mode}`;
  const { fetchAllCycles, getProjectCycleDetails } = useCycle();
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [pastedText, setPastedText] = useState("");
  const [drafts, setDrafts] = useState<DraftItem[]>([]);
  const [typeOptions, setTypeOptions] = useState<TDocxIssueDraftsResponse["type_options"]>([]);
  const [labelOptions, setLabelOptions] = useState<TDocxIssueDraftsResponse["label_options"]>([]);
  const [instructions, setInstructions] = useState("");
  const [documentSummary, setDocumentSummary] = useState("");
  const [ideas, setIdeas] = useState<TDocxIssueDraftsResponse["ideas"]>([]);
  const [error, setError] = useState("");
  const [isGenerating, setIsGenerating] = useState(false);
  const [isCreating, setIsCreating] = useState(false);
  const [createSummary, setCreateSummary] = useState("");

  useEffect(() => {
    if (!workspaceSlug || !projectId) return;
    void fetchAllCycles(workspaceSlug, projectId);
  }, [fetchAllCycles, projectId, workspaceSlug]);

  const now = Date.now();
  const cycleOptions: CycleOption[] = (projectId ? (getProjectCycleDetails(projectId) ?? []) : [])
    .filter(
      (cycle) =>
        !cycle.archived_at &&
        cycle.status?.toLowerCase() !== "completed" &&
        !(cycle.end_date && new Date(cycle.end_date).getTime() < now)
    )
    .map((cycle) => ({
      id: cycle.id,
      name: cycle.name,
      isCurrent: cycle.status?.toLowerCase() === "current",
      sortOrder: cycle.sort_order ?? 0,
    }))
    .sort((a, b) => Number(b.isCurrent) - Number(a.isCurrent) || a.sortOrder - b.sortOrder)
    .map(({ id, name, isCurrent }) => ({ id, name, isCurrent }));

  const busy = isGenerating || isCreating;
  const textValue = pastedText.trim();
  const textTooLong = pastedText.length > MAX_TEXT_CHARS;
  const hasSource = isDocx ? Boolean(file) : textValue.length > 0 && !textTooLong;
  const canGenerate = Boolean(projectId && workspaceSlug && hasSource && !busy && !disabledReason);
  const canReset = Boolean(file || pastedText || drafts.length > 0 || documentSummary || ideas.length > 0 || error);

  const clearResults = () => {
    setDrafts([]);
    setTypeOptions([]);
    setLabelOptions([]);
    setDocumentSummary("");
    setIdeas([]);
    setError("");
    setCreateSummary("");
  };

  const resetAll = () => {
    if (busy) return;
    setFile(null);
    setPastedText("");
    setInstructions("");
    clearResults();
    if (fileInputRef.current) fileInputRef.current.value = "";
  };

  const handleFileChange = (selectedFile?: File) => {
    clearResults();
    if (!selectedFile) {
      setFile(null);
      return;
    }
    const validationError = validateDocxFile(selectedFile);
    if (validationError) {
      setFile(null);
      setError(validationError);
      return;
    }
    setFile(selectedFile);
  };

  const handleTextChange = (value: string) => {
    setPastedText(value);
    if (error) setError("");
    if (createSummary) setCreateSummary("");
    if (drafts.length > 0 || documentSummary || ideas.length > 0) clearResults();
  };

  const handleGenerateDrafts = async () => {
    if (!canGenerate || !projectId || !workspaceSlug) return;
    if (isDocx && !file) {
      setError("Choose a .docx file to continue.");
      return;
    }
    if (!isDocx) {
      if (!textValue) {
        setError("Paste some text to continue.");
        return;
      }
      if (textTooLong) {
        setError("The text is too long to process. Shorten it and try again.");
        return;
      }
    }
    setIsGenerating(true);
    clearResults();
    try {
      const response = isDocx
        ? await aiService.createIssueDraftsFromDocx(workspaceSlug, projectId, file!, instructions)
        : await aiService.createIssueDraftsFromText(workspaceSlug, projectId, textValue, instructions);
      setDrafts(response.drafts.map(toDraftItem));
      setTypeOptions(response.type_options);
      setLabelOptions(response.label_options);
      setDocumentSummary(response.summary);
      setIdeas(response.ideas);
      if (response.drafts.length === 0) {
        setError(
          isDocx
            ? "No issue drafts were generated. Try another document or add more detail."
            : "No work items were generated. Try again or add more detail."
        );
      }
    } catch (requestError: any) {
      setError(
        requestError?.error ||
          (isDocx
            ? "Could not generate issue drafts. Please try again."
            : "Could not generate work items. Please try again.")
      );
    } finally {
      setIsGenerating(false);
    }
  };

  const updateDraft = (draftId: string, update: Partial<DraftItem>) => {
    setDrafts((current) => current.map((draft) => (draft.id === draftId ? { ...draft, ...update } : draft)));
  };

  const handleCreateIssues = async () => {
    if (isCreating || isGenerating || !workspaceSlug || !projectId) return;
    const pendingDrafts = getPendingDrafts(drafts);
    if (pendingDrafts.length === 0) return;

    setIsCreating(true);
    setError("");
    let cycleFailures = 0;
    const { createdCount, failedCount } = await createDraftsSequentially(
      pendingDrafts,
      async (draft) => {
        const payload: Partial<TIssue> = {
          name: draft.title.trim(),
          project_id: projectId,
          description_html: toDescriptionHtml(draft),
          priority: draft.priority,
          type_id: draft.type_id || undefined,
          label_ids: draft.labels.map((label) => label.id),
        };
        const created = await issueService.createIssue(workspaceSlug, projectId, payload);
        if (draft.cycle_id && created?.id) {
          try {
            await issueService.addIssueToCycle(workspaceSlug, projectId, draft.cycle_id, { issues: [created.id] });
          } catch {
            cycleFailures += 1;
          }
        }
        return created;
      },
      (draftId) => updateDraft(draftId, { created: true })
    );

    setIsCreating(false);
    const cycleNote = cycleFailures
      ? ` ${cycleFailures} created work item${cycleFailures === 1 ? " was" : "s were"} not added to the selected cycle.`
      : "";
    const summary = `${createdCount} work item${createdCount === 1 ? "" : "s"} created${failedCount ? `; ${failedCount} failed and can be retried` : ""}.${cycleNote}`;
    setCreateSummary(summary);
    if (failedCount) {
      setError("Some work items could not be created. Review the remaining drafts and retry.");
    } else if (cycleFailures) {
      setError("Some work items were created but could not be added to the selected cycle. Add them to the cycle from the work item.");
    } else {
      setToast({ type: TOAST_TYPE.SUCCESS, title: "Work items created", message: summary });
    }
  };

  const selectedCount = getPendingDrafts(drafts).length;
  const title = isDocx ? "From DOCX" : "Text to Work Items";
  const subtitle = isDocx
    ? "Upload a Word document and turn its content into work items."
    : "Paste any text and turn it into work items.";

  return (
    <div className={onClose ? "flex max-h-[90vh] flex-col" : "flex flex-col"}>
      <div className="flex items-start gap-3 border-b border-subtle px-5 py-4">
        <div className="mt-0.5 grid size-9 flex-shrink-0 place-items-center rounded-md bg-accent-subtle text-accent-primary">
          {isDocx ? <FileText className="size-4" /> : <Sparkles className="size-4" />}
        </div>
        <div className="min-w-0 flex-1">
          <h2 className="text-18 font-semibold text-primary">{title}</h2>
          <p className="mt-1 text-13 text-secondary">
            {subtitle} {projectName ? `Created in ${projectName}.` : "Choose a project to start."}
          </p>
        </div>
        {onClose && (
          <button
            type="button"
            aria-label="Close"
            disabled={busy}
            onClick={onClose}
            className="rounded-sm px-2 py-1 text-18 text-tertiary hover:bg-layer-1 disabled:opacity-50"
          >
            ×
          </button>
        )}
      </div>

      <div className="vertical-scrollbar flex-1 space-y-4 overflow-y-auto px-5 py-4">
        {disabledReason && (
          <div
            role="status"
            className="rounded-md border border-subtle bg-layer-1 px-4 py-3 text-13 text-secondary"
          >
            {disabledReason}
          </div>
        )}

        <div className="rounded-md border border-accent-subtle bg-accent-subtle px-4 py-3 text-13 text-secondary">
          {isDocx
            ? "Choose a .docx file up to 5 MB. AI will summarize it, suggest ideas, and prepare editable work items. Nothing is created until you review the drafts and click Create."
            : `Paste any text up to 60,000 characters. AI will turn it into editable work items. Nothing is created until you review the drafts and click Create.`}
        </div>

        {isDocx ? (
          <div className="grid grid-cols-1 items-center gap-3 rounded-md border border-subtle p-4 md:grid-cols-[auto_minmax(0,1fr)] xl:grid-cols-[auto_minmax(0,1fr)_18rem_auto]">
            <input
              ref={fileInputRef}
              type="file"
              accept=".docx,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
              className="sr-only"
              aria-label="Choose a Word document"
              disabled={busy}
              onChange={(event) => handleFileChange(event.target.files?.[0])}
            />
            <Button
              variant="secondary"
              size="lg"
              onClick={() => fileInputRef.current?.click()}
              disabled={busy || Boolean(disabledReason)}
            >
              <span className="flex items-center gap-2">
                <Upload className="size-4" />
                Choose DOCX
              </span>
            </Button>
            <div className="min-w-0 text-13 text-secondary" title={file?.name}>
              <span className="block truncate">{file?.name ?? "No document selected"}</span>
            </div>
            <FocusInput
              id={`${idPrefix}-focus`}
              value={instructions}
              disabled={busy}
              onChange={setInstructions}
              onEnter={handleGenerateDrafts}
            />
            <Button
              variant="primary"
              size="lg"
              onClick={handleGenerateDrafts}
              disabled={!canGenerate}
              loading={isGenerating}
            >
              {isGenerating ? "Generating ideas & drafts" : "Generate ideas & drafts"}
            </Button>
          </div>
        ) : (
          <div className="space-y-3 rounded-md border border-subtle p-4">
            <div className="flex items-center justify-between gap-2">
              <label htmlFor={`${idPrefix}-source`} className="text-13 font-medium text-primary">
                Content to process
              </label>
              <span className={`text-12 ${textTooLong ? "text-danger-primary" : "text-tertiary"}`}>
                {pastedText.length.toLocaleString()}/{MAX_TEXT_CHARS.toLocaleString()}
              </span>
            </div>
            <textarea
              id={`${idPrefix}-source`}
              value={pastedText}
              rows={9}
              maxLength={MAX_TEXT_CHARS}
              disabled={busy || Boolean(disabledReason)}
              onChange={(event) => handleTextChange(event.target.value)}
              onKeyDown={(event) => {
                if (
                  event.key === "Enter" &&
                  (event.metaKey || event.ctrlKey) &&
                  !event.nativeEvent.isComposing
                ) {
                  event.preventDefault();
                  void handleGenerateDrafts();
                }
              }}
              placeholder="Paste requirements, meeting notes, a bug report, or a task list here. Example: 'Add password reset by email. Users report login timeout issues on mobile.'"
              className="focus:border-accent-primary vertical-scrollbar w-full resize-y rounded-md border border-subtle bg-surface-1 px-3 py-2 text-13 text-primary placeholder:text-tertiary focus:outline-none disabled:cursor-not-allowed disabled:opacity-60"
            />
            <p className="text-12 text-tertiary">Press Ctrl/⌘ + Enter to process.</p>
            <div className="grid grid-cols-1 items-end gap-3 md:grid-cols-[minmax(0,1fr)_auto]">
              <div className="min-w-0">
                <label htmlFor={`${idPrefix}-focus`} className="mb-1 block text-12 font-medium text-secondary">
                  Optional focus
                </label>
                <FocusInput
                  id={`${idPrefix}-focus`}
                  value={instructions}
                  disabled={busy}
                  onChange={setInstructions}
                  onEnter={handleGenerateDrafts}
                />
              </div>
              <Button
                variant="primary"
                size="lg"
                onClick={handleGenerateDrafts}
                disabled={!canGenerate}
                loading={isGenerating}
              >
                {isGenerating ? "Processing text" : "Process text"}
              </Button>
            </div>
          </div>
        )}

        {isGenerating && (
          <div
            role="status"
            aria-live="polite"
            className="flex items-center gap-3 rounded-md border border-subtle bg-layer-1 px-4 py-3"
          >
            <Loader2 className="size-5 shrink-0 animate-spin text-accent-primary" />
            <div>
              <p className="text-13 font-medium text-primary">
                {isDocx ? "Reading your document..." : "Processing your text..."}
              </p>
              <p className="text-12 text-tertiary">AI is preparing editable work item drafts.</p>
            </div>
          </div>
        )}
        {isCreating && (
          <div
            role="status"
            aria-live="polite"
            className="flex items-center gap-3 rounded-md border border-subtle bg-layer-1 px-4 py-3"
          >
            <Loader2 className="size-5 shrink-0 animate-spin text-accent-primary" />
            <div>
              <p className="text-13 font-medium text-primary">Creating work items...</p>
              <p className="text-12 text-tertiary">Saving the selected drafts to the project.</p>
            </div>
          </div>
        )}
        {error && (
          <div
            role="alert"
            className="rounded-md border border-danger-subtle bg-danger-subtle px-4 py-3 text-13 text-danger-primary"
          >
            {error}
          </div>
        )}
        {createSummary && (
          <div role="status" className="rounded-md border border-subtle bg-layer-1 px-4 py-3 text-13 text-secondary">
            {createSummary}
          </div>
        )}

        {(documentSummary || ideas.length > 0) && (
          <section
            aria-labelledby={`${idPrefix}-insights-heading`}
            className="space-y-3 rounded-md border border-accent-subtle bg-accent-subtle/30 p-4"
          >
            <div>
              <h3 id={`${idPrefix}-insights-heading`} className="text-15 font-medium text-primary">
                AI ideas from this content
              </h3>
              {documentSummary && <p className="mt-1 text-13 text-secondary">{documentSummary}</p>}
            </div>
            {ideas.length > 0 && (
              <ul className="grid grid-cols-1 gap-2 md:grid-cols-2">
                {ideas.map((idea) => (
                  <li
                    key={`${idea.title}-${idea.category}-${idea.source_reference}-${idea.detail}`}
                    className="rounded-md border border-subtle bg-surface-1 p-3"
                  >
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-13 font-medium text-primary">{idea.title}</span>
                      <span className="rounded bg-layer-1 px-1.5 py-0.5 text-11 text-secondary capitalize">
                        {idea.category}
                      </span>
                      {idea.basis === "inferred" && <span className="text-11 text-tertiary">Inferred suggestion</span>}
                    </div>
                    <p className="mt-1 text-12 text-secondary">{idea.detail}</p>
                    {idea.source_reference && (
                      <p className="mt-2 text-11 text-tertiary">Source: {idea.source_reference}</p>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </section>
        )}

        {drafts.length > 0 && (
          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="text-15 font-medium text-primary">Review work items</h3>
                <p className="text-12 text-secondary">
                  Edit suggestions, remove drafts you don’t need, then create the selected work items.
                </p>
              </div>
              <span className="text-12 text-tertiary">
                {drafts.filter((draft) => draft.created).length} created · {selectedCount} selected
              </span>
            </div>

            {drafts.map((draft, index) => (
              <article key={draft.id} className="space-y-3 rounded-md border border-subtle p-4">
                <div className="flex items-start gap-3">
                  <input
                    type="checkbox"
                    aria-label={`Include work item draft ${index + 1}`}
                    checked={draft.selected || draft.created}
                    disabled={draft.created || isCreating}
                    onChange={(event) => updateDraft(draft.id, { selected: event.target.checked })}
                    className="mt-1 size-4 accent-[var(--accent-primary)]"
                  />
                  <div className="min-w-0 flex-1 space-y-3">
                    <div>
                      <label
                        className="mb-1 block text-12 font-medium text-secondary"
                        htmlFor={`${idPrefix}-title-${index}`}
                      >
                        Title
                      </label>
                      <input
                        id={`${idPrefix}-title-${index}`}
                        value={draft.title}
                        maxLength={180}
                        disabled={draft.created || isCreating}
                        onChange={(event) => updateDraft(draft.id, { title: event.target.value })}
                        className="focus:border-accent-primary w-full rounded-md border border-subtle bg-surface-1 px-3 py-2 text-13 text-primary outline-none disabled:opacity-60"
                      />
                    </div>
                    <div>
                      <label
                        className="mb-1 block text-12 font-medium text-secondary"
                        htmlFor={`${idPrefix}-description-${index}`}
                      >
                        Description
                      </label>
                      <textarea
                        id={`${idPrefix}-description-${index}`}
                        value={draft.description}
                        rows={4}
                        disabled={draft.created || isCreating}
                        onChange={(event) => updateDraft(draft.id, { description: event.target.value })}
                        className="focus:border-accent-primary w-full resize-y rounded-md border border-subtle bg-surface-1 px-3 py-2 text-13 text-primary outline-none disabled:opacity-60"
                      />
                    </div>
                    <div>
                      <label
                        className="mb-1 block text-12 font-medium text-secondary"
                        htmlFor={`${idPrefix}-criteria-${index}`}
                      >
                        Acceptance criteria
                      </label>
                      <textarea
                        id={`${idPrefix}-criteria-${index}`}
                        value={draft.acceptance_criteria.join("\n")}
                        rows={Math.max(2, Math.min(5, draft.acceptance_criteria.length + 1))}
                        disabled={draft.created || isCreating}
                        onChange={(event) =>
                          updateDraft(draft.id, {
                            acceptance_criteria: event.target.value
                              .split("\n")
                              .map((item) => item.trim())
                              .filter(Boolean),
                          })
                        }
                        placeholder="One completion check per line"
                        className="focus:border-accent-primary w-full resize-y rounded-md border border-subtle bg-surface-1 px-3 py-2 text-13 text-primary outline-none disabled:opacity-60"
                      />
                    </div>
                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
                      <div>
                        <label
                          className="mb-1 block text-12 font-medium text-secondary"
                          htmlFor={`${idPrefix}-type-${index}`}
                        >
                          Work item type
                        </label>
                        <select
                          id={`${idPrefix}-type-${index}`}
                          value={draft.type_id ?? ""}
                          disabled={draft.created || isCreating}
                          onChange={(event) => {
                            const selectedType = typeOptions.find((option) => option.id === event.target.value);
                            updateDraft(draft.id, {
                              type_id: selectedType?.id ?? null,
                              type_name: selectedType?.name ?? "",
                            });
                          }}
                          className="focus:border-accent-primary w-full rounded-md border border-subtle bg-surface-1 px-3 py-2 text-13 text-primary outline-none disabled:opacity-60"
                        >
                          <option value="">Use project default</option>
                          {typeOptions.map((option) => (
                            <option key={option.id} value={option.id}>
                              {option.name}
                            </option>
                          ))}
                        </select>
                      </div>
                      <div>
                        <label
                          className="mb-1 block text-12 font-medium text-secondary"
                          htmlFor={`${idPrefix}-cycle-${index}`}
                        >
                          Sprint / cycle
                        </label>
                        <select
                          id={`${idPrefix}-cycle-${index}`}
                          value={draft.cycle_id ?? ""}
                          disabled={draft.created || isCreating || cycleOptions.length === 0}
                          onChange={(event) => updateDraft(draft.id, { cycle_id: event.target.value || null })}
                          className="focus:border-accent-primary w-full rounded-md border border-subtle bg-surface-1 px-3 py-2 text-13 text-primary outline-none disabled:opacity-60"
                        >
                          <option value="">
                            {cycleOptions.length === 0 ? "No cycles in this project" : "No cycle"}
                          </option>
                          {cycleOptions.map((cycle) => (
                            <option key={cycle.id} value={cycle.id}>
                              {cycle.name}
                              {cycle.isCurrent ? " (current)" : ""}
                            </option>
                          ))}
                        </select>
                      </div>
                      <div>
                        <label
                          className="mb-1 block text-12 font-medium text-secondary"
                          htmlFor={`${idPrefix}-priority-${index}`}
                        >
                          Suggested priority
                        </label>
                        <select
                          id={`${idPrefix}-priority-${index}`}
                          value={draft.priority}
                          disabled={draft.created || isCreating}
                          onChange={(event) =>
                            updateDraft(draft.id, { priority: event.target.value as DraftItem["priority"] })
                          }
                          className="focus:border-accent-primary w-full rounded-md border border-subtle bg-surface-1 px-3 py-2 text-13 text-primary outline-none disabled:opacity-60"
                        >
                          {ISSUE_PRIORITIES.map((priority) => (
                            <option key={priority.key} value={priority.key}>
                              {priority.title}
                            </option>
                          ))}
                        </select>
                      </div>
                    </div>
                    {labelOptions.length > 0 && (
                      <fieldset>
                        <legend className="mb-1 text-12 font-medium text-secondary">Project labels</legend>
                        <div className="flex flex-wrap gap-x-4 gap-y-2">
                          {labelOptions.map((label) => (
                            <label key={label.id} className="flex items-center gap-1.5 text-12 text-secondary">
                              <input
                                type="checkbox"
                                checked={draft.labels.some((item) => item.id === label.id)}
                                disabled={draft.created || isCreating}
                                onChange={(event) => {
                                  const labels = event.target.checked
                                    ? [...draft.labels, label]
                                    : draft.labels.filter((item) => item.id !== label.id);
                                  updateDraft(draft.id, { labels });
                                }}
                                className="size-3.5 accent-[var(--accent-primary)]"
                              />
                              {label.name}
                            </label>
                          ))}
                        </div>
                      </fieldset>
                    )}
                    {draft.source_reference && (
                      <p className="text-12 text-tertiary">Source: {draft.source_reference}</p>
                    )}
                    {draft.created && (
                      <p role="status" className="text-12 font-medium text-success-primary">
                        Created
                      </p>
                    )}
                  </div>
                  {!draft.created && (
                    <button
                      type="button"
                      aria-label={`Remove work item draft ${index + 1}`}
                      disabled={isCreating}
                      onClick={() => setDrafts((current) => current.filter((item) => item.id !== draft.id))}
                      className="rounded-sm p-1 text-tertiary hover:bg-layer-1 hover:text-danger-primary disabled:opacity-50"
                    >
                      <Trash2 className="size-4" />
                    </button>
                  )}
                </div>
              </article>
            ))}
          </div>
        )}
      </div>

      <div className="flex flex-col-reverse gap-2 border-t border-subtle px-5 py-4 sm:flex-row sm:items-center sm:justify-end">
        {canReset && (
          <Button variant="ghost" size="lg" onClick={resetAll} disabled={busy} className="sm:mr-auto">
            Start over
          </Button>
        )}
        {onClose && (
          <Button variant="secondary" size="lg" onClick={onClose} disabled={busy}>
            Close
          </Button>
        )}
        {drafts.length > 0 && (
          <Button
            variant="primary"
            size="lg"
            onClick={handleCreateIssues}
            disabled={selectedCount === 0 || isCreating || isGenerating}
            loading={isCreating}
          >
            {isCreating
              ? "Creating work items"
              : `Create ${selectedCount} work item${selectedCount === 1 ? "" : "s"}`}
          </Button>
        )}
      </div>
    </div>
  );
});

function FocusInput(props: {
  id: string;
  value: string;
  disabled: boolean;
  onChange: (value: string) => void;
  onEnter?: () => void;
}) {
  const { id, value, disabled, onChange, onEnter } = props;
  return (
    <div className="min-w-0">
      <label className="sr-only" htmlFor={id}>
        What should AI focus on?
      </label>
      <input
        id={id}
        value={value}
        maxLength={1000}
        disabled={disabled}
        onChange={(event) => onChange(event.target.value)}
        onKeyDown={(event) => {
          if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
            event.preventDefault();
            onEnter?.();
          }
        }}
        placeholder="Optional focus: risks, improvements, quick wins…"
        className="focus:border-accent-primary w-full rounded-md border border-subtle bg-surface-1 px-3 py-2 text-13 text-primary outline-none disabled:opacity-60"
      />
    </div>
  );
}
