/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { API_BASE_URL } from "@plane/constants";
import type {
  IFormattedInstanceConfiguration,
  IInstance,
  IInstanceAdmin,
  IInstanceConfiguration,
  IInstanceInfo,
  ISlackAuthorizationResponse,
  ISlackDisconnectResponse,
  ISlackIntegrationStatus,
  IInstanceSmtpConfiguration,
  IInstanceSmtpTestStatus,
  IEmailDeliveryLog,
  TInstanceSmtpConfigurationUpdate,
  TPage,
} from "@plane/types";
// api service
import { APIService } from "../api.service";

/**
 * Service class for managing instance-related operations
 * Handles retrieval of instance information and changelog
 * @extends {APIService}
 */
export class InstanceService extends APIService {
  /**
   * Creates an instance of InstanceService
   * Initializes the service with the base API URL
   */
  constructor() {
    super(API_BASE_URL);
  }

  /**
   * Retrieves information about the current instance
   * @returns {Promise<IInstanceInfo>} Promise resolving to instance information
   * @throws {Error} If the API request fails
   * @remarks This method uses the validateStatus: null option to bypass interceptors for unauthorized errors.
   */
  async info(): Promise<IInstanceInfo> {
    return this.get("/api/instances/", { validateStatus: null })
      .then((response) => response.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  /**
   * Fetches the changelog for the current instance
   * @returns {Promise<TPage>} Promise resolving to the changelog page data
   * @throws {Error} If the API request fails
   */
  async changelog(): Promise<TPage> {
    return this.get("/api/instances/changelog/")
      .then((response) => response.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  /**
   * Fetches the list of instance admins
   * @returns {Promise<IInstanceAdmin[]>} Promise resolving to an array of instance admins
   * @throws {Error} If the API request fails
   * @remarks This method uses the validateStatus: null option to bypass interceptors for unauthorized errors.
   */
  async admins(): Promise<IInstanceAdmin[]> {
    return this.get("/api/instances/admins/", { validateStatus: null })
      .then((response) => response.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  /**
   * Updates the instance information
   * @param {Partial<IInstance>} data Data to update the instance with
   * @returns {Promise<IInstance>} Promise resolving to the updated instance information
   * @throws {Error} If the API request fails
   */
  async update(data: Partial<IInstance>): Promise<IInstance> {
    return this.patch("/api/instances/", data)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  /**
   * Fetches the list of instance configurations
   * @returns {Promise<IInstanceConfiguration[]>} Promise resolving to an array of instance configurations
   * @throws {Error} If the API request fails
   */
  async configurations(): Promise<IInstanceConfiguration[]> {
    return this.get("/api/instances/configurations/")
      .then((response) => response.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  /**
   * Updates the instance configurations
   * @param {Partial<IFormattedInstanceConfiguration>} data Data to update the instance configurations with
   * @returns {Promise<IInstanceConfiguration[]>} The updated instance configurations
   * @throws {Error} If the API request fails
   */
  async updateConfigurations(data: Partial<IFormattedInstanceConfiguration>): Promise<IInstanceConfiguration[]> {
    return this.patch("/api/instances/configurations/", data)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  /**
   * Fetches the dedicated SMTP configuration for the instance.
   * The password is never returned; `EMAIL_HOST_PASSWORD_SET` indicates storage.
   */
  async smtpConfiguration(): Promise<IInstanceSmtpConfiguration> {
    return this.get("/api/instances/smtp/")
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  /**
   * Creates or updates the dedicated SMTP configuration for the instance.
   * Connection validation happens on the server when SMTP is enabled.
   */
  async updateSmtpConfiguration(data: TInstanceSmtpConfigurationUpdate): Promise<IInstanceSmtpConfiguration> {
    return this.patch("/api/instances/smtp/", data)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  /**
   * Queues a test email on the worker. The result is read from smtpTestStatus().
   * @param {string} receiverEmail Email address to send the test email to
   */
  async sendTestEmail(receiverEmail: string): Promise<IInstanceSmtpTestStatus> {
    return this.post("/api/instances/smtp/test-email/", {
      receiver_email: receiverEmail,
    })
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  /** Pollable outcome of the most recent queued test email. */
  async smtpTestStatus(): Promise<IInstanceSmtpTestStatus> {
    return this.get("/api/instances/smtp/test-email/")
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  /** Recent delivery attempts for the admin delivery panel. */
  async emailDeliveryLog(): Promise<IEmailDeliveryLog[]> {
    return this.get("/api/instances/email-delivery-log/")
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async emailDeliveryLogDetail(id: string): Promise<IEmailDeliveryLog> {
    return this.get(`/api/instances/email-delivery-log/${id}/`)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  /**
   * Disables the email configuration
   * @returns {Promise<void>} Promise resolving to void
   * @throws {Error} If the API request fails
   */
  async disableEmail(): Promise<void> {
    return this.delete("/api/instances/configurations/disable-email-feature/")
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  /**
   * Fetches the instance-level Slack integration status
   * @returns {Promise<ISlackIntegrationStatus>} Public Slack connection status
   * @throws {Error} If the API request fails
   */
  async slackIntegrationStatus(): Promise<ISlackIntegrationStatus> {
    return this.get("/api/instances/integrations/slack/")
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  /**
   * Starts a Slack OAuth authorization for the current instance admin
   * @returns {Promise<ISlackAuthorizationResponse>} Slack authorize URL
   * @throws {Error} If Slack is not configured or the request fails
   */
  async authorizeSlackIntegration(): Promise<ISlackAuthorizationResponse> {
    return this.post("/api/instances/integrations/slack/authorize/")
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  /**
   * Revokes and clears the instance-level Slack connection
   * @returns {Promise<ISlackDisconnectResponse>} Disconnect result
   * @throws {Error} If the API request fails
   */
  async disconnectSlackIntegration(): Promise<ISlackDisconnectResponse> {
    return this.delete("/api/instances/integrations/slack/disconnect/")
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }
}
