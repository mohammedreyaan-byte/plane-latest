/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { EModalPosition, EModalWidth, ModalCore } from "@plane/ui";
import { IssueDraftsPanel } from "./panel";

type Props = {
  isOpen: boolean;
  onClose: () => void;
  workspaceSlug: string;
  projectId: string;
  projectName: string;
};

export function CreateIssuesFromDocxModal(props: Props) {
  const { isOpen, onClose, workspaceSlug, projectId, projectName } = props;

  return (
    <ModalCore
      isOpen={isOpen}
      handleClose={onClose}
      position={EModalPosition.CENTER}
      width={EModalWidth.XXL}
      className="max-h-[90vh] overflow-hidden"
    >
      <IssueDraftsPanel
        mode="docx"
        workspaceSlug={workspaceSlug}
        projectId={projectId}
        projectName={projectName}
        onClose={onClose}
      />
    </ModalCore>
  );
}
