/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { EModalPosition, EModalWidth, ModalCore } from "@plane/ui";
// components
import { AskGmcJiraPanel } from "./ask-panel";

type Props = {
  isOpen: boolean;
  onClose: () => void;
  workspaceSlug: string;
};

export function AskGmcJiraModal(props: Props) {
  const { isOpen, onClose, workspaceSlug } = props;

  return (
    <ModalCore isOpen={isOpen} handleClose={onClose} position={EModalPosition.TOP} width={EModalWidth.XXXXL}>
      <div className="p-5">
        <AskGmcJiraPanel workspaceSlug={workspaceSlug} onClose={onClose} />
      </div>
    </ModalCore>
  );
}
