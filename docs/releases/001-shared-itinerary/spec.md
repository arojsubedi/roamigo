# Shared itinerary specification

An organizer can build an itinerary alone and share it with signed-in participants. Questions and private suggestions are optional. No vote or reply is required.

## Private plans

Verify an email address, then choose a permanent unique username of 3–30 letters (a–z), numbers or underscores. Ignore case and an optional leading @. Require a username before using plans. **Profile** lets people copy their @username, edit a private display name and see their verified email. Only the username is shared.

**My plans** lists owned plans and a separate **Shared with me** section, most recently edited first. Both follow the account across devices. On an empty list offer editable starter titles. Opening or canceling a starter creates no data.

A nonblank title creates a private plan. Offer **Add an item** immediately. A shared note and dates are optional. Allow editing these details later. Use plain text, support international names and preserve meaningful line breaks.

## Schedule

- **Dates.** Use an inclusive range. A start date alone means one day. Reject an end alone or before the start. Adding dates preserves existing items.
- **Items.** Require only a nonblank name. For a day-specific addition show the fixed weekday and date. From All days, when editing, or when reviewing an idea, bound the date picker to the inclusive plan dates. Enforce the same constraints on save. Keep optional place and details together behind a disclosure that opens for existing values or errors. Keep undated items under **Unscheduled**. Removing a date clears the time, with the consequence shown before saving.
- **Schedule time.** Save the date and clock time as entered. Every viewer sees the same values. A timed item needs a date. A place is optional. An optional end time must follow the start on the same day. Record system timestamps in UTC.
- **Conflicts.** A range includes its start and excludes its end. A start alone occupies that minute, with no assumed duration. Two entries cannot start together or intersect on the same day. Untimed items reserve no time. Name the conflicting stop and time beside the field and keep the draft.
- **Order.** In **All days**, show each day chronologically, then Unscheduled. Within a day sort timed entries by time, then show flexible entries under **Time open**. Keep untimed items in creation order. Allow duplicate names.
- **Navigation.** For multiple days offer All days and direct day selection. Change the visible schedule in place, keeping the URL in sync for direct links, reload and browser Back and Forward. Open on the overview by default. Keep Unscheduled reachable. Omit the selector for one day.
- **Changes.** The owner can edit, move and remove items. If a date change would strand items, list them and offer to move them to Unscheduled without times. Apply both changes together only on confirmation. Cancel or failure preserves the original schedule. This includes clearing all dates.
- **Deletion.** Name the item or plan in its confirmation. Explain that deleting a plan also removes shared access and all questions, answers and ideas. Cancel leaves everything intact.

## Sharing

Only the owner edits the schedule and manages access. Participation starts view-only. Set questions and private suggestions independently for everyone before sharing or later.

- Add a person directly by exact @username, without a link. Show the owner who has access and how. Removing someone ends their access. An active link allows them to join again.
- Create one invitation link. Support copying, manual selection and the device share sheet when available. Anyone with a forwarded link can sign in, see the title and organizer, then choose **Join plan**. Opening an invitation alone grants no itinerary access. Existing participants go straight to the plan.
- Replacing or stopping the link invalidates link-based access and archives previous questions and answers for the owner. Direct access, participation settings and open suggestions persist. Reject stale changes. Block subsequent requests and clear revoked views on their next check. Unknown, revoked and deleted links reveal no plan details.

## Questions and answers

Show the original question and @username to everyone on the plan immediately. Explain visibility before submission. Keep the schedule first with a shortcut to questions. Only the organizer can answer, dismiss a question or withdraw a thread. Attribute answers by username. Show timestamps in the viewer’s local time. An answer never edits the schedule. Preserve a stale draft and prompt the organizer to check the schedule. Closing questions stops new submissions and keeps existing threads visible.

## Optional suggestions

The owner can enable **Suggest** for participants. Show it beside the day or at plan level for an undated plan. Show the weekday and date for a day suggestion. Ask only for the idea and its subject. Explain that only the owner sees the message and sender’s username. Confirm receipt with “Sent to the organizer”.

