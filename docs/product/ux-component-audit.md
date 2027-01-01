# Second UX audit — components, layout and wording

**Decision.** Prioritize the assumptions behind results, the identity of the selected data and the difference between completion and validation. Keep the existing visual system. The [first audit](ux-audit.md) addressed controls in isolation. This pass uses the [component review](../../skills/ux-workflow-review/references/component-design.md) to check what remains understandable when related controls are separated, collapsed or translated.

## Scope and evidence

Application revision `1ec5882`, skill revision `12c1829`. Chrome, disposable synthetic workspace, Spanish, 840 CSS pixels high at widths 1280, 931, 390 and 320. The 21 states covered backtest history, creation and report, comparison setup and two kinds of result, three asset views, two storage views, unavailable connections, paper sign-in, experiment editor, report and history, pattern editor, combination, study, history and cancellation. The two endpoint widths were captured for visual review. The intermediate widths were checked for page overflow. No page-level horizontal overflow surfaced. Nested scrolling was measured separately.

Follow-ups covered a second experiment, a two-timeframe signal, switching languages, filtering assets, selecting a pair, opening and cancelling deletion, and reloading history. The first pass restricted requests to local reads. Purchase and sample previews were rechecked with their calculation requests enabled. Errors caused by blocking those requests were excluded. No job, deletion, connection or bot command was submitted. No physical device, assistive technology or participant study was involved. Observations below are reproducible interface states. Possible user mistakes are hypotheses. No confirmed data loss or computational defect was observed.

## High priority — interpretation and decision context

### H1. Different starting costs are easy to miss

- **Reproduce.** Open a new backtest and experiment on the same 60,000-bar BTC/EUR hourly version. Both use EUR 1,000 initial cash and a quantity of two. The backtest starts with 100 bps spread and 50 bps slippage per side. The experiment starts with 10 and 5. The first-close purchase estimates are EUR 20,276.6388 and EUR 20,095.95588. The manual profile looks identical by name.
- **Change.** Show the effective spread and per-side slippage next to the profile in both editors. Offer to carry an explicit configuration across. Decide separately whether different defaults are intentional. Preserve every saved run.
- **Verify.** With identical data, sizing and costs, compare estimates and submitted parameters. Change one assumption and check that the difference is visible before running. The observed difference is an estimate, not realized P&L.

### H2. The capital warning disappears from the submission decision

- **Reproduce.** In H1, the 320 px layout puts the purchase shortfall 880 px above Run backtest and 1,532 px above Run experiment, measured from the top of each element. Both actions are enabled. The last summary shows the market and dates.
- **Change.** Carry a compact warning into the launch summary when relevant. For example, “First purchase estimate exceeds cash by EUR 19,095.96” with an “Edit position” link. Keep it advisory because a later entry can have a different price.
- **Verify.** At the bottom of both forms, edit cash, quantity and fees. Confirm the warning updates or clears with the current quote. Distinguish an unavailable estimate from sufficient cash.

### H3. A finished experiment can have no validation

- **Reproduce.** In experiment history the ETH/EUR case reads completed with 12 of 36 planned replays. The report explains that 24 were skipped and none of four windows qualified. Another completed example ran all 36 but proposed no candidate. The first visible status describes processing alone.
- **Change.** Pair execution status with a separate verdict. For the first case use “Finished · No validation” and “No eligible configuration in 4 of 4 windows”. For the second, surface the actual failing rule and scenario above the metrics. Source the verdict from the report or an authoritative summary. Never infer rejection from a partial replay count alone.
- **Verify.** Compare skipped, fully evaluated but rejected, eligible and cancelled fixtures. Match history and report without fetching every full report on list load.

### H4. Reopened pattern findings lose time context

