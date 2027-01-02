# Daybook design principles

Roamigo presents a shared plan like a journal. Use warm paper, dark text, expressive headings and a restrained rust accent. A plan should work equally well for one afternoon and a week of travel.

## Reading and participation

- Lead with the occasion and dates. Group entries by day. Align times and keep each place, meeting instruction and important change beside the activity it affects. The schedule must make sense without imagery or a map.
- Let one person plan and others simply read. Keep suggestions secondary, near the relevant day and visibly separate from scheduled items. Silence never implies agreement. No vote or reply is required to continue.
- Give each task one primary action. Use sentence case and specific verbs such as “Add activity” and “Save changes”. Reveal secondary tools in context. Keep consequences and errors visible.

## Type

Use these sizes and line heights in CSS pixels at a 16 px base. Implement with relative units. Start compact and use the wide scale when space allows, around 48 rem. Let long titles wrap.

| Role | Family and weight | Compact | Wide | Tracking |
| --- | --- | --- | --- | --- |
| Plan title | Fraunces 520 | 30/34 | 64/72 | −0.045em |
| Day or page heading | Fraunces 520 | 26/32 | 36/42 | −0.03em |
| Section | Fraunces 520 | 22/28 | 24/30 | −0.02em |
| Item name | DM Sans 700 | 16/24 | 18/26 | −0.015em |
| Body, input, instructions | DM Sans 400 | 16/24 | 16/24 | 0 |
| Action | DM Sans 700 | 15/20 | 15/20 | 0 |
| Supporting fact | DM Sans 450 | 14/20 | 14/20 | 0 |
| Caption | DM Sans 600 | 13/18 | 13/18 | 0 |
| Short date label | DM Sans 750 | 12/18 | 13/18 | 0.10em |

Self-host variable WOFF2 fonts with their license notices. Use `font-display: swap`, Georgia and system-ui fallbacks, and tabular figures for times. Preserve semantic heading order and natural spacing for scripts that need it.

## Color

Define these roles once in the application theme. Components consume semantic tokens. Underline text links and pair status colors with text.

| Use | Foreground | Background |
| --- | --- | --- |
| Body, secondary text | `#30241F`, `#6C5950` | Paper `#FCFAF4` |
| Link, focus ring | `#A2371A` | Paper |
| Primary action, hover, pressed | `#FFFFFF` | `#A2371A`, `#80280E`, `#612011` |
| Date label on a cover | `#A2371A` | `#F8E7CC` |
| Information | `#244A71` | `#EDF5FC` |
| Success | `#245A3E` | `#EAF5EC` |
| Warning | `#6B4417` | `#FBF1DE` |
| Error | `#8D3038` | `#FCEEF0` |

Use white for fields and overlays, `#897B6A` for control boundaries and `#DCD2C4` for decorative dividers. Pair selected fill `#F9F0E3` with a checked state. Use a 3 px focus ring with a 3 px light gap.

In dark mode use charcoal paper, warm ivory text and a lighter terracotta accent. Use dark text on the accent and raised surfaces for fields. Keep the same hierarchy and focus indicators in both modes. Use the semantic colors in `daybook.css` for all components.

## Layout and controls

- Use a 4 px grid. Allow 4–8 px within a label group, 12–16 px within a row, 24 px between groups and 32–40 px between sections. Use 16, 24 and 32 px page gutters on phones, tablets and desktops.
- Keep a single reading order. Limit prose to 60–68 characters per line and the page to 1136 px. Keep the trip overview available on demand. Place day notes to the right of a wide schedule or near the date on phones. Pair weekday labels with calendar dates. Use simple rows with a shared leading edge. Avoid nested cards.
- Use 8–10 px corners on controls and 16 px on overlays. Reserve shadows for floating surfaces. Use consistent 20 px outline icons with accessible names. Aim for 44–48 px touch targets. Put frequent actions within thumb reach and separate destructive actions.
- Keep the brand and account menu in the same positions across pages. Place a labeled parent link above the relevant content when needed. It must work on a direct visit. Use familiar icons for repeated tools. Name each icon by its action and target. Keep primary and destructive actions visibly labeled.
- Use links for navigation and native buttons for actions. Label fields visibly, associate errors with inputs and make the full choice label tappable. Show unambiguous dates and the scheduled clock time.
- Keep short choices near their trigger. On phones, use a sheet for short tasks and a full screen for long edits. Name dialogs, contain focus, support Escape and a visible close button, and restore focus on dismissal. Provide alternatives to gestures.
- Keep control transitions to 120–160 ms and sheets to 180–240 ms. Respect reduced motion. Preserve scroll position during refresh.

## Feedback and accessibility

Keep feedback near the affected control. Use an 8 px radius and 12–16 px inset for grouped messages. Announce brief confirmations such as “Link copied” once with a polite status. Keep important instructions available after dismissal. Reserve urgent alerts for problems requiring immediate attention.

Show progress during a save. Confirm success only after acknowledgment. Preserve input on failure and offer a specific correction or retry. Warn when the plan may be stale without showing routine checks. Name the affected item and consequence before destructive actions.

Meet [WCAG 2.2 AA](https://www.w3.org/TR/WCAG22/). Check contrast of at least 4.5:1 for normal text and 3:1 for large text and essential control cues. Test keyboard and screen reader use, visible focus, 320 CSS px reflow, 200% text, long labels, touch, reduced motion and missing fonts on mobile and desktop.
