/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import * as React from "react";

import type { ISvgIcons } from "../type";

/** GMC "G" mark used as the small app icon (replaces the upstream Plane icon; same export name). */
export function PlaneNewIcon({ className, width, height }: ISvgIcons) {
  return <img src="/gmc/gmc-icon.png" alt="GMC Jira" width={width} height={height} className={className ?? "size-4"} style={{ objectFit: "contain" }} />;
}
