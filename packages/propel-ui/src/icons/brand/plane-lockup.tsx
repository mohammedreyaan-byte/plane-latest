/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import * as React from "react";

import type { ISvgIcons } from "../type";

/** GMC wordmark lockup (replaces the upstream Plane lockup; kept under the same export name for compatibility). */
export function PlaneLockup({ height = "32", width, className }: ISvgIcons) {
  return <img src="/gmc/gmc-logo.png" alt="GMC Jira" height={height} width={width} style={width ? undefined : { height: Number(height), width: "auto" }} className={className} />;
}
