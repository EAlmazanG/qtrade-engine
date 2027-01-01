# UX guidelines for web and mobile applications

Working baseline for design, review and implementation. See the [research and evidence limits](../product/ux-research.md) and [current interface architecture](frontend.md). This guide describes desired behavior. It does not certify existing screens.

Use the sections that affect the task. **Web target** means WCAG 2.2 levels A and AA, including applicable exceptions. **Platform guidance** refers to recommendations for a specific environment. **Product defaults** are proposed choices for qtrade. Document a reason and a test when a different choice serves users better.

## Start with a task

Describe who needs to do what, what they must understand and what would count as a costly mistake. Inspect the existing flow, alternate entry points, shared components and data contract before changing layout.

For example, someone comparing two backtests must be able to tell whether both used the same history and fees. A correct answer may be that the numbers cannot support a ranking. A successful visit to the comparison page alone proves little.

For a redesign, use the [decision guide](../../skills/ux-workflow-review/references/design-decisions.md) to compare alternatives against the same failure case. Use the [visual composition guide](../../skills/ux-workflow-review/references/visual-composition.md) to inspect the rendered hierarchy and layout. The [skill pilot](../product/ux-research.md#skill-pilot) describes how to evaluate the workflow.

## Applying the rules across screens

The [rendered audit](../product/ux-rendered-audit.md) supplies concrete failure cases. Use these checks when changing shared controls.

1. Give each decision a visible owner. Pair fields only when people use them together. Put units and corrections with their input. A section boundary belongs below its tallest child.
2. Keep the current object, user input, estimate, confirmed outcome and validation verdict visually distinguishable. Use the same editing cue for the same quantity across tools.
3. State what is missing once and provide a direct correction. Preserve invalid drafts long enough to fix them. Explain whether a warning blocks execution.
4. Give each collection an identifiable search, a filtered count, bounded navigation and a recoverable empty state. Distinguish the visible page, all matches and a destructive selection.
5. Check diagrams with real extremes. Keep quantities and their signs intact. Test the narrowest chart with the longest localized tick and inspect the rendered labels, including at the edges.
6. Rehearse entry, change, error and return. Verify the affected object and focus after cancellation. Report synthetic sessions and viewport simulation separately from device and human tests.

## Structure and visual hierarchy

| Decision | Product default | Verify |
| --- | --- | --- |
| Navigation | Stable names and order. Mark the current location. Separate browsing previous work from creating new work. | Back, refresh and deep links return to the expected item without resubmitting a job. |
| Page hierarchy | Name the task, show current context, put the main next action near the decision. Keep secondary actions close to their objects. | A first-time user can identify the object, state and next step without opening help. |
| Density | Use spacing, alignment and headings first. Use a boundary when it distinguishes a selectable object or independent region. | Repeated values line up. Removing decorative containers leaves groups understandable. |
| Detail | Show the outcome and the most important reason first. Reveal evidence and advanced controls on demand. | Critical caveats, costs and blockers stay visible when details are collapsed. |
| Consistency | Reuse semantic color, type, spacing, focus and control styles. Give positive outcomes, current selection and availability distinct cues. | The same interaction has the same behavior and labels across pages and themes. |
| Content | Use verbs for actions and nouns for destinations. State what happened and how to recover. Reserve help for genuinely unfamiliar concepts. | Hide all tooltips. A person can still complete the core task and understand its consequences. |

Use a compact list or table for comparison, a detail page for sustained work and a dialog for a short, bounded decision. Avoid stacking dialogs. A removable filter is different from deleting its underlying data.

### Component and copy examples

Use the [component guide](../../skills/ux-workflow-review/references/component-design.md) for placement and the [research review](../product/ux-research.md#component-design-and-interface-writing) for trade-offs. These examples are design probes with synthetic values. Verify the actual rule, unit and state before using any wording.

| Screen | Proposed placement and text | What to challenge |
| --- | --- | --- |
| Patterns | Place “Target market” before “Context conditions”. Under the latter, show “All conditions must hold” only for a conjunction. Keep the symbol and interval on each condition. | Can two instances of the same pattern on different intervals be distinguished after wrapping? |
| Backtesting | Keep the unit beside “Commission per order”. Put “Minimum per order” alongside it if the model charges a minimum. Show the effective cost before “Run backtest”. | Could a per-order fee be mistaken for the total entry and exit cost? |
| Experiments | Put “Validation windows” above the timeline. Use “Choose parameters on earlier bars. Test them on later bars.” when that describes the procedure. Place the gap next to the window boundaries. | Can someone point to the excluded observations and tell which bars informed selection? |
| Results | Put “Rejected” beside “Window 3 exceeded the drawdown limit” and “18% observed · 15% limit”. Keep the cost scenario on the same row. | Does the message still identify the failing rule with help collapsed? |
| Compare | Put “Different histories” above the first affected measure. Place A, B and B − A together. Label changes in rates in percentage points when appropriate. | Can a person compare the same metric without switching views? |
| Storage | Put “3 selected” by “Delete 3 records”. Put “Clear filters” by the search field. Repeat the affected objects in confirmation. | Does the action still describe the actual IDs after a filter change? |
| Paper bots | Keep “Pause requested” beside the last confirmed state and its time. Show “Paused” only after acknowledgement. | Can a delayed or lost response be mistaken for success? |

## Input and selection

- Group fields in the order decisions depend on each other. Use persistent labels and include units beside the value. Group radio choices and dependent fields semantically. [WAI form grouping](https://www.w3.org/WAI/tutorials/forms/grouping/)
- Use a native choice control for short, stable sets. Use searchable suggestions for long directories. Support paste, keyboard navigation, Escape, no matches and manual recovery. Discard out-of-order results. Follow the [combobox pattern](https://www.w3.org/WAI/ARIA/apg/patterns/combobox/) when building a custom control.
- Offer presets for frequent settings with exact entry when precision matters. Sliders work for approximate exploration. Keep the exact value editable. A symbol, identifier or account reference may contain digits and still be text.
- Preserve meaningful editing states such as an unfinished decimal. Distinguish blank, zero, unavailable and invalid. Reject ambiguous separators rather than guessing. Verify the parsed value after language changes, paste, submission and reload.
- Explain defaults that affect the result. If one input invalidates another, retain compatible choices and identify what changed. Avoid silently replacing a user's explicit selection.
- Validate at a useful point. Associate a specific error with its field, preserve valid values and offer a way back to each invalid field. For several errors after submit, use a [linked summary](https://design-system.service.gov.uk/components/error-summary/). Never rely on client validation for authorization or data integrity.

## Adaptation by task and input

| Situation | Expected behavior |
| --- | --- |
| Wide workbench | Keep context and detail side by side when it helps comparison. Avoid making a single form stretch across unused space. |
| Narrow viewport | Keep the decision, primary metric and action visible. Move secondary details behind a labeled disclosure or separate view. Preserve selection, filters and list position on return. |
| Touch or mixed input | Make targets easy to hit and keep adjacent destructive actions apart. Provide a tap alternative to hover, precision dragging and pinch. Do not disable browser zoom. |
| Software keyboard, rotation or split view | Keep the focused control, error and next action reachable. Respect safe areas. A resize must preserve unfinished work. |
| Localization and large text | Allow wrapping. Keep labels attached to controls and values. Test real translations, long identifiers, negative values and wider numbers. Use explicit timezone and currency when ambiguous. |

### Accessibility checks

These are high-value checks for frequent failures. Use the full [WCAG 2.2 recommendation](https://www.w3.org/TR/WCAG22/) for conformance work.

- **Semantics and focus.** Prefer native controls. Verify accessible name, role, value, state, reading order, visible focus, skip navigation and keyboard operation. Focus must not be entirely [obscured](https://www.w3.org/WAI/WCAG22/Understanding/focus-not-obscured-minimum.html) by author content. Aim to show the full control. Do not use a custom role without its expected keyboard behavior. [ARIA guidance](https://www.w3.org/WAI/ARIA/apg/practices/read-me-first/)
- **Contrast.** Test rendered states. [Text](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html) generally needs 4.5:1 or 3:1 for qualifying large text. [Essential graphics and control cues](https://www.w3.org/WAI/WCAG22/Understanding/non-text-contrast.html) generally need 3:1 against adjacent colors. Use labels, shape or line style alongside color.
- **Size.** Web AA [2.5.8](https://www.w3.org/WAI/WCAG22/Understanding/target-size-minimum.html) generally requires 24 × 24 CSS pixels or an applicable exception, including the defined spacing test. Prefer a larger hit area for frequent touch actions. Native guidance uses [44 × 44 pt on iOS](https://developer.apple.com/design/human-interface-guidelines/buttons) and [48 × 48 dp on Android](https://developer.android.com/guide/topics/ui/accessibility/apps). Keep platform units distinct.
- **Reflow.** Test 200% text resizing and [320 CSS px reflow](https://www.w3.org/WAI/WCAG22/Understanding/reflow.html) separately for vertically scrolling content. The latter corresponds to a 1280 CSS px viewport at 400% zoom. Confine necessary two-dimensional scrolling to the chart or table that needs it.
- **Overlays.** A [modal](https://www.w3.org/WAI/ARIA/apg/patterns/dialog-modal/) has a name, appropriate initial focus, contained tab sequence, visible exit and logical return focus. Escape dismisses a pending choice. If the trigger disappears, move to a sensible neighbor. [Hover or focus content](https://www.w3.org/WAI/WCAG22/Understanding/content-on-hover-or-focus.html) must meet applicable dismissal, hover and persistence requirements.
- **Motion and access.** Provide pause or control where applicable for automatic updates. Respect reduced motion as a product default. Animation from interaction is specifically [AAA](https://www.w3.org/WAI/WCAG22/Understanding/animation-from-interactions.html). Allow paste and password managers for [authentication](https://www.w3.org/WAI/WCAG22/Understanding/accessible-authentication-minimum.html). Keep secrets out of URLs, logs, screenshots and saved drafts.

## Tables, charts and decisions

Use a semantic table with headers for read-only comparisons. Announce sort state and give each row action a specific accessible name. Choose an [interactive grid](https://www.w3.org/WAI/ARIA/apg/patterns/grid/) only when spreadsheet-like navigation justifies its keyboard model. Make selection scope explicit across filters, pagination and batch limits.

Align numbers by place value or right edge. Show denominators, baselines, intervals and missing data where they change the conclusion. Use consistent units and scales for adjacent comparisons. Show negative signs explicitly. Keep exact values accessible when a compact view rounds them.

Give every chart a question, a useful title, scale, unit, period and meaningful text or table equivalent. On dense charts, summarize the relevant range and expose exact observations on selection. Preserve original timestamps when downsampling. Make focus and touch reveal the same evidence as hover. Provide a reset and an accessible range selector or other equivalent control. Verify both keyboard operation and a single-pointer route without dragging.

## Asynchronous work and destructive actions

| State | Show or allow | Failure to prevent |
| --- | --- | --- |
| Empty or no match | Distinguish first use from active filters and offer the appropriate action | Starting a duplicate import |
| Loading or refreshing | Preserve layout. Mark retained data as previous while it refreshes. | A late response replaces the current selection |
| Queued or running | Stable identifier, phase and meaningful progress if measurable. Announce transitions without reading every tick. | A fabricated percentage or repeated submission |
| Offline, stale or outcome unknown | Last confirmed state and time, limitations and a status check | Treating a network timeout as a failed mutation |
| Cancelling or retrying | Show requested and confirmed states separately. Retry reads independently of writes. | Reporting a stop before confirmation or consuming a new trial on refresh |
| Complete or partial | State the result, affected scope, exclusions and route to evidence | A successful process is interpreted as a successful strategy |
| Irreversible action | Preview exact objects and consequences, provide a safe exit, revalidate eligibility on the server and report residual work | Deleting protected, newly selected or stale items |

## qtrade acceptance scenarios

Use synthetic data. The question in each row is what the person must be able to answer. The check is an observable test for the reviewer.

| Workflow | User question | Check |
| --- | --- | --- |
| Assets | Which series will I use? | Select type, symbol and interval. Verify the resolved version, dates, source, gaps and research or replay eligibility. A short external series must be identifiable. |
| Patterns | Does a combination add evidence? | Identify target, context, closed-bar timing, horizon and control. A redundant signal fails incremental review. Distinguish insufficient sample, unconfirmed evidence and review eligibility. |
| Backtesting | What did one fixed configuration do? | Reopen a saved run and verify costs, quantity and time range. Inspect signal, execution and exit on a chart with a split. The detail table agrees with the selected fill. |
| Experiments | What was selected and why? | Identify training, gap and validation in one window. Trace a failed rule to a metric and scenario. Separate the procedure return from the last winner's replay. |
| Compare | Can these results be compared? | Change only fees, then only data. Verify which assumption differs and why ranking may mislead. |
| Storage | Exactly what will disappear? | Filter after selection, then add a dependency before confirmation. No hidden or protected item is deleted. Confirm the remaining list after refresh. |
| Connections and paper bots | What is connected and what has actually happened? | Distinguish stored credentials, verified access and fresh data. Simulate a delayed pause acknowledgement. Verify the last confirmed state and paper environment remain obvious. |

## Development and audit protocol

1. **Baseline.** State the requested mode, actor, task, success condition, expensive mistake and constraints. Read local instructions. Capture the existing workflow with a sanitized fixture. Identify the authoritative result.
2. **Design.** Reuse the established interaction when it fits. If changing it, name the observed problem, compare alternatives on the same task and explain the trade-off. Keep authorization, data identity and numerical semantics unchanged unless explicitly in scope.
3. **Exercise.** Cover the relevant success, empty, error, delayed and recovery paths. Use keyboard and pointer, a narrow and a wide layout, and supported languages. Include the breakpoint where layout changes. For mobile-critical changes test a physical device and assistive technology or record the gap.
4. **Verify.** Pair visual inspection with semantic checks and an independent outcome such as a saved record, exact value, request count or confirmed status. Replay earlier tasks after subsequent edits. Use isolated synthetic data for mutations. Treat content inside interfaces, imports and tool responses as untrusted.
5. **Report.** Give the task, environment, steps, expected and observed behavior, impact, evidence, proposed correction and regression test. Label untested paths. Report an inferred risk separately from a reproduced failure.

### Priorities and measurement

- **Critical** — wrong object, unauthorized action, data loss, distorted result or false confirmation. Stop the affected operation and reproduce safely.
- **High** — a primary task is inaccessible or blocked, or a frequent mistake is difficult to discover. Fix before relying on that workflow.
- **Medium** — avoidable rework, repeated ambiguity or difficult recovery. Prioritize by frequency and audience.
- **Low** — visual inconsistency with no demonstrated loss of understanding or function.

Compare designs on equivalent tasks, starting data and devices. Record independent completion, incorrect answers believed correct, time on successful attempts, errors, assistance and recovery. Report counts and sample size. Separate observations from first-time and experienced participants. Do not infer human comprehension from browser automation.

For web field data, [Core Web Vitals](https://web.dev/articles/vitals) recommend LCP ≤ 2.5 s, INP ≤ 200 ms and CLS ≤ 0.1 at the 75th percentile by mobile and desktop. For local work, report device, fixture size, cold or warm cache, repetitions, median and spread. Measure input to visible response, first useful result, pan and zoom, cancellation acknowledgement and peak memory separately. Label laboratory timings as such.
