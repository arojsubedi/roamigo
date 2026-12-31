# Suggestions for a specific stop

Keep the existing [sharing and review rules](../001-shared-itinerary/spec.md#optional-suggestions).

## Outcome

Jin can ask to move Saturday’s breakfast to 09:15 without retyping which breakfast. Maya can open the right stop directly, check the request against the current schedule and decide whether to change it. Everyone else sees the published itinerary throughout.

## Interaction

- Keep the existing **Suggest** action. On its form, offer an optional **About** choice when there are relevant stops. Default to the whole day or, for an undated plan, the whole plan. List that day’s items in itinerary order, or unscheduled items on an undated plan. Include time and place when available and distinguish duplicates by their displayed order. Attribute the private message to the signed-in username.
- In the owner’s existing private review, identify the referenced stop and offer **Review change** to open its current saved fields. Keep the separate options to choose another item, add one or dismiss. Never copy the participant’s text into published fields. Only an explicit organizer save changes the schedule.
- A moved stop keeps its identity. Keep the idea under its original day using the existing fallback when dates change. Show the current date and time in review. If the stop has been removed, keep the message, explain that the stop is gone and offer ordinary review. Never match by title or automatically recreate a stop.
- Read-only and questions-only links stay unchanged. A teacher can continue to answer questions without accepting suggestions. No new controls appear on itinerary rows.

## Delivery and checks

1. Keep an optional item foreign key on each suggestion. Clear it when the item is deleted. Use the original submitted ID only to compare retries and distinguish removed stops from general suggestions. Retain no copy of deleted meeting details. Test migration against existing ideas and plan deletion.
2. Under the existing plan lock, check the active grant, generation and suggestions setting. For an identical committed retry, return the existing receipt even if the stop moved. Include the target in retry comparison. For a new submission, verify that the chosen stop still belongs to this plan and the selected day, including the undated case. If the selection became unavailable, preserve the draft and require explicit reselection or removal of the reference. Keep the existing whole-plan confirmation if the day vanished. Give no information about another plan.
3. Reuse the current review editor, revision comparison, overlap checks and atomic save. The reference is a hint for the organizer. It grants no editing authority. Keep the participant form usable without JavaScript and check [Daybook](../../design/principles.md) layout, labels and focus on mobile and desktop.

| Scenario | Observable result |
| --- | --- |
| Two breakfasts share a name. Jin selects the second. | Only Maya sees the message. Review opens the selected breakfast. Cancel leaves both intact. Saving 09:15 changes one item and closes one idea. |
| Another edit moves or removes the stop before submission or during review. | A new stale submission needs confirmation. A committed idea stays readable. A stale review cannot overwrite an edit or restore a deleted item. |
| A retry changes only the target, or a proposed time overlaps another stop. | Neither changes the schedule. The correction remains readable. An overlap leaves the idea open. |
| A forwarded school link allows questions only, or a link is replaced. | No stop suggestion is accepted through the UI or a direct request. Readers never receive private suggestions or sender details. |

Keep public Q&A plan-wide. This increment adds no public discussion, voting, automatic rescheduling or historical copies of the itinerary.
