/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import type { TDocxIssueDraft } from "@/services/ai.service";
import {
  createDraftsSequentially,
  getPendingDrafts,
  toDescriptionHtml,
  validateDocxFile,
  type TIssueDraftItem,
} from "./utils";

function makeDraft(id: string, updates: Partial<TIssueDraftItem> = {}): TIssueDraftItem {
  const draft: TDocxIssueDraft = {
    title: `Draft ${id}`,
    description: "Implement the feature.",
    acceptance_criteria: [],
    type_id: null,
    type_name: "",
    priority: "none",
    labels: [],
    source_reference: "",
  };
  return { ...draft, id, selected: true, created: false, cycle_id: null, ...updates };
}

describe("DOCX issue draft helpers", () => {
  it("validates .docx extension and the 5 MB limit", () => {
    expect(validateDocxFile({ name: "brief.docx", size: 20 })).toBeNull();
    expect(validateDocxFile({ name: "brief.doc", size: 20 })).toContain(".docx");
    expect(validateDocxFile({ name: "brief.docx", size: 20, type: "text/plain" })).toContain("valid Word document");
    expect(validateDocxFile({ name: "brief.docx", size: 0 })).toContain("larger than 0 bytes");
    expect(validateDocxFile({ name: "brief.docx", size: 5 * 1024 * 1024 + 1 })).toContain("5 MB");
  });

  it("escapes generated content before converting it to issue HTML", () => {
    const draft = makeDraft("1", {
      description: "<script>alert('bad')</script>",
      acceptance_criteria: ["No <script> tags"],
      source_reference: "Overview & scope",
    });

    const html = toDescriptionHtml(draft);

    expect(html).not.toContain("<script>");
    expect(html).toContain("&lt;script&gt;");
    expect(html).toContain("Acceptance criteria:");
    expect(html).toContain("Source: Overview &amp; scope");
  });

  it("excludes deselected and already-created drafts from a create retry", () => {
    const drafts = [
      makeDraft("selected"),
      makeDraft("unselected", { selected: false }),
      makeDraft("created", { created: true }),
    ];

    expect(getPendingDrafts(drafts).map((draft) => draft.id)).toEqual(["selected"]);
  });

  it("creates drafts sequentially and retains successful results when one fails", async () => {
    const drafts = [makeDraft("one"), makeDraft("two"), makeDraft("three")];
    const attempts: string[] = [];
    const created: string[] = [];
    const result = await createDraftsSequentially(
      drafts,
      async (draft) => {
        attempts.push(draft.id);
        if (draft.id === "two") throw new Error("simulated failure");
      },
      (id) => created.push(id)
    );

    expect(attempts).toEqual(["one", "two", "three"]);
    expect(created).toEqual(["one", "three"]);
    expect(result).toEqual({ createdCount: 2, failedCount: 1 });
    expect(getPendingDrafts(drafts.filter((draft) => !created.includes(draft.id))).map((draft) => draft.id)).toEqual([
      "two",
    ]);
  });
});
