/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { Fragment, useCallback, useEffect, useRef, useState } from "react";
import { Dialog, Transition } from "@headlessui/react";
// icons
import { AlertCircle, CheckCircle2, ExternalLink, RefreshCw, Unplug } from "lucide-react";
// plane imports
import { Button } from "@plane/propel/button";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import { InstanceService } from "@plane/services";
import type { ISlackIntegrationStatus } from "@plane/types";
import { cn } from "@plane/utils";
// assets
import slackLogo from "@/app/assets/logos/slack-logo.svg?url";

const instanceService = new InstanceService();

const CONNECT_POPUP_NAME = "plane-slack-oauth";
const CONNECT_POPUP_FEATURES = "popup=yes,width=620,height=760,menubar=no,toolbar=no,status=no";

type TSlackOAuthMessage = {
  source?: string;
  success?: boolean;
  message?: string;
};

const getErrorMessage = (error: unknown) =>
  (error as { error?: string; message?: string } | undefined)?.error ??
  (error as { message?: string } | undefined)?.message ??
  "The request could not be completed.";

const formatDate = (value: string | null | undefined) => {
  if (!value) return "";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "" : date.toLocaleString();
};

type DisconnectModalProps = {
  isOpen: boolean;
  isSubmitting: boolean;
  handleClose: () => void;
  handleSubmit: () => void;
};

function DisconnectSlackModal(props: DisconnectModalProps) {
  const { isOpen, isSubmitting, handleClose, handleSubmit } = props;

  return (
    <Transition.Root show={isOpen} as={Fragment}>
      <Dialog as="div" className="relative z-50" onClose={isSubmitting ? () => undefined : handleClose}>
        <Transition.Child
          as={Fragment}
          enter="ease-out duration-300"
          enterFrom="opacity-0"
          enterTo="opacity-100"
          leave="ease-in duration-200"
          leaveFrom="opacity-100"
          leaveTo="opacity-0"
        >
          <div className="fixed inset-0 bg-backdrop transition-opacity" />
        </Transition.Child>
        <div className="fixed inset-0 z-10 overflow-y-auto">
          <div className="my-10 flex items-center justify-center p-4 text-center sm:p-0 md:my-32">
            <Transition.Child
              as={Fragment}
              enter="ease-out duration-300"
              enterFrom="opacity-0 translate-y-4 sm:translate-y-0 sm:scale-95"
              enterTo="opacity-100 translate-y-0 sm:scale-100"
              leave="ease-in duration-200"
              leaveFrom="opacity-100 translate-y-0 sm:scale-100"
              leaveTo="opacity-0 translate-y-4 sm:translate-y-0 sm:scale-95"
            >
              <Dialog.Panel className="relative transform overflow-hidden rounded-lg bg-surface-1 text-left shadow-raised-200 transition-all sm:my-8 sm:w-[30rem]">
                <div className="px-4 pt-5 pb-4 sm:p-6 sm:pb-4">
                  <Dialog.Title as="h3" className="text-16 leading-6 font-medium text-primary">
                    Disconnect Slack?
                  </Dialog.Title>
                  <div className="mt-2">
                    <p className="text-13 text-tertiary">
                      GMC Jira will revoke the Slack authorization and remove the stored tokens from this instance. You can
                      reconnect at any time.
                    </p>
                  </div>
                </div>
                <div className="flex items-center justify-end gap-2 p-4 sm:px-6">
                  <Button variant="secondary" size="lg" onClick={handleClose} disabled={isSubmitting}>
                    Cancel
                  </Button>
                  <Button variant="error-fill" size="lg" onClick={handleSubmit} loading={isSubmitting}>
                    Disconnect
                  </Button>
                </div>
              </Dialog.Panel>
            </Transition.Child>
          </div>
        </div>
      </Dialog>
    </Transition.Root>
  );
}

