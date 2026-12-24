# Instance Slack integration (God Mode → Authentication)

Plane God Mode exposes an **instance-level** Slack OAuth 2.0 integration on the
Authentication settings page:

`http://localhost:6789/god-mode/authentication/`

This is an integration connection for the instance, not a login provider. It
lets an instance admin connect one Slack workspace and later disconnect (revoke)
it. Tokens are exchanged and stored by the API and are never exposed to the
browser.

## How it works

| Layer           | Location                                                          |
| --------------- | ----------------------------------------------------------------- |
| UI card         | `apps/admin/components/authentication/slack-integration.tsx`      |
| Page mount      | `apps/admin/app/(all)/(dashboard)/authentication/page.tsx`        |
| Browser service | `packages/services/src/instance/instance.service.ts`              |
| Shared types    | `packages/types/src/instance/slack.ts`                            |
| API views       | `apps/api/plane/license/api/views/slack.py`                       |
| OAuth helpers   | `apps/api/plane/license/utils/slack.py`                           |
| Model           | `SlackIntegration` in `apps/api/plane/license/models/instance.py` |
| Migration       | `apps/api/plane/license/migrations/0007_slackintegration.py`      |
| Tests           | `apps/api/plane/tests/unit/license/test_slack_integration.py`     |

### Endpoints

All paths are under the API base (`/api` through the proxy).

| Method   | Path                                            | Auth                | Purpose                                               |
| -------- | ----------------------------------------------- | ------------------- | ----------------------------------------------------- |
| `GET`    | `/api/instances/integrations/slack/`            | instance admin      | Token-free connection status                          |
| `POST`   | `/api/instances/integrations/slack/authorize/`  | instance admin      | Create signed state + return Slack authorize URL      |
| `GET`    | `/api/instances/integrations/slack/callback/`   | public, state-bound | Slack redirect target; exchanges the code             |
| `DELETE` | `/api/instances/integrations/slack/disconnect/` | instance admin      | Revoke token (best effort) and clear local connection |

`InstanceAdminPermission` (`role >= 15`) protects every endpoint that is not the
callback. The callback is unauthenticated because Slack redirects the browser
there, but it only proceeds with a valid, unexpired, single-use state issued to
an instance admin.

### OAuth flow

1. Admin clicks **Connect Slack**. The browser calls `authorize`.
2. The API creates a signed state (`django.core.signing`, 10 minute TTL) and
   stores a nonce in Redis. It returns the real Slack authorize URL.
3. The browser opens that URL in a popup, so the God Mode page keeps its state.
4. Slack redirects to the callback with `code` and `state`.
5. The callback verifies and consumes the state (Redis delete; replaying fails),
   re-checks that the stored admin still has access, exchanges the code with
   `oauth.v2.access`, encrypts and stores the tokens, and returns a small HTML
   page that posts the result to the trusted admin origin (never `*`).
6. The UI also refreshes status on window focus and when the popup closes, so a
   blocked popup message, closed window, or canceled consent still reconciles.
7. Reconnecting updates the existing row (one connection per instance).
8. Disconnecting calls `auth.revoke` (best effort) and clears local tokens even
   if Slack is unreachable.

### Data and secrets

`SlackIntegration` is one-to-one with `Instance` (`instance_slack_integrations`).
It stores workspace/app/bot/user identifiers, scopes, expiry, connection audit
fields, and encrypted access/refresh tokens. Encryption uses the existing
`plane.license.utils.encryption.encrypt_data` / `decrypt_data` helpers, which
derive a Fernet key from Django's `SECRET_KEY`. Token values are excluded from
the status serializer.

## Create the Slack app

1. Open <https://api.slack.com/apps> → **Create New App** → **From scratch**.
2. Under **OAuth & Permissions**, add the redirect URL for this deployment:
   - Local Docker stack: `http://localhost:6789/api/instances/integrations/slack/callback/`
   - Production: `https://<your-plane-domain>/api/instances/integrations/slack/callback/`
   - Slack generally requires HTTPS outside localhost. If you use a tunnel or
     separate public host, set `SLACK_REDIRECT_URI` to that exact URL and add
     the same URL in the Slack app.
3. Add **Bot Token Scopes**: `channels:read`, `groups:read`, `chat:write`,
   `users:read`, `links:read` (override with `SLACK_OAUTH_SCOPES` if needed).
4. Optional: enable **Token Rotation** if you want refresh tokens. Without it
   Slack returns long-lived tokens and `refresh_token` is empty, which is
   supported.
5. Under **Basic Information**, copy the **Client ID** and **Client Secret**.

Do not commit real credentials. The checked-in files only contain placeholders.

## Configure environment variables

For the isolated `plane-6789` stack, edit `.env.6789`:

```dotenv
SLACK_CLIENT_ID=your-client-id
SLACK_CLIENT_SECRET=your-client-secret
# Optional overrides:
# SLACK_REDIRECT_URI=https://your-plane-domain/api/instances/integrations/slack/callback/
# SLACK_OAUTH_SCOPES=channels:read,groups:read,chat:write,users:read,links:read
```

For a normal deployment use the same variables in `apps/api/.env` (or your
secret manager). `.env.example` documents them as well.

Restart the API after changing credentials:

```bash
docker compose -f docker-compose.plane-6789.yml up -d api worker beat-worker
```

The status endpoint reports `configured: true` only when both the client ID and
secret are present.

## Verify

Automated tests:

```bash
docker compose -f docker-compose-test.yml run --rm --build api-tests \
  pytest plane/tests/unit/license -k slack
```

The suite covers authorization boundaries, missing configuration, real Slack
authorize URL shape, signed/single-use state, invalid and replayed state,
encrypted persistence, reconnect without duplicates, provider failure, token
non-exposure, revocation, and idempotent disconnect.

Manual checklist with real credentials:

1. Open God Mode → Authentication as an instance admin.
2. Confirm the Slack card shows **Not connected** and **Connect Slack** is enabled.
3. Connect, approve the workspace in Slack, and confirm the card shows the
   workspace name/ID, scopes, and connected-by user.
4. Refresh the page and confirm the connection persists.
5. Open the connection again, choose a different workspace, and confirm the
   card updates instead of creating a second connection.
6. Disconnect, confirm the card returns to **Not connected**, and confirm the
   token is gone from `instance_slack_integrations`.
7. Repeat with a non-admin account: the API must return `403` and the page must
   not render inside God Mode.

## Troubleshooting

| Symptom                               | Likely cause                                                                                |
| ------------------------------------- | ------------------------------------------------------------------------------------------- |
| `configured: false`, Connect disabled | `SLACK_CLIENT_ID` / `SLACK_CLIENT_SECRET` missing or the API was not restarted              |
| `redirect_uri_mismatch` from Slack    | The Slack app redirect URL does not exactly match `SLACK_REDIRECT_URI` / `WEB_URL`          |
| `invalid_code` / `code_already_used`  | Code reused, expired, or exchanged with a different redirect URL                            |
| State expired/already used            | Callback took longer than 10 minutes, was replayed, or Redis was cleared                    |
| Popup blocked                         | Allow popups for the God Mode origin, then retry                                            |
| Disconnect says `revoked: false`      | Slack was unreachable or the token was already revoked; local credentials are still cleared |
| Connection shows expired              | Token rotation is enabled but the refresh token is missing; reconnect Slack                 |

## Current verification status

The implementation and unit/contract tests are complete. A live Slack consent
and token exchange has **not** been verified in this environment because no real
Slack app credentials are available. Add real credentials, restart the API, and
run the manual checklist above to complete live verification.
