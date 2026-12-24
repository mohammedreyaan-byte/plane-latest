/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useCallback } from "react";
import type { TIssueGroupByOptions } from "@plane/types";

/**
 * Board and list drag and drop do not block state changes. Every column accepts a dragged
 * work item and every state column allows quick-add. The server accepts any state change.
 */
export const useWorkFlowFDragNDrop = (_groupBy?: TIssueGroupByOptions, _subGroupBy?: TIssueGroupByOptions) => {
  const handleWorkFlowState = useCallback(
    async (
      _sourceGroupId: string,
      _destinationGroupId: string,
      _sourceSubGroupId?: string,
      _destinationSubGroupId?: string,
      _issueId?: string
    ) => {},
    []
  );

  const getIsWorkflowWorkItemCreationDisabled = useCallback((_groupId: string, _subGroupId?: string) => false, []);

  return {
    workflowDisabledSource: undefined,
    isWorkflowDropDisabled: false,
    getIsWorkflowWorkItemCreationDisabled,
    handleWorkFlowState,
  };
};
