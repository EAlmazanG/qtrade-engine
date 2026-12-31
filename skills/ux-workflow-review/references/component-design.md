# Component design and interface writing

Use the relevant decisions below when designing or reviewing a screen. They are defaults. Preserve a proven local convention when it performs better on the same task.

## Plan the screen before choosing containers

Sketch the reading order in plain text with real labels, representative values and one difficult state. For each region identify the question it answers, the object it changes, the facts needed together and where feedback appears. Combine regions that answer the same question. Remove text that merely repeats a heading.

| Task | Wide layout | Compact layout |
| --- | --- | --- |
| Find and inspect | Title and collection action, filters, count, list and selected detail | Keep search and selection context. Open detail with a return path to the same filtered position. |
| Configure and run | Follow dependencies down one main column. Pair related values and put an updating preview alongside only if it informs edits. | Stack in decision order. Put the consequence and any blocking issue immediately before submission. |
| Interpret a result | Scope and time, outcome and decisive reason, evidence, then supporting detail | Preserve the outcome, qualification and sample together. Let the evidence wrap or expand below. |
| Compare alternatives | Shared context, important differences, then aligned measures in a stable order | Group by measure. Keep both labeled values and the difference together, even when stacked. |
| Monitor or intervene | Show environment, object, freshness and confirmed state beside available actions. Keep the event history below. | Keep identity and pending state visible when acting. Put history behind a clear destination if needed. |

Use the same reading and focus sequence where order affects meaning. Choose a breakpoint when actual content collides or separates from its label. Check both sides. A sticky action earns its space only when it remains in scope and leaves room for focused inputs, errors and the software keyboard.

## Choose a component by behavior

| Need | Prefer | Check before shipping |
| --- | --- | --- |
| Scan comparable records | Table with shared headings and aligned units | Preserve row identity and header relationships. Contain necessary two-axis scrolling inside the table. |
| Browse independent objects | List for similar entries, cards when each object has meaningful independent content or actions | Remove the border mentally. An ordinary form section should still read as a group. |
| Switch between related views | Tabs for peers used one at a time, links for destinations | Avoid hiding prerequisites, sequential steps or values needed for direct comparison in other tabs. |
| Choose one value | Radios when alternatives need inspection, native select for familiar compact options, searchable picker for a directory | Long names and similar options remain distinguishable before and after selection. |
| Select several or change a setting | Checkboxes for independent draft choices. A switch suits an immediate reversible change. | If confirmation or a separate save is required, make that commitment explicit. |
| Enter a quantity | Exact input sized for likely values, visible unit, optional presets | Test negative values where allowed, precision and translated units. Keep paired bounds adjacent. |
| Reveal detail | Inline disclosure for occasional context, dedicated view for sustained work, dialog for a bounded decision | Keep prerequisites and costs outside the disclosure. Restore focus and selection on return. |

## Place and write each element

- **Hierarchy.** Give the page one recognizable title. Use specific section headings that predict their contents when read alone. Reserve strong emphasis for the decision, result or blocker. Use the existing type and spacing scales.
- **Grouping.** Align section starts. Keep less space within a label, value, hint and error group than between groups. Leave more space before a heading than between it and its content. Use a divider when proximity cannot express the boundary. Keep long prose narrower than the working table.
- **Actions.** Put creation beside the collection heading, filtering above the results, row actions on the row and bulk actions beside the selected count. Place submission after its inputs. Emphasize the next commitment in the active scope. Separate irreversible actions from routine ones.
- **Labels and descriptions.** Name the object or quantity with a persistent label. Add a short hint only if it changes a choice, explains an unfamiliar unit or prevents a likely error. Examples may appear in placeholders. Keep requirements visible. Include the visible words in the accessible name.
- **Buttons.** Use a verb and specific object when scope is ambiguous. Replace “Continue” with “Review changes” when a review follows, or “Delete 3 records” when deletion follows. Avoid using the same wording for preview and execution.
- **Messages.** Put a field correction beside its input and a failing job's reason beside its status. Use broader notices for broader impact. Distinguish empty, filtered, loading, stale, unavailable and zero. Offer an action that can resolve the actual state. Announce confirmed changes without stealing focus.
- **Evidence.** Name the measure, comparison basis, unit and time period once at the closest shared level. Put a caveat where it changes interpretation. Use optional help for a definition or method. A chart title may state a supported finding for fixed data. For changing data, describe the measure or recalculate the claim.

## Try to disprove the design

1. Read only the headings, labels and action names. Can you distinguish where to edit, what will change and where to find the outcome? Hide optional help and check again.
2. Trace one value from edit to preview to saved result. Repeat with a long translation, a narrow viewport and an error. Verify that proximity, focus order and accessible names still agree.
3. Switch between two similar objects. Inspect the pending, failed and restored states. Check whether stale text, a previous selection count or a detached action suggests the wrong scope.
4. For each material problem record the screen and state, observed mismatch, likely wrong decision, proposed component or exact replacement copy, and a repeatable check. Mark untested comprehension as a hypothesis. Skip a rewrite if the current version passes and the alternative offers only a stylistic preference.
