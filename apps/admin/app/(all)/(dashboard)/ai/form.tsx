/**
 * Copyright (c) 2023-present Plane Software, Inc.
 * SPDX-License-Identifier: AGPL-3.0-only
 */

import { useForm, Controller } from "react-hook-form";
import { Lightbulb } from "lucide-react";
import { Button } from "@plane/propel/button";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import type { IFormattedInstanceConfiguration, TInstanceAIConfigurationKeys } from "@plane/types";
import { ToggleSwitch } from "@plane/ui";
import type { TControllerInputFormField } from "@/components/common/controller-input";
import { ControllerInput } from "@/components/common/controller-input";
import { useInstance } from "@/hooks/store";

type IInstanceAIForm = { config: IFormattedInstanceConfiguration };
type AIFormValues = Record<TInstanceAIConfigurationKeys, string>;
type AIForm = {
  LLM_API_KEY: string;
  LLM_MODEL: string;
  LLM_PROVIDER: string;
  AI_ASK_ENABLED: string;
};

const PROVIDERS = {
  nvidia: {
    label: "NVIDIA NIM",
    model: "nvidia/nemotron-3.5-lightning-30b-a3b",
    keyLabel: "NVIDIA API key",
    keyPlaceholder: "Enter your NVIDIA API key",
    keyHelp: "Use an NVIDIA Developer API key. Get one at build.nvidia.com.",
    keyUrl: "https://build.nvidia.com/",
  },
  anthropic: {
    label: "Claude (Anthropic)",
    model: "claude-sonnet-5-5",
    keyLabel: "Anthropic API key",
    keyPlaceholder: "Enter your Anthropic API key",
    keyHelp: "Use an API key from the Anthropic Console.",
    keyUrl: "https://console.anthropic.com/settings/keys",
  },
  gemini: {
    label: "Gemini (Google)",
    model: "gemini-4-neon",
    keyLabel: "Google AI API key",
    keyPlaceholder: "Enter your Gemini API key",
    keyHelp: "Use a Gemini API key from Google AI Studio.",
    keyUrl: "https://aistudio.google.com/app/apikey",
  },
} as const;

type ProviderKey = keyof typeof PROVIDERS;

