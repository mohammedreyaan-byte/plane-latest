/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState, type FormEvent } from "react";
import { observer } from "mobx-react";
import { useParams } from "next/navigation";
import useSWR, { mutate } from "swr";
import { CheckCircle } from "lucide-react";
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { Button } from "@plane/propel/button";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import { Tooltip } from "@plane/propel/tooltip";
import type { IAppIntegration, IWorkspaceIntegration } from "@plane/types";
import { Loader } from "@plane/ui";
import GithubLogo from "@/app/assets/services/github.png?url";
import GitlabLogo from "@/app/assets/logos/gitlab-logo.svg?url";
import SlackLogo from "@/app/assets/services/slack.png?url";
import { WORKSPACE_INTEGRATIONS } from "@plane/constants";
import { ProjectRepositoryList } from "@/components/integration/project-repository-list";
import { useInstance } from "@/hooks/store/use-instance";
import { useUserPermissions } from "@/hooks/store/user";
import useIntegrationPopup from "@/hooks/use-integration-popup";
import { usePlatformOS } from "@/hooks/use-platform-os";
import { IntegrationService } from "@/services/integrations";

type Props = {
  integration: IAppIntegration;
  workspaceSlug?: string;
};

const integrationDetails: { [key: string]: any } = {
  github: {
    logo: GithubLogo,
    installed: "GitHub is connected. Choose a repository for each project below.",
    notInstalled: "Connect a GitHub account with read access to list repositories and link them to projects.",
  },
  gitlab: {
    logo: GitlabLogo,
    installed: "GitLab is connected. Choose a project for each project below.",
    notInstalled: "Connect a GitLab account with read access to list projects and link them to projects.",
  },
  slack: {
    logo: SlackLogo,
    installed: "Activate Slack on individual projects to sync with specific channels.",
    notInstalled: "Connect with Slack with your GMC Jira workspace to sync project work items.",
  },
};

const integrationService = new IntegrationService();

const tokenHelp: { [key: string]: { label: string; hint: string; url: string } } = {
  github: {
    label: "GitHub access token",
    hint: "Create a token with repository read access (classic scope repo, or fine-grained read access to repositories).",
    url: "https://github.com/settings/tokens",
  },
  gitlab: {
    label: "GitLab access token",
    hint: "Create a personal access token with read_api access. For self-hosted GitLab, use your own GitLab host.",
    url: "https://gitlab.com/-/user_settings/personal_access_tokens",
  },
};