Show open ideas to the owner after the relevant schedule. During review the owner can add an item or choose an existing one, with the suggested day first. Show the private message separately. Start a new item with a blank name. Start an update with the saved item’s fields. Only the owner’s completed form becomes visible to readers.

Opening, canceling or failing to save a draft leaves the suggestion open. An update must change the selected item. Saving closes the idea and publishes the change together. Dismissal closes it without changing the schedule.

Keep an idea under its original day whenever that date is in range. Otherwise show it at plan level with the original date. Undated ideas stay at plan level. If the target day disappears during submission, preserve the draft and offer explicit plan-level submission. If suggestions close, reject new submissions and explain why. Access loss takes precedence.

## Reading and editing states

Follow the [Daybook principles](../../design/principles.md). Keep time, place and meeting instructions visible on phones and desktops. An empty day shows one relevant owner action or “Nothing scheduled yet” for readers.

- Fetch current data on open and on return to a tab. Show a short stale-state message on a network failure. Use ordinary browser reload for manual refresh.
- Preserve unsaved input during refresh or failed saves. Distinguish an unknown outcome from a confirmed failure. Support retry without duplicating the operation. If a plan, item, reviewed suggestion, private idea or question was already submitted and a retry changes its contents, reject the second write. Show the correction only to the authorized submitter, with a way to copy it and open the current plan separately. Access loss takes precedence.
- If another edit won, show the saved version alongside the draft. Let the owner reapply or discard changes. Never silently overwrite newer edits or restore a deleted item.
- Clear private content on confirmed access loss. Offer sign-in for an expired owner session or the unavailable message for a revoked link.

## Acceptance criteria

Run cases independently through the UI and relevant server entry points. Use separate sessions for Maya (owner), Sam and Jin (participants), and an unrelated account. R1 starts before registration. For other cases seed only the starting data required, using the R2 weekend for dated plans. Start sharing cases with an active read-only link unless the case creates one. Enable suggestions for R10 and R11.

