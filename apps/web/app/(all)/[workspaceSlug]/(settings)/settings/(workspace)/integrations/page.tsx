/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import Link from "next/link";
import { ExternalLink } from "lucide-react";
import useSWR from "swr";
// plane imports
import { APP_INTEGRATIONS, EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
// components
import { NotAuthorizedView } from "@/components/auth-screens/not-authorized-view";
import { PageHead } from "@/components/core/page-title";
import { SingleIntegrationCard } from "@/components/integration/single-integration-card";
import { WorkspaceGitIntegrations } from "@/components/integration/workspace-git-integrations";
import { SettingsContentWrapper } from "@/components/settings/content-wrapper";
import { SettingsHeading } from "@/components/settings/heading";
// hooks
import { useWorkspace } from "@/hooks/store/use-workspace";
import { useUserPermissions } from "@/hooks/store/user";
// services
import { IntegrationService } from "@/services/integrations";
// local imports
import type { Route } from "./+types/page";
import { IntegrationsWorkspaceSettingsHeader } from "./header";

const integrationService = new IntegrationService();

function WorkspaceIntegrationsPage({ params }: Route.ComponentProps) {
  const { workspaceSlug } = params;
  const { t } = useTranslation();
  const { currentWorkspace } = useWorkspace();
  const { workspaceUserInfo, allowPermissions } = useUserPermissions();
  // Resolve the role against the route slug. Relying on the router store alone
  // leaves the page dimmed/greyed out during direct navigation before hydration.
  const canPerformWorkspaceAdminActions = allowPermissions(
    [EUserPermissions.ADMIN],
    EUserPermissionsLevel.WORKSPACE,
    workspaceSlug
  );
  const pageTitle = currentWorkspace?.name
    ? `${currentWorkspace.name} - ${t("workspace_settings.settings.integrations.title")}`
    : undefined;
  const { data: tokenAppIntegrations } = useSWR(canPerformWorkspaceAdminActions ? APP_INTEGRATIONS : null, () =>
    canPerformWorkspaceAdminActions ? integrationService.getTokenAppIntegrationsList() : []
  );

  if (workspaceUserInfo && !canPerformWorkspaceAdminActions) {
    return <NotAuthorizedView section="settings" className="h-auto" />;
  }

  return (
    <SettingsContentWrapper header={<IntegrationsWorkspaceSettingsHeader />}>
      <PageHead title={pageTitle} />
      <section className="w-full">
        <SettingsHeading
          title={t("workspace_settings.settings.integrations.heading")}
          description={t("workspace_settings.settings.integrations.description")}
        />
        <div className="mb-4 flex justify-end">
          <Link
            href={`/${workspaceSlug}/settings/integrations/slack/`}
            className="inline-flex items-center gap-1.5 text-12 text-accent-primary hover:underline"
          >
            Configure Slack notifications <ExternalLink className="size-3.5" aria-hidden="true" />
          </Link>
        </div>
        <WorkspaceGitIntegrations workspaceSlug={workspaceSlug} />
        {!!tokenAppIntegrations?.length && (
          <div className="mt-8" aria-label="Token-based Git integrations">
            <h3 className="mb-3 text-14 font-medium text-primary">Connect with a personal access token</h3>
            <div className="rounded-md border border-subtle">
              {tokenAppIntegrations.map((integration) => (
                <SingleIntegrationCard key={integration.id} workspaceSlug={workspaceSlug} integration={integration} />
              ))}
            </div>
          </div>
        )}
      </section>
    </SettingsContentWrapper>
  );
}

export default observer(WorkspaceIntegrationsPage);