export const SingleIntegrationCard = observer(function SingleIntegrationCard({
  integration,
  workspaceSlug: slugProp,
}: Props) {
  const [deletingIntegration, setDeletingIntegration] = useState(false);
  const [showConnectForm, setShowConnectForm] = useState(false);
  const [accessToken, setAccessToken] = useState("");
  const [connecting, setConnecting] = useState(false);
  const [connectError, setConnectError] = useState("");
  const params = useParams();
  const workspaceSlug = slugProp ?? params.workspaceSlug?.toString();
  const { config } = useInstance();
  const { allowPermissions } = useUserPermissions();

  const isUserAdmin = allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.WORKSPACE);
  const { isMobile } = usePlatformOS();
  const { startAuth, isConnecting: isInstalling } = useIntegrationPopup({
    provider: integration.provider,
    github_app_name: config?.github_app_name || "",
    slack_client_id: config?.slack_client_id || "",
  });
  const isRepositoryProvider = integration.provider === "github" || integration.provider === "gitlab";
  const details = integrationDetails[integration.provider] || integrationDetails.github;
  const help = tokenHelp[integration.provider];

  const { data: workspaceIntegrations } = useSWR(workspaceSlug ? WORKSPACE_INTEGRATIONS(workspaceSlug) : null, () =>
    workspaceSlug ? integrationService.getTokenWorkspaceIntegrationsList(workspaceSlug) : null
  );

  const handleRemoveIntegration = async () => {
    if (!workspaceSlug || !integration || !workspaceIntegrations) return;

    const workspaceIntegrationId = Array.isArray(workspaceIntegrations)
      ? workspaceIntegrations.find((i) => i.integration === integration.id)?.id
      : undefined;

    setDeletingIntegration(true);
    try {
      await integrationService.deleteWorkspaceIntegration(workspaceSlug, workspaceIntegrationId ?? "");
      mutate<IWorkspaceIntegration[]>(
        WORKSPACE_INTEGRATIONS(workspaceSlug),
        (prevData) => prevData?.filter((i) => i.id !== workspaceIntegrationId),
        false
      );
      setShowConnectForm(false);
      setAccessToken("");
      setConnectError("");

      setToast({
        type: TOAST_TYPE.SUCCESS,
        title: "Deleted successfully!",
        message: `${integration.title} integration deleted successfully.`,
      });
    } catch {
      setToast({
        type: TOAST_TYPE.ERROR,
        title: "Error!",
        message: `${integration.title} integration could not be deleted. Please try again.`,
      });
    } finally {
      setDeletingIntegration(false);
    }
  };

  const handleConnect = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!workspaceSlug || !help) return;
    const token = accessToken.trim();
    if (!token) {
      setConnectError("Add an access token to connect.");
      return;
    }
    setConnecting(true);
    setConnectError("");
    try {
      await integrationService.connectTokenWorkspaceIntegration(workspaceSlug, integration.provider, token);
      await mutate(WORKSPACE_INTEGRATIONS(workspaceSlug));
      setAccessToken("");
      setShowConnectForm(false);
      setToast({
        type: TOAST_TYPE.SUCCESS,
        title: `${integration.title} connected`,
        message: `${integration.title} is ready. You can now link repositories to projects.`,
      });
    } catch (error: any) {
      setConnectError(error?.error || `${integration.title} could not be connected. Check the token and try again.`);
    } finally {
      setConnecting(false);
    }
  };

  const isInstalled = Array.isArray(workspaceIntegrations)
    ? workspaceIntegrations.find((i: IWorkspaceIntegration) => i.integration_detail.id === integration.id)
    : undefined;
  const accountLogin = isInstalled?.metadata?.account_login;

  return (
    <div className="border-b border-subtle bg-surface-1">
      <div className="flex items-center justify-between gap-2 px-4 py-6">
        <div className="flex items-start gap-4">
          <div className="h-10 w-10 flex-shrink-0">
            <img src={details.logo} className="h-full w-full object-cover" alt={`${integration.title} Logo`} />
          </div>
          <div>
            <h3 className="flex items-center gap-2 text-body-xs-medium">
              {integration.title}
              {workspaceIntegrations
                ? isInstalled && <CheckCircle className="h-3.5 w-3.5 fill-transparent text-success-primary" />
                : null}
            </h3>
            <p className="text-body-xs-regular text-secondary">
              {workspaceIntegrations ? (isInstalled ? details.installed : details.notInstalled) : "Loading..."}
            </p>
            {isInstalled && accountLogin && <p className="pt-1 text-11 text-tertiary">Connected as {accountLogin}</p>}
          </div>
        </div>

        {workspaceIntegrations ? (
          isInstalled ? (
            <Tooltip
              isMobile={isMobile}
              disabled={isUserAdmin}
              tooltipContent={!isUserAdmin ? "You don't have permission to perform this" : null}
            >
              <Button
                className={`${!isUserAdmin ? "hover:cursor-not-allowed" : ""}`}
                variant="error-fill"
                onClick={() => {
                  if (!isUserAdmin) return;
                  handleRemoveIntegration();
                }}
                disabled={!isUserAdmin}
                loading={deletingIntegration}
              >
                {deletingIntegration ? "Uninstalling..." : "Uninstall"}
              </Button>
            </Tooltip>
          ) : (
            <Tooltip
              isMobile={isMobile}
              disabled={isUserAdmin}
              tooltipContent={!isUserAdmin ? "You don't have permission to perform this" : null}
            >
              <Button
                className={`${!isUserAdmin ? "hover:cursor-not-allowed" : ""}`}
                variant="primary"
                onClick={() => {
                  if (!isUserAdmin) return;
                  if (isRepositoryProvider) {
                    setConnectError("");
                    setShowConnectForm((current) => !current);
                  } else {
                    startAuth();
                  }
                }}
                loading={isInstalling}
              >
                {isInstalling ? "Installing..." : showConnectForm ? "Cancel" : "Install"}
              </Button>
            </Tooltip>
          )
        ) : (
          <Loader>
            <Loader.Item height="32px" width="64px" />
          </Loader>
        )}
      </div>

      {!isInstalled && showConnectForm && help && isUserAdmin && (
        <form onSubmit={handleConnect} className="space-y-3 border-t border-subtle px-4 py-4">
          <div>
            <label htmlFor={`integration-token-${integration.provider}`} className="text-13 font-medium text-primary">
              {help.label}
            </label>
            <input
              id={`integration-token-${integration.provider}`}
              name="access_token"
              type="password"
              autoComplete="off"
              spellCheck={false}
              value={accessToken}
              onChange={(event) => {
                setAccessToken(event.target.value);
                if (connectError) setConnectError("");
              }}
              placeholder={help.label}
              disabled={connecting}
              maxLength={500}
              className="focus:border-accent-primary mt-1 w-full rounded-md border border-subtle bg-layer-1 px-3 py-2 text-14 text-primary placeholder:text-tertiary focus:outline-none disabled:opacity-60"
            />
          </div>
          <p className="text-11 text-tertiary">
            {help.hint}{" "}
            <a href={help.url} target="_blank" rel="noreferrer" className="text-accent-primary hover:underline">
              Open token page
            </a>
            . The token is stored encrypted on the server and is never shown again.
          </p>
          {connectError && (
            <p role="alert" className="text-12 text-danger-secondary">
              {connectError}
            </p>
          )}
          <div className="flex items-center gap-2">
            <Button type="submit" variant="primary" size="sm" loading={connecting} disabled={connecting}>
              {connecting ? "Connecting..." : "Connect"}
            </Button>
            <Button
              type="button"
              variant="secondary"
              size="sm"
              onClick={() => {
                setShowConnectForm(false);
                setAccessToken("");
                setConnectError("");
              }}
              disabled={connecting}
            >
              Cancel
            </Button>
          </div>
        </form>
      )}

      {isInstalled && isRepositoryProvider && (
        <div className="border-t border-subtle px-4 py-4">
          <ProjectRepositoryList
            workspaceSlug={workspaceSlug}
            integration={isInstalled}
            provider={integration.provider as "github" | "gitlab"}
          />
        </div>
      )}
    </div>
  );
});
