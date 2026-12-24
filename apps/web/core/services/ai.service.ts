/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// helpers
import { API_BASE_URL } from "@plane/constants";
import type { AI_EDITOR_TASKS } from "@plane/constants";
// services
import { APIService } from "@/services/api.service";
// types
// FIXME:
// import { IGptResponse } from "@plane/types";
// helpers

export type TTaskPayload = {
  casual_score?: number;
  formal_score?: number;
  task: AI_EDITOR_TASKS;
  text_input: string;
};

export type TDocxIssueDraft = {
  title: string;
  description: string;
  acceptance_criteria: string[];
  type_id: string | null;
  type_name: string;
  priority: "urgent" | "high" | "medium" | "low" | "none";
  labels: { id: string; name: string }[];
  source_reference: string;
};

export type TDocxIssueDraftsResponse = {
  project_name: string;
  summary: string;
  ideas: {
    title: string;
    detail: string;
    category: "opportunity" | "risk" | "question" | "enhancement";
    basis: "stated" | "inferred";
    source_reference: string;
  }[];
  drafts: TDocxIssueDraft[];
  type_options: { id: string; name: string }[];
  label_options: { id: string; name: string }[];
};

export type TAskSource = {
  id: string;
  title: string;
  identifier: string;
  project_id: string;
  project_identifier: string;
  project_name: string;
  state: string;
  priority: string;
  url: string;
};

export type TAskIssuesResponse = {
  answer: string;
  sources: TAskSource[];
  matched: boolean;
};

export class AIService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  async createGptTask(workspaceSlug: string, data: { prompt: string; task: string }): Promise<any> {
    return this.post(`/api/workspaces/${workspaceSlug}/ai-assistant/`, data)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response;
      });
  }

  async createIssueDraftsFromDocx(
    workspaceSlug: string,
    projectId: string,
    file: File,
    instructions = ""
  ): Promise<TDocxIssueDraftsResponse> {
    const formData = new FormData();
    formData.append("file", file);
    if (instructions.trim()) formData.append("instructions", instructions.trim());

    return this.post(`/api/workspaces/${workspaceSlug}/projects/${projectId}/ai-issue-drafts-from-docx/`, formData)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async createIssueDraftsFromText(
    workspaceSlug: string,
    projectId: string,
    text: string,
    instructions = ""
  ): Promise<TDocxIssueDraftsResponse> {
    return this.post(`/api/workspaces/${workspaceSlug}/projects/${projectId}/ai-issue-drafts-from-text/`, {
      text,
      instructions: instructions.trim(),
    })
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async askIssues(workspaceSlug: string, question: string): Promise<TAskIssuesResponse> {
    return this.post(`/api/workspaces/${workspaceSlug}/ai-ask-issues/`, { question })
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async performEditorTask(
    workspaceSlug: string,
    data: TTaskPayload
  ): Promise<{
    response: string;
  }> {
    return this.post(`/api/workspaces/${workspaceSlug}/rephrase-grammar/`, data)
      .then((res) => res?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }
}
