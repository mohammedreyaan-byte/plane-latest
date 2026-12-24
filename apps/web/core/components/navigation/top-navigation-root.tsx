/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// components
import type { MouseEvent } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import { useParams, usePathname, useRouter } from "next/navigation";
import { Sparkles } from "lucide-react";
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { Button } from "@plane/propel/button";
import { cn } from "@plane/utils";
import { useCommandPalette } from "@/hooks/store/use-command-palette";
import { useProject } from "@/hooks/store/use-project";
import { useUserPermissions } from "@/hooks/store/user";
import { TopNavPowerK } from "@/components/navigation";
import { UserMenuRoot } from "@/components/workspace/sidebar/user-menu-root";
import { WorkspaceMenuRoot } from "@/components/workspace/sidebar/workspace-menu-root";
import { useAppRailPreferences } from "@/hooks/use-navigation-preferences";
import { Tooltip } from "@plane/propel/tooltip";
import { AppSidebarItem } from "@/components/sidebar/sidebar-item";
import { InboxIcon } from "@plane/propel/icons";
import useSWR from "swr";
import { useWorkspaceNotifications } from "@/hooks/store/notifications";

export const TopNavigationRoot = observer(function TopNavigationRoot() {
  // router
  const { workspaceSlug } = useParams();
  const pathname = usePathname();
  const router = useRouter();
  const workspaceSlugValue = workspaceSlug?.toString();
  // translation
  const { t } = useTranslation();

  // store hooks
  const { unreadNotificationsCount, getUnreadNotificationsCount } = useWorkspaceNotifications();
  const { preferences } = useAppRailPreferences();

  const showLabel = preferences.displayMode === "icon_with_label";

  // Create button (same rules as the sidebar "New work item" button)
  const { toggleCreateIssueModal } = useCommandPalette();
  const { joinedProjectIds } = useProject();
  const { allowPermissions } = useUserPermissions();
  const canCreateIssue =
    joinedProjectIds.length > 0 &&
    allowPermissions([EUserPermissions.ADMIN, EUserPermissions.MEMBER], EUserPermissionsLevel.WORKSPACE);
  const canUseAI = Boolean(workspaceSlugValue) && allowPermissions(
    [EUserPermissions.ADMIN, EUserPermissions.MEMBER],
    EUserPermissionsLevel.WORKSPACE
  );

  const handleAIClick = (event: MouseEvent<HTMLAnchorElement>) => {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    if (pathname?.includes("/ai/")) {
      event.preventDefault();
      const previousPath = window.sessionStorage.getItem("gmc-ai-previous-path");
      window.sessionStorage.removeItem("gmc-ai-previous-path");
      if (previousPath) router.back();
      else router.push(`/${workspaceSlugValue}/`);
      return;
    }
    if (pathname) window.sessionStorage.setItem("gmc-ai-previous-path", `${pathname}${window.location.search}`);
  };

  // Fetch notification count
  useSWR(
    workspaceSlug ? "WORKSPACE_UNREAD_NOTIFICATION_COUNT" : null,
    workspaceSlug ? () => getUnreadNotificationsCount(workspaceSlug.toString()) : null
  );

  // Calculate notification count
  const isMentionsEnabled = unreadNotificationsCount.mention_unread_notifications_count > 0;
  const totalNotifications = isMentionsEnabled
    ? unreadNotificationsCount.mention_unread_notifications_count
    : unreadNotificationsCount.total_unread_notifications_count;

  return (
    <>
      <div
        className={cn("z-[27] flex min-h-10 w-full items-center gap-1.5 bg-canvas px-2 transition-all duration-300 sm:gap-2 sm:px-3.5", {
          "px-2": !showLabel,
        })}
      >
        {/* Workspace Menu */}
        <div className="flex shrink-0 items-center gap-2 sm:gap-3">
          {/* Greenmen Consulting branding */}
          <Link
            href={`/${workspaceSlug?.toString()}/`}
            className="flex shrink-0 items-center"
            aria-label="Greenmen Consulting"
          >
            <img src="/gmc/gmc-icon.png" alt="Greenmen Consulting" className="h-6 w-auto md:hidden" />
            <img src="/gmc/gmc-logo.png" alt="Greenmen Consulting" className="hidden h-7 w-auto md:block" />
          </Link>
          <div className="hidden min-w-0 lg:block">
            <WorkspaceMenuRoot variant="top-navigation" />
          </div>
        </div>
        {canUseAI && (
          <Link
            href={`/${workspaceSlugValue}/ai/`}
            onClick={handleAIClick}
            aria-label="AI"
            title="AI"
            className={cn(
              "inline-flex h-7 flex-shrink-0 items-center gap-1.5 rounded-md border px-2 text-13 font-medium transition-colors sm:px-2.5",
              pathname?.includes("/ai/")
                ? "border-accent-primary bg-accent-subtle text-accent-primary"
                : "border-subtle bg-surface-1 text-secondary hover:bg-layer-1-hover hover:text-primary"
            )}
          >
            <Sparkles className="size-4 flex-shrink-0" />
            <span className="hidden md:inline">AI</span>
          </Link>
        )}
        {/* Wide Jira-style search that uses the free navbar space */}
        <TopNavPowerK />
        <Button
          variant="primary"
          size="lg"
          onClick={() => toggleCreateIssueModal(true)}
          disabled={!canCreateIssue}
          aria-label="Create work item"
          className="flex-shrink-0"
        >
          + {t("common.create")}
        </Button>
        {/* Additional Actions */}
        <div className="flex shrink-0 items-center justify-end gap-1">
          <div className="hidden sm:flex">
            <Tooltip tooltipContent="Inbox" position="bottom">
              <AppSidebarItem
                variant="link"
                item={{
                  href: `/${workspaceSlug?.toString()}/notifications/`,
                  icon: (
                    <div className="relative">
                      <InboxIcon className="size-5" />
                      {totalNotifications > 0 && (
                        <span className="absolute top-0 right-0 size-2 rounded-full bg-danger-primary" />
                      )}
                    </div>
                  ),
                  isActive: pathname?.includes("/notifications/"),
                }}
              />
            </Tooltip>
          </div>
          <div className="flex size-8 items-center justify-center rounded-md hover:bg-layer-1-hover">
            <UserMenuRoot />
          </div>
        </div>
      </div>
    </>
  );
});
