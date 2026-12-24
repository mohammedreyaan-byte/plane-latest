# Agent Development Guide

## Commands

- `pnpm dev` - Build workspace packages, then start all dev servers (web:3000, admin:3001, space:3002, live)
- `pnpm dev:local` - Same as `pnpm dev` (explicit two-step form)
- `pnpm build` - Build all packages and apps
- `pnpm check` - Run all checks (format, lint, types)
- `pnpm check:lint` - OxLint across all packages
- `pnpm check:types` - TypeScript type checking
- `pnpm fix` - Auto-fix format and lint issues
- `pnpm turbo run <command> --filter=<package>` - Target specific package/app
- `pnpm --filter=@plane/ui storybook` - Start Storybook on port 6006

## pnpm Configuration

- pnpm 11 reads only auth and registry settings from `.npmrc`.
- Put every other pnpm setting in `pnpm-workspace.yaml`, in camelCase (for example `nodeLinker`, `verifyDepsBeforeRun`).
- `verifyDepsBeforeRun` is off. This stops parallel Turbo tasks from re-linking `node_modules` during `pnpm dev`.

## Code Style

- **Imports**: Use `workspace:*` for internal packages, `catalog:` for external deps
- **TypeScript**: Strict mode enabled, all files must be typed
- **Formatting**: oxfmt, run `pnpm fix:format`
- **Linting**: OxLint with shared `.oxlintrc.json` config
- **Naming**: camelCase for variables/functions, PascalCase for components/types
- **Error Handling**: Use try-catch with proper error types, log errors appropriately
- **State Management**: MobX stores in `packages/shared-state`, reactive patterns
- **Testing**: All features require unit tests, use existing test framework per package
- **Components**: Build in `@plane/ui` with Storybook for isolated development

## Backend tests (Docker)

The Django/pytest suite for `apps/api` runs in an isolated stack defined by `docker-compose-test.yml` at the repo root.

Prereq (once): `./setup.sh` — generates `apps/api/.env` from `.env.example`.

- Full suite: `docker compose -f docker-compose-test.yml up --build --abort-on-container-exit --exit-code-from api-tests`
- Subset: `docker compose -f docker-compose-test.yml run --rm api-tests pytest -m unit`
- Teardown: `docker compose -f docker-compose-test.yml down -v`

See `apps/api/tests/RUNNING_TESTS.md` for the full walkthrough and troubleshooting; see `apps/api/tests/TESTING_GUIDE.md` for test conventions and fixtures.

## GMC Jira project rules (this project only)

These two rules apply only in this GMC Jira project. Do not use them in other projects.

### Rule 1 - Patch and push

- When the user asks for a patch: write it only in the local `patches/` folder at the project root. Name it `gmc-jira-latest-patch-YYYY-MM-DD.patch` with today's date.
- The patch holds the full diff of the current delivery (`git diff HEAD` for unstaged work, or the staged diff). Never move a patch file to the repo root.
- Patch files must never be committed or pushed. The `patches/` folder is ignored in `.gitignore` (`/patches/`). Before every commit run `git status --short` and make sure no `.patch` file is staged. If one is staged, unstage it.
- Before commit and push: scan the staged diff for secrets (keys, tokens, passwords, private URLs). Remove temp files, logs, screenshots and QA scripts from the commit. Stage only the code and docs files of the delivery.
- Verify before push: run the smallest relevant check (web type check `pnpm --filter=web check:types`, package builds, `git diff --check`), rebuild affected Docker images, restart the containers, confirm HTTP 200, and click-test changed UI in the browser. Report only what you actually saw.
- Commit message: 1-2 sentences saying why. Push only when the user asks. Do not force-push.
- Waste check before push: run `git ls-files` and look for tracked junk (`.patch`, `.log`, `.tmp`, env secrets, QA/temp scripts). `.env.example` templates and `deployments/*/variables.env` with empty values are fine. Remove real junk with `git rm` in the same commit. Do not delete patch files that live only in the local `patches/` folder.

### Rule 2 - Update the log after every instruction

- After every user instruction in this project, append a short new section to `IMPLEMENTATION_LOG.md` at the project root: what changed, which files, and how you verified it.
- Keep sections numbered in order. Keep the log in `IMPLEMENTATION_LOG.md` only; do not create a second log file.
- The log is a normal project file. Include it in the commit when the user asks to commit.