export function InstanceAIForm({ config }: IInstanceAIForm) {
  const { updateInstanceConfigurations } = useInstance();
  const initialProvider = (config["LLM_PROVIDER"] in PROVIDERS ? config["LLM_PROVIDER"] : "nvidia") as ProviderKey;
  const {
    handleSubmit,
    control,
    watch,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm<AIForm>({
    defaultValues: {
      LLM_API_KEY: config["LLM_API_KEY"] || "",
      LLM_MODEL: config["LLM_MODEL"] || PROVIDERS[initialProvider].model,
      LLM_PROVIDER: initialProvider,
      AI_ASK_ENABLED: config["AI_ASK_ENABLED"] || "0",
    },
  });

  const selectedProviderKey = watch("LLM_PROVIDER");
  const provider = (selectedProviderKey in PROVIDERS ? selectedProviderKey : "nvidia") as ProviderKey;
  const selectedProvider = PROVIDERS[provider];
  const aiAskEnabled = Boolean(parseInt(watch("AI_ASK_ENABLED") ?? "0"));
  const aiFormFields: TControllerInputFormField[] = [
    {
      key: "LLM_MODEL",
      type: "text",
      label: "Model ID",
      description:
        "Use a model ID enabled for your provider account. This field can be updated as model catalogs change.",
      placeholder: selectedProvider.model,
      error: Boolean(errors.LLM_MODEL),
      required: false,
    },
    {
      key: "LLM_API_KEY",
      type: "password",
      label: selectedProvider.keyLabel,
      description: (
        <>
          {selectedProvider.keyHelp}{" "}
          <a
            href={selectedProvider.keyUrl}
            target="_blank"
            rel="noreferrer"
            className="text-accent-primary hover:underline"
          >
            Open provider console
          </a>
        </>
      ),
      placeholder: selectedProvider.keyPlaceholder,
      error: Boolean(errors.LLM_API_KEY),
      required: true,
    },
  ];

  const onSubmit = async (formData: AIForm) => {
    const payload: Partial<AIFormValues> = {
      LLM_API_KEY: formData.LLM_API_KEY,
      LLM_MODEL: formData.LLM_MODEL,
      LLM_PROVIDER: formData.LLM_PROVIDER as ProviderKey,
      AI_ASK_ENABLED: formData.AI_ASK_ENABLED,
    };
    await updateInstanceConfigurations(payload)
      .then(() => setToast({ type: TOAST_TYPE.SUCCESS, title: "Success", message: "AI Settings updated successfully" }))
      .catch((err) => {
        console.error(err);
        setToast({ type: TOAST_TYPE.ERROR, title: "Error", message: "AI settings could not be saved" });
      });
  };

  return (
    <div className="min-w-0 space-y-8">
      <div className="space-y-3">
        <div>
          <div className="pb-1 text-18 font-medium text-primary">AI provider</div>
          <div className="text-13 font-regular text-tertiary">
            Choose which provider powers AI features across this GMC Jira instance. Configuration is managed only here in
            God Mode.
          </div>
        </div>
        <fieldset className="min-w-0 space-y-2">
          <legend className="text-13 text-tertiary">Provider</legend>
          <Controller
            control={control}
            name="LLM_PROVIDER"
            render={({ field }) => (
              <div className="grid min-w-0 grid-cols-1 gap-2 sm:grid-cols-3" role="radiogroup" aria-label="AI provider">
                {Object.entries(PROVIDERS).map(([key, value]) => (
                  <label
                    key={key}
                    className={`flex min-w-0 cursor-pointer items-center gap-2 rounded-md border px-3 py-2.5 text-14 transition-colors ${
                      field.value === key
                        ? "border-accent-primary bg-accent-subtle text-accent-primary"
                        : "bg-primary border-subtle text-secondary hover:bg-layer-1-hover"
                    }`}
                  >
                    <input
                      type="radio"
                      name={field.name}
                      value={key}
                      checked={field.value === key}
                      onChange={() => {
                        const nextProvider = key as ProviderKey;
                        field.onChange(nextProvider);
                        setValue("LLM_MODEL", PROVIDERS[nextProvider].model);
                        setValue("LLM_API_KEY", "");
                      }}
                      className="accent-blue-600 size-4 shrink-0"
                    />
                    <span className="min-w-0 break-words">{value.label}</span>
                  </label>
                ))}
              </div>
            )}
          />
        </fieldset>
        <div className="grid min-w-0 grid-cols-1 gap-x-8 gap-y-6 xl:grid-cols-2">
          {aiFormFields.map((field) => (
            <div key={field.key} className="min-w-0">
              <ControllerInput
                control={control}
                type={field.type}
                name={field.key}
                label={field.label}
                description={field.description}
                placeholder={field.placeholder}
                error={field.error}
                required={field.required}
              />
            </div>
          ))}
        </div>
      </div>
      <div className="flex w-full items-center gap-14 rounded-sm border-t border-subtle pt-6">
        <div className="grow">
          <div className="pb-1 text-16 font-medium">Ask GMC Jira</div>
          <div className="text-11 leading-5 font-regular text-tertiary">
            Lets workspace members ask questions about work items. Answers come only from work items they can see. It
            creates, edits and closes nothing.
          </div>
        </div>
        <div className="shrink-0 pr-4">
          <ToggleSwitch value={aiAskEnabled} onChange={(value) => setValue("AI_ASK_ENABLED", value ? "1" : "0", { shouldDirty: true })} size="sm" />
        </div>
      </div>

      <div className="flex flex-col items-start gap-4">
        <Button variant="primary" size="lg" onClick={handleSubmit(onSubmit)} loading={isSubmitting}>
          {isSubmitting ? "Saving" : "Save changes"}
        </Button>
        <div className="flex w-full min-w-0 items-start gap-2 rounded-sm border border-accent-subtle bg-accent-subtle px-4 py-2 text-caption-sm-regular text-accent-secondary">
          <Lightbulb className="mt-0.5 size-4 shrink-0" />
          <div className="min-w-0 break-words">
            Your API key is encrypted in instance settings and is used only by the server for the selected provider.
          </div>
        </div>
      </div>
    </div>
  );
}