| ID | Starting state and action | Observable result |
| --- | --- | --- |
| R1 | Maya creates an account, signs in, submits whitespace as a title, then creates “Weekend by the lake” with no dates and adds “Picnic”. Sign out, restart the service, recover access and sign in on another device. | Invalid submission creates nothing. Exactly one private plan reopens with the unscheduled picnic. A different account cannot list or open it. |
| R2 | Give an undated picnic plan April 10–11, 2027. Schedule dinner at 18:00 and the existing picnic at 11:30 on Saturday, add an untimed Saturday walk and a Sunday train at 10:00. Add a meeting note. | All days shows picnic, dinner, walk, then train. The note survives reload. Viewers in different time zones see the same dates and clock times. No participation step appears. |
| R3 | Reject an end alone and a reversed range. Move the walk to Sunday. Shorten the weekend to Saturday. Cancel, simulate a failed save, then retry with explicit unscheduling. Reload. | Invalid, canceled and failed changes preserve both days and the move. The train and walk survive under Unscheduled without times. They retain creation order. |
| R4 | Enter only a start date for a cookout. Add a timed stop, edit the place, cancel removal, then remove it. | One day appears. The edit survives cancel. Confirmed removal survives reload. No map or travel-specific fields are required. |
| R5 | Share the private weekend with Sam on a phone. Copy twice, including with clipboard access blocked. Forward to a signed-in nonowner. Maya edits the meeting point while Sam’s tab is hidden. Reopen it. | Both copies lead to sign-in and a choice to join. Sam sees the update. The signed-in reader retains their own account. Reader responses contain no edit controls, owner account details, private ideas or other plans. |
| R6 | Try schedule edits as Sam and as an unrelated signed-in reader. Substitute an item from a different plan. Lose the response to Replace link and retry. Try to revoke from a stale owner tab. Restart, then revoke the current link with a participant tab open. | No unauthorized write occurs. The old link and its existing session fail even after restart. The retry and stale tab leave the first replacement intact. After revocation, refresh clears the reader view. Unknown and revoked links reveal equally little. Owner access continues. |
| R7 | Lose an item-create response after commit. Retry the same submission. Start two edits at one revision, save one, return to the other tab and submit the stale edit. Disconnect during refresh and reconnect. | One item exists and the retry reports success. Returning and submitting both preserve the draft and first commit. A network failure marks the page as potentially out of date. Recovery offers comparison before reapplying edits. |
| R8 | Delete a shared plan after canceling once. Restart the service and reopen the owner and reader URLs. | Cancel preserves the plan. Confirmed deletion removes the plan, dependent data and participant access. Other plans remain intact. |
| R9 | With suggestions off, attempt to submit directly. Enable them. Jin sends an idea, retries after a lost response, and Sam reloads the plan. | Disabled submission fails. Maya receives exactly one private idea. Sam sees the same schedule and cannot read Jin’s message. |
| R10 | Start with two open ideas. Maya dismisses one and opens the other as a draft. Cancel, then edit and try to adopt the same idea concurrently from two tabs. | Dismissal has no itinerary effect. Cancel keeps the idea. Exactly one reviewed item is published without sender metadata. |
| R11 | Clear all dates with a Sunday idea pending and a participant composing another Sunday idea. Submit the stale draft while the plan is undated, then choose plan-level submission. Restore the weekend. Disable suggestions during a new attempt. Re-enable them and replace the link. | The original idea moves to plan level and back. The draft retains its text and becomes a plan-level idea only after confirmation. It stays there. Disabled submissions create nothing. The new link retains the settings and the old grant cannot submit. |
| R12 | Complete the core journey at 320 CSS px, on a phone and desktop, with a long title, keyboard navigation, 200% text and a screen reader. | No clipped controls or page-wide horizontal scroll. Controls have names, focus returns on dismissal, errors and successful updates are announced, and the meeting details remain readable. |
| R13 | Open My plans with a new account. Open a starter, cancel it, then reopen and save it with a different title. Set a display name in Profile. | No plan exists after cancel. After saving, My plans shows the new title. The saved name is available in Profile alongside a read-only verified email. Other accounts and readers cannot see either field. |
| R14 | Create a 09:00–10:00 stop. Try a 09:30–10:00 stop, a point at 09:30, an end without a start and a reversed range. Start the next stop at 10:00. Edit the first stop and try an overlapping suggestion adoption. | Invalid writes preserve the draft and schedule. A collision names the other stop and time. Adjacent stops and edits that only overlap themselves succeed. Failed adoption leaves the idea open. Concurrent saves cannot publish a conflict. |
| R15 | Share a school trip. Try a direct question while read-only, then allow questions alone. A student asks twice with the same submission ID. Another reader opens the forwarded link. The teacher publishes a clarification, closes questions and withdraws the answer. | One question appears under the student’s username. Readers cannot answer, edit or suggest. Both the original question and teacher’s reply remain visible with usernames after closing questions, until withdrawal. |
| R16 | A friend asks to meet later. Change the time, publish an answer and reopen the link on a phone. Replace the link while another question is being composed. | The phone shows the revised time and place above the answer. The original question stays visible with the reply until rotation. The old submission fails. The replacement excludes earlier Q&A. |
| R17 | Suggest meeting later on Saturday. Review a scheduled breakfast, cancel, then reopen and move it from 09:00 to 09:15. Retry after losing the response. | The editor starts with the saved breakfast. One updated breakfast keeps its place, instructions and end time. The suggestion closes once. Readers see neither the message nor its author. |
| R18 | While reviewing a change, try an unchanged draft, an overlap, a competing edit, removal of the target and a concurrent dismissal. Try to update another plan’s item. | Invalid changes keep the suggestion open and the draft available. A stale edit shows the latest saved fields for comparison. A removed item stays removed. Only one review succeeds. Updates require ownership of the plan and an item in that plan. |
| R19 | Copy a username, try claiming a case variant, add the account directly, invite a second participant by link, stop the link and finally remove the direct participant. | Duplicate registration fails. The direct participant can read and contribute without a link. Only the direct participant retains access after stopping the link. Removal clears their listing and blocks pending writes. |
| R20 | Add from Saturday and submit a different date. Edit from All days, then review an idea after shortening the trip. | Saturday is fixed and includes the weekday. Editable pickers use current bounds. Out-of-range writes fail without losing the draft. |