- **Reproduce.** A new scan shows 1h. In the saved BTC/EUR scan the heading lists dates, 10,000 bars, costs and 1,580 comparisons. The columns show 1, 5, 10 and 20 bars without the base interval. History also omits it. The selected five-bar result has a limited sample despite 1,223 events and only 41 matched pairs.
- **Change.** Keep symbol, interval and version together in history and report. Use “5 bars · 1h each” for this example. Put the evidence status and matched count next to the selected result. Keep the distinction between an exploratory contrast and a candidate.
- **Verify.** Reopen two scans of the same symbol at different intervals. Confirm horizon, matched sample and evidence state without returning to setup. Preserve the actual bar unit for session-based markets.

### H5. The comparison explains what changed far above the values

- **Reproduce.** Compare two three-bar runs with quantities one and two. The introduction names quantity, then charts show A and B. The actual quantities follow dates, source codes, two full hashes and model information. With different histories the warning appears above the chart but the periods still appear much later.
- **Change.** Put a compact difference row before the charts, for example “Quantity per order · A 1 BTC · B 2 BTC”. Put conflicting periods next to the mismatch notice. Move identical technical fields into expandable provenance with copyable full IDs. Keep sample warnings expanded.
- **Verify.** Compare quantity-only, fee-only and different-history pairs at 320 px. Identify both sides and the changed assumption without crossing the technical metadata. Preserve the existing suppression of paired differences on unmatched samples.

## Medium priority — selection, navigation and recovery

| ID | Reproducible observation | Proposed change and acceptance check |
| --- | --- | --- |
| M1 | At 320 px, selecting A and B in the last two rows leaves the Compare button about 288 px above the viewport. The list identifies similar runs mainly by hash. | Show a compact selection summary and “Compare A and B” after the list when the original action is out of view. Verify a side swap, keyboard focus and the two submitted IDs. |
| M2 | From a saved experiment or study, choose History and reload. The previous report reopens. Reloading asset download returns to My assets. | Represent the current view in the URL. Restore the selected view on reload and Back without resubmitting. Test direct report links independently. |
| M3 | In the experiment training table the rejection reason follows return. At 320 px the table needs 463 px of additional width. The validation table needs 972 px more, and 320 px more even at 1280. | Keep status and decisive reason together in the visible row. Expand secondary metrics per row. Preserve a full comparison table. Check the failed threshold and scenario without sideways searching. |
| M4 | With a Doji event at 320 px, Spanish timeframe and window labels are about 1.5 px apart. The English gap is about 18.7 px. The gap almost disappears in Spanish. | Stack the offset below a pair of well-separated fields, or stack all three when labels collide. Repeat Doji at 1h and 4h and verify both summaries after changing the offset. |
| M5 | With two valid conditions and no cost, the analysis action is enabled, the preview shows a dash and the required input shows an example of 0.30%. Native validation still applies. | Show “Enter total cost” next to the preview and link to the field. Keep an explicit zero distinct from empty. Verify blank, zero, decimal comma and a selected profile. |
| M6 | Experiment thresholds 100, 120 and 150 have no visible currency. The hint supplies it. The quantity reads “units” where Backtesting shows BTC. Both manual cost pickers expose 35 choices in the fixture. | Show “Closing thresholds (EUR)” and “Order quantity (BTC)” for this market. Offer liquidity role and volume tier as linked choices for large schedules. Verify the resolved fee and unit after changing market. |
| M7 | On a saved run at 320 px, the history label splits within the word and the full run hash precedes the metrics. The fills table extends 44 px beyond its container, partly hiding price. | Shorten the report tab, move the copyable full ID into details and keep execution time, side and price visible. Check first and last fill against the existing detail dialog. |
| M8 | Storage lists six protected versions with “Select available · 0”. Dataset rows include a raw format code and an unlabelled count. The backtest deletion preview uses generic job wording and IDs. | Show “6 protected · 0 removable”, interval and labeled bar count. Name the record kind and distinguishing parameters in confirmation. Check protected, mixed and filtered sets and cancel without writing. |
| M9 | In the saved pattern report the legend follows the detail panel. The matrix uses short headings and the detail mixes unit-bearing labels with bare control and median values. The English preview also showed “60.000 bars” alongside English number formatting elsewhere. | Place the evidence key immediately above the matrix. Specify units once for related values, keep percentages and counts distinct and format using the chosen locale. Test negative, unavailable and zero effects in both languages. |

