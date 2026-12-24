/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// GMC brand green, taken from the G logo mark
const GMC_GREEN = "#33CC33";

/**
 * Full-page loader: the GMC "G" mark pulsing inside a ring of GMC green that spins around it.
 * The logo image is served from the app's public folder (/gmc/gmc-icon.png) and respects the app base path.
 */
export function LogoSpinner() {
  return (
    <div role="status" className="flex items-center justify-center">
      <div className="relative flex size-14 items-center justify-center sm:size-20">
        <svg className="absolute inset-0 size-full animate-spin motion-reduce:animate-none" viewBox="0 0 100 100" fill="none" aria-hidden="true">
          {/* faint full ring */}
          <circle cx="50" cy="50" r="46" stroke={GMC_GREEN} strokeOpacity="0.18" strokeWidth="4" />
          {/* travelling arc */}
          <circle cx="50" cy="50" r="46" stroke={GMC_GREEN} strokeWidth="4" strokeLinecap="round" strokeDasharray="72 217" />
        </svg>
        <img
          src={`${import.meta.env.BASE_URL}gmc/gmc-icon.png`}
          alt=""
          className="h-1/2 w-auto animate-pulse object-contain motion-reduce:animate-none"
        />
      </div>
      <span className="sr-only">Loading...</span>
    </div>
  );
}
