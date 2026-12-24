/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import Link from "next/link";
// plane imports
import { getButtonStyling } from "@plane/propel/button";
import { cn } from "@plane/utils";
// assets
import emptyInvitation from "@/app/assets/empty-state/invitation.svg?url";
// components
import { EmptyState } from "@/components/common/empty-state";
import { LogoSpinner } from "@/components/common/logo-spinner";
import { WorkspaceLogo } from "@/components/workspace/logo";
// hooks
import { useWorkspace } from "@/hooks/store/use-workspace";
import { useUser } from "@/hooks/store/user";
import { useAppRouter } from "@/hooks/use-app-router";
// wrappers
import { AuthenticationWrapper } from "@/lib/wrappers/authentication-wrapper";

function WorkspacesPage() {
  // router
  const router = useAppRouter();
  // store hooks
  const { data: currentUser } = useUser();
  const { workspaces, loader } = useWorkspace();

  const workspaceList = workspaces ? Object.values(workspaces) : undefined;

  return (
    <AuthenticationWrapper>
      <div className="flex h-full flex-col items-center overflow-y-auto px-5 py-14">
        <div className="mb-6 flex w-full max-w-xl items-center justify-between gap-4">
          <div className="text-13 font-medium">{currentUser?.email}</div>
          <Link href="/create-workspace/" className={cn(getButtonStyling("secondary", "base"))}>
            Create new workspace
          </Link>
        </div>
        {!workspaceList || loader ? (
          <div className="grid place-items-center py-20">
            <LogoSpinner />
          </div>
        ) : workspaceList.length > 0 ? (
          <div className="w-full max-w-xl space-y-4">
            <h4 className="text-20 font-semibold">Your workspaces</h4>
            <div className="space-y-2">
              {workspaceList.map((workspace) => (
                <Link
                  key={workspace.id}
                  href={`/${workspace.slug}/`}
                  className="flex items-center gap-3 rounded-sm border border-subtle px-3.5 py-5 transition-colors hover:bg-layer-1"
                >
                  <WorkspaceLogo logo={workspace.logo_url} name={workspace.name} classNames="size-9 flex-shrink-0" />
                  <div className="min-w-0 flex-1">
                    <div className="truncate text-13 font-medium">{workspace.name}</div>
                    <p className="truncate text-11 text-secondary">{workspace.slug}</p>
                  </div>
                </Link>
              ))}
            </div>
          </div>
        ) : (
          <div className="grid w-full flex-1 place-items-center">
            <EmptyState
              title="No workspaces yet"
              description="You are not a member of any workspace. Create one to get started."
              image={emptyInvitation}
              primaryButton={{
                text: "Create new workspace",
                onClick: () => router.push("/create-workspace/"),
              }}
            />
          </div>
        )}
      </div>
    </AuthenticationWrapper>
  );
}

export default observer(WorkspacesPage);
