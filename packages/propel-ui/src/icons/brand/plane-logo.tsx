/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import * as React from "react";

import type { ISvgIcons } from "../type";

/** GMC "G" mark (replaces the upstream Plane logo; kept under the same export name for compatibility). */
export function PlaneLogo({ height, width, className }: ISvgIcons) {
  return <img src="/gmc/gmc-icon.png" alt="GMC Jira" height={height} width={width} className={className} />;
}
