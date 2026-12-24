/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { Link } from "react-router";
import { AlertCircle, Info, Loader2, Sparkles, X } from "lucide-react";
// plane imports
import { Button } from "@plane/propel/button";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
// services
import { AIService } from "@/services/ai.service";
import type { TAskIssuesResponse } from "@/services/ai.service";

const aiService = new AIService();

const EXAMPLE_QUESTIONS = [
  "Summarise the current project progress.",
  "Which work items are overdue?",
  "Who is assigned to the highest-priority work items?",
];

type Props = {
  workspaceSlug: string;
  onClose?: () => void;
  disabledReason?: string;
};

export function AskGmcJiraPanel(props: Props) {
  const { workspaceSlug, onClose, disabledReason } = props;
  const [question, setQuestion] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [result, setResult] = useState<TAskIssuesResponse | null>(null);
  const [errorMessage, setErrorMessage] = useState("");

  const trimmedQuestion = question.trim();
  const canAsk =
    !disabledReason && trimmedQuestion.length > 0 && trimmedQuestion.length <= 500 && !isLoading;

  const handleAsk = async () => {
    if (!canAsk) return;
    setIsLoading(true);
    setErrorMessage("");
    setResult(null);
    try {
      const res = await aiService.askIssues(workspaceSlug, trimmedQuestion);
      setResult(res);
    } catch (err: any) {
      const message = err?.error || "Some error occurred. Please try again.";
      setErrorMessage(message);
      setToast({ type: TOAST_TYPE.ERROR, title: "Error!", message });
    } finally {
      setIsLoading(false);
    }
  };

  const handleClear = () => {
    setQuestion("");
    setResult(null);
    setErrorMessage("");
  };

  return (
    <div className="space-y-4">
      <div className="flex items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 text-16 font-medium text-primary">
            <Sparkles className="size-5 text-accent-primary" />
            Ask GMC Jira
          </div>
          <p className="mt-1 text-13 text-tertiary">
            Ask any question in plain words. Work answers use work items you can see. It changes nothing.
          </p>
        </div>
        {onClose && (
          <button
            type="button"
            onClick={onClose}
            className="rounded-md p-1 text-tertiary hover:bg-layer-1-hover hover:text-primary"
            aria-label="Close"
          >
            <X className="size-4" />
          </button>
        )}
      </div>

      {disabledReason && (
        <div
          role="status"
          className="flex items-start gap-2 rounded-md border border-subtle bg-layer-1 px-3 py-2.5 text-13 text-secondary"
        >
          <Info className="mt-0.5 size-4 shrink-0 text-tertiary" />
          <p>{disabledReason}</p>
        </div>
      )}

      <form
        onSubmit={(event) => {
          event.preventDefault();
          handleAsk();
        }}
        className="space-y-2"
      >
        <label htmlFor="ai-ask-question" className="text-13 font-medium text-primary">
          Your question
        </label>
        <textarea
          id="ai-ask-question"
          name="question"
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
              event.preventDefault();
              if (canAsk) void handleAsk();
            }
          }}
          rows={3}
          maxLength={500}
          disabled={Boolean(disabledReason) || isLoading}
          placeholder="Example: What is the status of the login bug?"
          className="w-full rounded-md border border-subtle bg-layer-1 px-3 py-2 text-14 text-primary placeholder:text-tertiary focus:border-accent-primary focus:outline-none disabled:cursor-not-allowed disabled:opacity-60"
        />
        <div className="flex flex-wrap items-center justify-between gap-2 text-12 text-tertiary">
          <span>{question.length}/500</span>
          <span>Answers only. No changes are made.</span>
        </div>
        <p className="text-12 text-tertiary">Press Enter to send. Shift+Enter adds a new line.</p>
      </form>

      {question.trim().length === 0 && !isLoading && !result && !errorMessage && !disabledReason && (
        <div className="flex flex-wrap gap-2">
          {EXAMPLE_QUESTIONS.map((example) => (
            <button
              key={example}
              type="button"
              onClick={() => setQuestion(example)}
              className="rounded-full border border-subtle bg-layer-1 px-3 py-1 text-12 text-secondary hover:border-accent-primary hover:text-primary"
            >
              {example}
            </button>
          ))}
        </div>
      )}

      {isLoading && (
        <div
          role="status"
          className="flex items-center gap-3 rounded-md border border-subtle bg-layer-1 px-4 py-3"
        >
          <Loader2 className="size-5 shrink-0 animate-spin text-accent-primary" />
          <div>
            <p className="text-13 font-medium text-primary">Asking GMC Jira...</p>
            <p className="text-12 text-tertiary">Reading your work items and writing the answer.</p>
          </div>
          <div className="ml-auto flex gap-1" aria-hidden="true">
            <span className="size-1.5 animate-bounce rounded-full bg-accent-primary" />
            <span className="size-1.5 animate-bounce rounded-full bg-accent-primary [animation-delay:0.1s]" />
            <span className="size-1.5 animate-bounce rounded-full bg-accent-primary [animation-delay:0.2s]" />
          </div>
        </div>
      )}

      {errorMessage && (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-md bg-danger-subtle px-3 py-2 text-13 text-danger-secondary"
        >
          <AlertCircle className="mt-0.5 size-4 shrink-0" />
          <p>{errorMessage}</p>
        </div>
      )}

      {result && !result.matched && (
        <div
          className="flex items-start gap-2 rounded-md bg-warning-subtle px-3 py-2 text-13 text-warning-primary"
          role="alert"
        >
          <Info className="mt-0.5 size-4 shrink-0" />
          <p>{result.answer || "No matching work item found. Try asking in another way."}</p>
        </div>
      )}

      {result && result.matched && (
        <div className="space-y-3 rounded-md border border-subtle bg-layer-1 p-4">
          <div className="whitespace-pre-wrap text-14 text-primary">{result.answer}</div>
          {result.sources.length > 0 && (
            <div className="space-y-1 border-t border-subtle pt-3">
              <div className="text-12 font-medium tracking-wide text-tertiary uppercase">Sources</div>
              {result.sources.map((source) => (
                <Link
                  key={source.id}
                  to={source.url}
                  className="flex items-center gap-2 rounded-md px-1 py-1 text-13 text-secondary hover:bg-layer-1-hover hover:text-primary"
                >
                  <span className="shrink-0 font-medium text-accent-primary">{source.identifier}</span>
                  <span className="min-w-0 truncate">{source.title}</span>
                  {source.state && <span className="shrink-0 text-tertiary">· {source.state}</span>}
                </Link>
              ))}
            </div>
          )}
        </div>
      )}

      <div className="flex flex-wrap items-center justify-end gap-2">
        {(result || errorMessage) && (
          <Button variant="secondary" onClick={handleClear} disabled={isLoading}>
            Clear
          </Button>
        )}
        {onClose && (
          <Button variant="secondary" onClick={onClose}>
            Close
          </Button>
        )}
        <Button variant="primary" onClick={handleAsk} disabled={!canAsk} loading={isLoading}>
          {isLoading ? "Asking..." : "Ask"}
        </Button>
      </div>
    </div>
  );
}
