# Shared itinerary implementation plan

Use one FastAPI application with server-rendered Jinja2 pages, same-origin static assets and small browser enhancements. Use synchronous SQLAlchemy 2 sessions with psycopg and PostgreSQL.

## Delivery and acceptance

Each increment must run independently of later steps. The [specification](spec.md) defines the acceptance criteria. Recheck earlier cases as each increment lands.

| Increment | Deliver | Verify |
| --- | --- | --- |
| 1. Private plan | Account creation, sign-in, recovery, My plans with starters, profile completion, title-only creation and one unscheduled item | R1 and R13, cross-account denial, lost response on creation and restart with persisted data |
| 2. Itinerary | Notes, dates, time ranges, overlap checks, day navigation, item changes, deletion and edit conflicts | R2–R4, R14 and owner cases in R7–R8 and R12. Test failed range changes and consistent times across viewers. |
| 3. Shared reading | Invite by username or link and manage membership. Render the reader view and refresh it on return. | R5–R8 and R12 in separate owner and reader browsers. Check cache headers and redacted logs. |
| 4. Optional suggestions | Plan setting, private submission, owner review, adoption and dismissal | R9–R11. Race dismissal against adoption and removal against submission. Check reader privacy with suggestions on and off. |
| 5. Questions | Attributed participant questions and organizer answers attached to the plan | R15–R16. Check stale answers, withdrawal and link closure. |
| 6. Suggested changes | Let the owner apply a private idea to a scheduled or unscheduled item | R17–R18. Check retries, stale drafts, authorization and concurrent review. |
| 7. Recover corrected drafts | Preserve a correction when a retry conflicts with a committed submission | Extend R7, R9, R12, R15 and R17–R18 with lost responses before and after commit, changed retries, private corrections, revoked access and no-script submissions. |
| 8. Plan overview and editing | Personal archive, schedule previews, day-specific entry points and inline feedback | R21–R23. Check short and long schedules, keyboard and touch, no-script validation, time boundaries and loss of membership. |
| 9. Scheduling and appearance | Reuse the ordered agenda for timeline and repeat entry. Apply Daybook colors through the shared page template. | R24–R26. Verify retry, gaps, mobile layout, reader permissions, focus and contrast in both themes. |
| 10. Day editing | Keep date and view selection in itinerary, member and invitation links. Share saved gap calculations between the itinerary and editor. Reuse item writes, revision checks and day filters. | R27–R29. Test stale gaps, draft switching, removal, reader boundaries and long trips. |

## Code organization

Create modules as their first use lands. Keep each feature’s router, input schemas, models, templates and tests together.

| Path | Responsibility |
| --- | --- |
| `roamigo/main.py` | App factory, lifespan and router registration |
| `roamigo/settings.py`, `roamigo/db.py` | Validated environment settings, engine and request sessions |
| `roamigo/accounts/` | Owner identity, sessions and recovery |
| `roamigo/plans/` | Ownership, calendar rules, itinerary and shared notes |
| `roamigo/sharing/` | Link lifecycle and participant access to plans |
| `roamigo/questions/` | Participant questions, owner review and public answers |
| `roamigo/suggestions/` | Submission and review using sharing policy and ordinary plan operations |
| `roamigo/ui/` | Shared templates, static assets, [Daybook](../../design/principles.md) theme and accessible controls |
| `migrations/` | One Alembic revision history |
| `tests/browser/` | Cross-session journeys |

Compose pages in routes. Pass only authorized fields to templates. Keep simple reads local and extract functions for shared queries, policy checks and multi-record writes. Plans must work without sharing or suggestions. Use the same schedule validation for direct edits and adopted ideas.

## Request and data integrity

**Requests.** Use regular `def` routes and one session per request. Manage the engine through FastAPI lifespan. Validate editable form fields with Pydantic. On failure return field errors with safe input intact. On success commit before returning a 303 redirect. Roll back failures and close the session on completion.

**Identity.** Select a maintained identity integration supporting verified email and recovery before building accounts. Rotate sessions on sign-in and invalidate them on sign-out. Require a confirmed full name and a unique normalized username before accessing plans. Derive ownership from the account. Scope every child lookup to its plan.

**Sharing.** Follow the [account and invitation flow](../003-named-sharing/plan.md) for R19–R20. Validate invitation tokens and redirect to clean URLs. Check link versions only during invitation and join. Check account membership on every shared read and write. A new invitation or join invalidates earlier membership controls.

**Writes.** Start the transaction before authorization. For changes to an existing plan, lock the plan before its children. Recheck permissions under lock, including the active grant and applicable participation setting for participant submissions.

1. For creates and link management, uniquely scope a submission ID to actor or grant, operation and target. Store the outcome with the write. After authorization and before revision or generation comparison, replay a committed retry for identical input. Reject changed input under the same ID. Return a safe receipt or redirect to current state without reissuing credentials.
2. For new itinerary changes, compare the submitted revision with the locked plan. Return authorized comparison data on conflict. Advance the revision and edit timestamp only for plan or item changes.
3. Use foreign keys and database constraints. Delete dependent records with their plan. Verify concurrent operations using separate database connections.

**My plans.** Load bounded previews only for owned and joined plans. Store manual archive choices by account and plan. Derive past dates in the browser without changing stored dates. Keep every plan reachable without scripting.

**Item editor.** Reuse the plan’s ordering for a compact schedule. Filter the preview locally on date changes. Check time order in the browser and keep the locked server check authoritative for overlaps and concurrent changes.

**Calendar.** Store inclusive dates, local item dates, clock times and stable creation order. Require both times for dated writes while retaining older incomplete entries. Store day notes by plan and date. Read only in-range notes and warn before hiding any through a range change. Normalize one date to equal endpoints. Store system timestamps in UTC. Clear dates and both times on stranded items within the confirmed range change. Under the plan lock, check the day's other timed items for conflicts on create, edit and adoption. Exclude only the edited item.

**Questions.** Resolve names from account IDs and keep archived questions private. Limit shared threads to named questions and omit dismissed or withdrawn entries. Serialize publishing, dismissal and withdrawal under the same plan lock as link changes. Question activity never advances the itinerary revision. Check it before publishing so a stale answer can be reviewed.

**Ideas.** Store the original optional date, text, sender account and review state. Derive placement from the current range at read time. Revalidate the target day at submission. Lock the open idea before settling it. Bind retries to the selected item and reviewed fields. Commit adoption and item creation or update together. Dismissal changes only review state.

**Refresh.** Recheck access on load, browser reload, foreground and browser history restoration. Preserve active drafts on network errors or revision changes. Clear private views on confirmed access loss.

## Verification and operation

- Pin Python and dependencies with uv. Document tested setup, migration, Uvicorn startup and test commands alongside the first runnable increment. Keep secrets out of source control.
- Run Ruff, mypy and pytest in CI. Use FastAPI’s TestClient as a context manager. Use PostgreSQL to test failed commits, authorization, CSRF, input limits and redirects. Exercise migrations on empty and populated databases.
- Run Playwright journeys with independent sessions. Check Daybook accessibility and layout on mobile and desktop, including manual screen reader and mobile Safari checks.
- Enforce HTTPS, secure cookies, CSRF checks, escaped output, private no-store responses and a no-referrer policy. Exclude shared views from indexing. Rate-limit authentication, link access and participant submissions. Keep credentials, identity and plan content out of logs and error reports.
- Apply migrations once per deployment before serving requests. Check readiness against migrated storage. Before handling real plans, verify recovery email delivery and rehearse an isolated backup restore. Invalidate restored sessions and grants before reopening access.
