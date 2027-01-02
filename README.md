# Roamigo

Roamigo helps groups organize a shared plan at their own pace.

- [Shared itinerary specification](docs/releases/001-shared-itinerary/spec.md) covers user behavior and acceptance criteria.
- [Implementation plan](docs/releases/001-shared-itinerary/plan.md) maps those criteria to FastAPI delivery steps and tests.
- [Daybook design principles](docs/design/principles.md) define visual styles, interaction patterns and accessibility requirements.

## Local development

On Windows, install uv, Docker Desktop, and Git for Windows in its default location. From the repository root in PowerShell, run `.\scripts\start.cmd`.

The launcher starts Docker Desktop if needed, runs setup, then starts the app. Stop it with Ctrl+C. If prompted to terminate the batch job, enter Y.

For a POSIX shell:

Install [uv](https://docs.astral.sh/uv/), Docker with Compose 2.23.1 or later, and OpenSSL. From the repository root run the following in a POSIX shell.

```sh
scripts/setup
uv run uvicorn roamigo.main:create_app --factory --no-access-log --reload
```

Setup installs the locked Python environment, creates a private `.env` on first use, starts PostgreSQL, Supabase Auth and local mail, then applies Alembic migrations. Rerun it after pulling changes. The [readiness check](http://127.0.0.1:8000/ready) reports whether the database is on the current revision.

Open [Roamigo](http://127.0.0.1:8000), enter a disposable address such as `maya@example.com`, and get the one-time code from [Mailpit](http://127.0.0.1:8025). Mail stays local. Enter a full name and username, create a plan and open its invitation in a private browser window. Sign in with a second address and join to check the reader view.

Stop Uvicorn with Ctrl+C. Run `docker compose down` to stop the services and retain local data.

## Checks

Use the local setup above. Tests create an isolated PostgreSQL schema per run. Browser tests start their own server and use the local identity service for email recovery.

```sh
uv run ruff check .
uv run ruff format --check .
uv run mypy .
uv run alembic check
uv run playwright install chromium
uv run pytest -q
```

Set `CHROMIUM_PATH` to an installed Chromium executable to skip the browser download.

Run these checks before pushing. Verify both GitHub Actions runs and inspect CodeQL annotations on the latest PR commit before merging. A successful analysis can still report security findings.

The Compose stack is for local development. Outside loopback, use HTTPS and a dedicated database role. Configure `AUTH_URL` for GoTrue with email code templates and `AUTH_API_KEY` when required. Keep the signing key stable and redact share URLs and personal data from server, proxy and identity service logs.

## Engineering workflow

The `roamigo` Codex Cloud environment installs the personal engineering workflow from a pinned revision of [copilot-workflow](https://github.com/arojsubedi/copilot-workflow). The installer prepares project-local instructions and skills. To update the workflow, review the upstream changes, update the revision in the Cloud environment's Install script, rerun setup, and publish the environment.

Start a fresh Codex task in the published environment after setup. Use `$project-spec` to begin discovery and `$verify` when establishing checks or verifying behavior. Use `$socratic-tutor` by explicit request for tutoring.