## Keep and verify

Keep the separate saved and new views, short version selector with persistent dates, chart range controls, explicit combination summary, inline connection retry and protected-record checks. Filtering assets to ETH updated both the visible series and the synchronization target. Repeating Doji at 1h and 4h preserved the two separate conditions. The unavailable provider state and paper login did not justify a redesign from this sample. Connected sessions and delayed command acknowledgements require a separate controlled check.

**Suggested sequence.** First resolve the cost assumption and outcome wording with regression fixtures. Next improve report hierarchy and side-by-side comparisons. Then address compact layouts, navigation and storage. Repeat this matrix with the same data after changes. Ask a first-time reviewer to identify the active assumptions, whether validation occurred and why the selected result passed or failed. Record incorrect answers separately from task completion time.

## Implementation follow-up

| Findings | Changes |
| --- | --- |
| H1, H2, M6 | Matched new experiment cost defaults to the existing backtest schema. Displayed effective friction and sizing units. Added filtering by liquidity role, moved the purchase estimate to submission and linked back to sizing. |
| H3, M3 | Separated replay counts, skipped simulations and the report verdict. The history checks a single report on request. Training and validation keep the reason in view with expandable metrics and full tables. |
| H4, M4, M5, M9 | Added interval and dataset identity, grouped condition fields at narrow widths, linked the missing-cost prompt to the required input, and placed the evidence key, matched count and units closer to results. |
| H5, M1 | Added a second comparison action after the list, placed differing assumptions and periods above outcome charts and moved technical data into an expandable section. |
| M2, M7 | Restored the audited history and asset views on navigation. Shortened the report tab, retained the full ID in details and prioritized execution time, side and price in compact rows. |
| M8 | Added localized historical coverage, protected and removable counts, record type in confirmation and on-demand strategy details for completed backtests. |

The initial synthetic BTC/EUR case now produces the same purchase estimate in both editors. At 320 CSS pixels the top-to-top distances from estimate to launch were 123 pixels in both, down from 880 and 1,532. Raising initial cash to EUR 25,000 cleared both warnings. This checks presentation and configuration consistency only. The estimates are specific to the fixture.

## Workflow verification after the visual review

The follow-up used Chrome, synthetic histories and keyboard and pointer input. The goal was to identify the selected data, distinguish an outcome from job progress and recover without submitting another job.

| Task and observed risk | Correction and regression evidence |
| --- | --- |
| Identify a short series before analysis. A symbol search could leave an unrelated action available. | Filtering by name now resolves the selected version. The QQQ fixture checks the full ID, format and UTC bounds. An incompatible interval hides actions. Coverage describes endpoints and does not certify continuity. |
| Check a pattern across horizons. Equally spaced marks implied a continuous scale and invalid trial counts could silently block submission. | Each horizon has a separate label. Invalid input is identified before submission. Opening an inconclusive signal and returning with the keyboard restored focus to the same matrix cell. |
| Explain a completed experiment. A finished job could have skipped validation. | The decision and reason precede the metrics. The browser distinguished a failed window and cost scenario from a run with no validation. Changing strategies preserved candidate edits for the same dataset. |
| Reopen and compare simulations. A mismatched response could attach results to the wrong selection. | Backtest and experiment tests reject mismatched report IDs and retry the read. The comparison showed quantities of two and one for the same market. The fill dialog restored the chart range and closed from the keyboard. |
| Check what is safe to remove or pause. An outstanding request is insufficient evidence of a change. | Storage checks exercised cancellation, removal and refresh on synthetic records. A delayed paper pause test retained the running state until acknowledgement and prevented a second request. |

Browser checks included English and Spanish, narrow and wide layouts, breakpoint transitions and simulated text enlargement. Physical devices, screen readers, live provider access and participant comprehension remain unverified. Automated checks alone cannot establish accessibility conformance.