export function SlackIntegration() {
  const [status, setStatus] = useState<ISlackIntegrationStatus | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isConnecting, setIsConnecting] = useState(false);
  const [isDisconnecting, setIsDisconnecting] = useState(false);
  const [isDisconnectOpen, setIsDisconnectOpen] = useState(false);
  const [loadError, setLoadError] = useState("");

  const popupRef = useRef<Window | null>(null);
  const popupTimerRef = useRef<number | null>(null);
  const allowedOriginRef = useRef("");

  const clearPopupTimer = useCallback(() => {
    if (popupTimerRef.current !== null) {
      window.clearInterval(popupTimerRef.current);
      popupTimerRef.current = null;
    }
  }, []);

  const loadStatus = useCallback(async () => {
    try {
      const response = await instanceService.slackIntegrationStatus();
      setStatus(response);
      setLoadError("");
    } catch (error) {
      setLoadError(getErrorMessage(error));
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadStatus();
  }, [loadStatus]);

  useEffect(() => {
    if (status?.redirect_uri) {
      try {
        allowedOriginRef.current = new URL(status.redirect_uri).origin;
      } catch {
        allowedOriginRef.current = "";
      }
    }
  }, [status?.redirect_uri]);

  // The OAuth callback page posts back to the trusted admin origin. Also refresh
  // when the window regains focus so closing the popup always reconciles state.
  useEffect(() => {
    const handleMessage = (event: MessageEvent<TSlackOAuthMessage>) => {
      const data = event.data;
      if (!data || typeof data !== "object" || data.source !== "plane-slack-oauth") return;
      // The callback page posts to the configured admin/web origin. Accept the
      // page's own origin as well so a separate redirect host still reconciles.
      const trustedOrigins = new Set([window.location.origin, allowedOriginRef.current].filter(Boolean));
      if (!trustedOrigins.has(event.origin)) return;

      setIsConnecting(false);
      clearPopupTimer();
      if (popupRef.current && !popupRef.current.closed) popupRef.current.close();
      popupRef.current = null;

      if (data.success) {
        setToast({
          type: TOAST_TYPE.SUCCESS,
          title: "Slack connected",
          message: data.message || "The Slack workspace is now connected.",
        });
      } else {
        setToast({
          type: TOAST_TYPE.ERROR,
          title: "Slack connection failed",
          message: data.message || "Slack authorization was not completed.",
        });
      }
      void loadStatus();
    };

    const handleFocus = () => {
      void loadStatus();
    };

    window.addEventListener("message", handleMessage);
    window.addEventListener("focus", handleFocus);
    return () => {
      window.removeEventListener("message", handleMessage);
      window.removeEventListener("focus", handleFocus);
      clearPopupTimer();
    };
  }, [clearPopupTimer, loadStatus]);

  const connect = async () => {
    setIsConnecting(true);
    // Open the popup synchronously so the click gesture is preserved; some
    // browsers block window.open that happens after an awaited request.
    const popup = window.open("", CONNECT_POPUP_NAME, CONNECT_POPUP_FEATURES);
    if (!popup) {
      setIsConnecting(false);
      setToast({
        type: TOAST_TYPE.ERROR,
        title: "Popup blocked",
        message: "Allow popups for this site, then try connecting Slack again.",
      });
      return;
    }
    popupRef.current = popup;

    try {
      const { authorize_url } = await instanceService.authorizeSlackIntegration();
      if (popup.closed) {
        popupRef.current = null;
        setIsConnecting(false);
        void loadStatus();
        return;
      }
      popup.location.href = authorize_url;
      popup.focus();

      clearPopupTimer();
      popupTimerRef.current = window.setInterval(() => {
        if (popupRef.current?.closed) {
          clearPopupTimer();
          popupRef.current = null;
          setIsConnecting(false);
          void loadStatus();
        }
      }, 1000);
    } catch (error) {
      popup.close();
      popupRef.current = null;
      setIsConnecting(false);
      setToast({
        type: TOAST_TYPE.ERROR,
        title: "Unable to connect Slack",
        message: getErrorMessage(error),
      });
    }
  };

  const disconnect = async () => {
    setIsDisconnecting(true);
    try {
      const response = await instanceService.disconnectSlackIntegration();
      setIsDisconnectOpen(false);
      await loadStatus();
      setToast({
        type: TOAST_TYPE.SUCCESS,
        title: "Slack disconnected",
        message: response.revoked
          ? "The Slack authorization was revoked and local tokens were removed."
          : "The local connection was removed. Slack may still list the app until it is removed there.",
      });
    } catch (error) {
      setToast({
        type: TOAST_TYPE.ERROR,
        title: "Unable to disconnect Slack",
        message: getErrorMessage(error),
      });
    } finally {
      setIsDisconnecting(false);
    }
  };

  const connected = Boolean(status?.connected);
  const configured = Boolean(status?.configured);
  const isBusy = isConnecting || isDisconnecting;
  const connectedBy = status?.connected_by;
  const scopes = status?.scopes ?? [];

  return (
    <section aria-label="Slack integration" className="space-y-3 pt-6">
      <div className="space-y-1">
        <div className="text-lg font-medium">Integrations</div>
        <p className="text-11 leading-5 text-tertiary">
          Connect GMC Jira to the tools your team already uses. Credentials are stored securely on the server.
        </p>
      </div>

      <div className="flex w-full flex-col gap-4 rounded-lg border border-subtle bg-layer-2 px-4 py-4 md:flex-row md:items-start">
        <div className="flex grow items-start gap-4">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-layer-1">
            <img src={slackLogo} height={20} width={20} alt="Slack logo" />
          </div>
          <div className="grow space-y-2">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-13 leading-5 font-medium text-primary">Slack</span>
              <span
                className={cn("rounded-sm px-2 py-0.5 text-10 font-medium", {
                  "bg-success-subtle text-success-primary": connected,
                  "bg-layer-1 text-tertiary": !connected,
                })}
              >
                {connected ? "Connected" : "Not connected"}
              </span>
              {connected && status?.workspace_name && (
                <span className="text-11 text-secondary">
                  {status.workspace_name}
                  {status.workspace_id ? ` · ${status.workspace_id}` : ""}
                </span>
              )}
            </div>

            <p className="max-w-2xl text-11 leading-5 text-tertiary">
              Authorize a Slack workspace to send GMC Jira notifications into Slack. Tokens are exchanged by the backend
              and never exposed to the browser.
            </p>

            {isLoading ? (
              <p className="text-11 text-tertiary">Loading Slack connection status…</p>
            ) : loadError ? (
              <div className="flex items-start gap-1.5 text-11 text-danger-primary">
                <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                <span>{loadError}</span>
              </div>
            ) : connected ? (
              <div className="grid gap-x-6 gap-y-1.5 text-11 sm:grid-cols-2">
                <div>
                  <span className="text-tertiary">Workspace</span>
                  <div className="font-medium text-primary">
                    {status?.workspace_name || status?.workspace_id || "—"}
                  </div>
                </div>
                <div>
                  <span className="text-tertiary">Connected by</span>
                  <div className="font-medium text-primary">
                    {connectedBy?.display_name || connectedBy?.email || "—"}
                    {status?.connected_at ? ` · ${formatDate(status.connected_at)}` : ""}
                  </div>
                </div>
                <div>
                  <span className="text-tertiary">Access token</span>
                  <div className="flex items-center gap-1 font-medium text-success-primary">
                    <CheckCircle2 className="h-3 w-3" aria-hidden="true" /> Stored securely
                    {status?.token_expires_at ? ` · expires ${formatDate(status.token_expires_at)}` : " · no expiry"}
                  </div>
                </div>
                <div>
                  <span className="text-tertiary">Scopes</span>
                  <div className="font-medium break-words text-primary">
                    {scopes.length ? scopes.join(", ") : status?.scope || "—"}
                  </div>
                </div>
                {status?.error && <div className="text-danger-primary sm:col-span-2">{status.error}</div>}
              </div>
            ) : !configured ? (
              <div className="flex items-start gap-1.5 text-11 text-tertiary">
                <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                <span>
                  Slack credentials are not configured on this server. Set <code>SLACK_CLIENT_ID</code> and{" "}
                  <code>SLACK_CLIENT_SECRET</code> to enable connecting.
                </span>
              </div>
            ) : (
              <p className="text-11 text-tertiary">
                No Slack workspace is connected. Click Connect Slack to authorize one.
              </p>
            )}

            {!connected && configured && status?.redirect_uri && (
              <p className="text-10 break-all text-tertiary">
                Redirect URL: <span className="font-mono">{status.redirect_uri}</span>
              </p>
            )}
          </div>
        </div>

        <div className="flex shrink-0 items-center gap-2">
          {connected ? (
            <>
              <Button
                variant="secondary"
                size="lg"
                onClick={() => void loadStatus()}
                disabled={isBusy || isLoading}
                aria-label="Refresh Slack connection status"
              >
                <RefreshCw className="h-4 w-4" aria-hidden="true" /> Refresh
              </Button>
              <Button
                variant="secondary"
                size="lg"
                onClick={() => setIsDisconnectOpen(true)}
                disabled={isBusy}
                aria-label="Disconnect Slack"
              >
                <Unplug className="h-4 w-4" aria-hidden="true" /> Disconnect
              </Button>
            </>
          ) : (
            <Button
              variant="primary"
              size="lg"
              onClick={() => void connect()}
              loading={isConnecting}
              disabled={!configured || isLoading || isBusy}
              aria-label="Connect Slack"
            >
              <ExternalLink className="h-4 w-4" aria-hidden="true" /> Connect Slack
            </Button>
          )}
        </div>
      </div>

      <DisconnectSlackModal
        isOpen={isDisconnectOpen}
        isSubmitting={isDisconnecting}
        handleClose={() => setIsDisconnectOpen(false)}
        handleSubmit={() => void disconnect()}
      />
    </section>
  );
}
