/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { CopyIcon, NewTabIcon, EditIcon, TrashIcon } from "@plane/propel/icons";
import { useTranslation } from "@plane/i18n";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import { Tooltip } from "@plane/propel/tooltip";
import { getIconForLink, copyTextToClipboard, calculateTimeAgo } from "@plane/utils";
// hooks
import { useIssueDetail } from "@/hooks/store/use-issue-detail";
import { useMember } from "@/hooks/store/use-member";
import { usePlatformOS } from "@/hooks/use-platform-os";
// types
import type { TLinkOperationsModal } from "./create-update-link-modal";

export type TIssueLinkDetail = {
  linkId: string;
  linkOperations: TLinkOperationsModal;
  isNotAllowed: boolean;
};

export function IssueLinkDetail(props: TIssueLinkDetail) {
  // props
  const { linkId, linkOperations, isNotAllowed } = props;
  const { t } = useTranslation();
  // hooks
  const {
    toggleIssueLinkModal: toggleIssueLinkModalStore,
    link: { getLinkById },
    setIssueLinkData,
  } = useIssueDetail();
  const { getUserDetails } = useMember();
  const { isMobile } = usePlatformOS();
  const linkDetail = getLinkById(linkId);
  if (!linkDetail) return <></>;

  const Icon = getIconForLink(linkDetail.url);

  const toggleIssueLinkModal = (modalToggle: boolean) => {
    toggleIssueLinkModalStore(modalToggle);
    setIssueLinkData(linkDetail);
  };

  const createdByDetails = getUserDetails(linkDetail.created_by_id);
  const handleCopyLink = () => {
    copyTextToClipboard(linkDetail.url);
    setToast({
      type: TOAST_TYPE.SUCCESS,
      title: t("common.link_copied"),
      message: t("common.link_copied_to_clipboard"),
    });
  };

  return (
    <div key={linkId}>
      <div className="relative flex flex-col rounded-md bg-surface-2 p-2.5">
        <div className="flex w-full items-start justify-between gap-2">
          <div className="flex items-start gap-2 truncate">
            <span className="py-1">
              <Icon className="size-3 flex-shrink-0 stroke-2 text-tertiary group-hover:text-primary" />
            </span>
            <Tooltip
              tooltipContent={linkDetail.title && linkDetail.title !== "" ? linkDetail.title : linkDetail.url}
              isMobile={isMobile}
            >
              <span className="truncate text-11">
                {linkDetail.title && linkDetail.title !== "" ? linkDetail.title : linkDetail.url}
              </span>
            </Tooltip>
          </div>

          <div className="z-[1] flex flex-shrink-0 items-center gap-2">
            <button
              type="button"
              aria-label={t("copy_link")}
              className="flex items-center justify-center p-1"
              onClick={handleCopyLink}
            >
              <CopyIcon className="h-3 w-3" aria-hidden="true" />
            </button>
            {!isNotAllowed && (
              <>
                <button
                  type="button"
                  aria-label={t("common.actions.edit")}
                  className="flex items-center justify-center p-1 hover:bg-layer-1"
                  onClick={(e) => {
                    e.preventDefault();
                    e.stopPropagation();
                    toggleIssueLinkModal(true);
                  }}
                >
                  <EditIcon className="h-3 w-3 stroke-[1.5] text-secondary" aria-hidden="true" />
                </button>
                <a
                  href={linkDetail.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  aria-label={t("common.actions.open_in_new_tab")}
                  className="flex items-center justify-center p-1 hover:bg-layer-1"
                >
                  <NewTabIcon className="h-3 w-3 stroke-[1.5] text-secondary" aria-hidden="true" />
                </a>
                <button
                  type="button"
                  aria-label={t("common.actions.delete")}
                  className="flex items-center justify-center p-1 hover:bg-layer-1"
                  onClick={(e) => {
                    e.preventDefault();
                    e.stopPropagation();
                    linkOperations.remove(linkDetail.id);
                  }}
                >
                  <TrashIcon className="h-3 w-3" aria-hidden="true" />
                </button>
              </>
            )}
          </div>
        </div>

        <div className="px-5">
          <p className="mt-0.5 stroke-[1.5] text-11 text-tertiary">
            Added {calculateTimeAgo(linkDetail.created_at)}
            <br />
            {createdByDetails && (
              <>
                by {createdByDetails?.is_bot ? createdByDetails?.first_name + " Bot" : createdByDetails?.display_name}
              </>
            )}
          </p>
        </div>
      </div>
    </div>
  );
}
