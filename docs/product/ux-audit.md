# Research workspace UX audit

Using [workflow review](../../skills/ux-workflow-review/SKILL.md) and the [acceptance scenarios](../architecture/ux-guidelines.md#qtrade-acceptance-scenarios), a local researcher must select the intended history, inspect and compare results and clean up records without confusing a requested change with a confirmed outcome.

See the [second component and content audit](ux-component-audit.md) for additional findings after these changes.

## Baseline and change list

At 5d5b7bb, Chrome with synthetic data, English and Spanish, 320 and 1280 CSS pixels wide by 840 high. The 13 distinct states were saved runs, new backtest, saved report, new experiment, patterns, comparison setup and result, assets, sync, import, connections, storage and embedded paper panel. No page overflow or axe violations surfaced in 56 checks. Opening Experiments and explicitly selecting New experiment reached the same editor, giving 52 distinct combinations. The following separate checks identified problems.

| Priority | Reproduce and observe | Correction and regression check |
| --- | --- | --- |
| High | In the mobile market picker, choose a symbol with several versions. The date range and count push the ID outside the control. A wrong selection is plausible. | Keep the ID first and show coverage outside the select. Switch versions and verify dates and ID together. |
| High | Submit an incomplete comparison. Focus stays on submit and the accessible field names omit the visible A/B labels. Editing a selected report discards its ID. | Focus and describe the first invalid choice. Retain the selected ID for correction. Verify the pair against both summaries. |
| High | Code inspection found a stale status risk after changing credentials if the subsequent status read fails. | Invalidate uncertain state, disable dependent actions and recover with a read-only retry. Simulate a lost response. |
| Medium | Filter storage to zero matches. Only counts distinguish an empty database from a search miss. Bulk selection silently stops at 200. | Distinguish states, expose the limit and clear the filter. Verify selected revisions, cancellation and refreshed results. |
| Medium | Inspect a fill with a single pointer without dragging. Changing the visible interval depends on gestures or keyboard shortcuts. The wheel handler also consumes browser zoom. | Offer precise interval entry inside the chart and preserve browser zoom. Compare rendered candle counts after changing and resetting the interval. |
| Medium | Move the pointer from an 18 px help control across the gap to its text. The explanation disappears. Saved report links also have small hit areas. | Provide contiguous hover and keyboard dismissal, increase targets and check narrow layouts. |

## Repeat review

- Repeated the original 56 checks with the same data and added experiment history in both languages and sizes. No axe violations, page overflow or uncaught browser errors surfaced. Inspected mobile screenshots of the version selector, storage rows and open fill.
- Switched from 60,000 to 10,000 hourly bars in Assets, Patterns, Backtesting and Experiments. Verified the selected ID prefix and new end date. Checked page widths at 320, 520, 521, 600, 601, 720, 721, 760, 761, 931 and 1280 pixels.
- Submitted missing and duplicate comparison IDs, checked focus and traversed help with a pointer before dismissing it with Escape. Reopened a pair differing in order quantity. Component tests also cover changes to fees and data identity.
- In the 36-bar fixture the chart rejected bars 3–4 and rendered seven candles for 3–9. Reset and closed the dialog. The chart test also exercises a split and the price basis.
- Ran an experiment with 36 planned replays and checked the reported spread and slippage scenarios. Cancelled a 60,000-bar pattern scan, verified its cancelled status and absent report, then confirmed a queued backtest completed and a previous saved report matched the fixture.
- In an isolated volume, selected, cancelled, then confirmed deletion of a test backtest, experiment, pattern study and dataset by ID. Verified removal after refresh. Tested the 200-record cap with 201 eligible rows. Reopened compatibility details on five routes and checked keyboard focus return and request reuse.
- Tested credential recovery with a simulated lost status response. The expected request sequence is GET, DELETE, GET, GET. The shared paper panel tests simulate stale state and retry of an uncertain command with the original identifier.

These are reviewer and automated checks. No participant study, physical phone, screen reader, authenticated external provider or live trading session was used. Viewport checks do not establish full accessibility conformance.
