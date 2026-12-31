# Named participation and itinerary dates

## Journey

1. After email verification choose one permanent, unique @username. Show it with a copy action in Profile. Keep email and optional display name private.
2. In Share, the organizer chooses whether participants can ask questions and send private suggestions. Both start off. Add someone by exact username without creating a link, or create a link that allows signed-in people to join. Show the plan title and organizer before joining. Only the owner edits the schedule.
3. List joined and directly shared plans under Shared with me across devices. Show the organizer who has access and how. Removing someone cannot prevent rejoining with an active link. Replacing or stopping the link removes link-based access and archives the previous discussion. Direct access and the plan’s participation settings persist.
4. Show questions immediately to everyone with access. Attribute the original question and organizer answer by username. The owner can dismiss or withdraw a thread. Only the organizer sees suggestions and their authors. Explain visibility before submission.
5. Adding from a day shows the weekday and date as fixed context. From All days or when moving or reviewing an item, offer only dates within the current inclusive range. Preserve unscheduled items. Show the weekday in the suggestion form even for empty days.

## Implementation and verification

- Enforce username uniqueness in PostgreSQL. Require a completed profile, rotate sessions and carry only validated invitation references through sign-in. Test duplicate names, anonymous denial, logout, forwarding and rotation during onboarding.
- Bind access to account and plan. A direct grant has no link generation. Recheck access on every read and write. Serialize permission changes and joins with the plan lock. Test all permission combinations, stale forms, retries, mixed access and a questions-only school plan.
- Bind contributions and retries to authenticated accounts. Never publish previously private questions. Verify with two readers and an owner, including forged names and unauthorized replies.
- Apply calendar constraints to direct and reviewed changes. Test boundaries, conflicting posted dates, range changes and no-script forms. Preserve corrected drafts, conflict checks and in-place day switching.
- Exercise migrations and the browser journey at phone and desktop widths. Review accessibility, CI and security annotations.
