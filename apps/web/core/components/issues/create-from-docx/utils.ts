/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { TDocxIssueDraft } from "@/services/ai.service";

export type TIssueDraftItem = TDocxIssueDraft & {
  id: string;
  selected: boolean;
  created: boolean;
  cycle_id: string | null;
};

export function validateDocxFile(file: Pick<File, "name" | "size"> & Partial<Pick<File, "type">>): string | null {
  if (!file.name.toLowerCase().endsWith(".docx")) return "Choose a Word document in .docx format.";
  if (file.size === 0 || file.size > 5 * 1024 * 1024)
    return "Choose a document larger than 0 bytes and no larger than 5 MB.";
  const supportedTypes = [
    "",
    "application/octet-stream",
    "application/zip",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  ];
  if (file.type && !supportedTypes.includes(file.type.toLowerCase()))
    return "Choose a valid Word document in .docx format.";
  return null;
}

export function toDescriptionHtml(draft: TIssueDraftItem): string {
  const parts = [draft.description.trim()];
  if (draft.acceptance_criteria.length > 0) {
    parts.push(`Acceptance criteria:\n${draft.acceptance_criteria.map((item) => `• ${item}`).join("\n")}`);
  }
  if (draft.source_reference.trim()) parts.push(`Source: ${draft.source_reference.trim()}`);
  const escaped = parts
    .join("\n\n")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
  return `<p>${escaped.replaceAll("\n", "<br/>")}</p>`;
}

export function getPendingDrafts(drafts: TIssueDraftItem[]): TIssueDraftItem[] {
  return drafts.filter((draft) => draft.selected && !draft.created);
}

export async function createDraftsSequentially<T extends { id: string }>(
  drafts: T[],
  createIssue: (draft: T) => Promise<unknown>,
  onCreated: (id: string) => void
): Promise<{ createdCount: number; failedCount: number }> {
  let createdCount = 0;
  let failedCount = 0;
  for (const draft of drafts) {
    try {
      await createIssue(draft);
      onCreated(draft.id);
      createdCount += 1;
    } catch {
      failedCount += 1;
    }
  }
  return { createdCount, failedCount };
}

export function toDraftItem(draft: TDocxIssueDraft, index: number): TIssueDraftItem {
  return {
    ...draft,
    id: `${index}-${draft.title}`,
    selected: true,
    created: false,
    cycle_id: null,
  };
}
