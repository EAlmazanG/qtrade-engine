# Choosing between designs

Use this guide to diagnose a recurring issue, compare proposals or resolve competing advice. The principles are hypotheses about behavior. Local evidence, truthful state, accessibility requirements and user control take priority. Apply the relevant rows, then test the predicted difference.

## From intent to a testable alternative

1. **User and context.** Use observed friction, actual words and constraints. A first-time operator on a phone and an experienced analyst comparing records may need different paths to the same outcome. Include situational constraints such as glare, one-handed use, slow connectivity and interruption.
2. **Information architecture.** Group by what the person needs to decide. Check the destination name, parent, entry points and return path. Then choose the visible order inside each screen. Moving a misplaced task can remove more confusion than restyling it.
3. **Continuity and control.** Predict what a familiar interaction should do. Identify saved, pending and reversible changes. Keep orientation and a safe exit when revealing detail or changing input method. Offer an accessible equivalent for gesture, speech or hover.
4. **Prototype.** Compare alternatives with identical values, task and constraints. Use a rough sketch for sequence, interactive controls for state and a rendered view for spacing. Include the strongest counterexample to the preferred option.
5. **Observe and refine.** For first use track the unaided first action and correct completion. For repeated work examine time, unnecessary steps and errors. After a break check whether people can resume. Record severity, recovery and perceived effort separately. Compare against a baseline and preserve conflicting evidence.

## Diagnose the failure

The final column names the relevant concepts in [Laws of UX](https://lawsofux.com/). Use the behavior and check to choose a remedy. Naming a law alone cannot establish that the remedy works.

| Observed problem | Design move and countercheck | Concepts |
| --- | --- | --- |
| Users hesitate between near-identical options | Reveal the discriminating consequence alongside each choice. Filter large directories by a meaningful attribute. Keep competing alternatives visible when comparison matters. Check time and wrong selections. | Choice Overload, Hick’s Law |
| People forget earlier settings | Group dependencies and carry forward the few values needed for the next decision. Test after a distraction with no notes. Avoid fixed item limits. | Chunking, Working Memory, Miller’s Law |
| Simplification hides meaningful assumptions | Remove duplicate input, derive safe values and expose the basis and override. Ask which assumption changes the outcome. | Cognitive Load, Tesler’s Law, Occam’s Razor |
| Familiar controls surprise people | Preserve expected semantics and stable locations. When changing a convention, test the first click and the return path. | Jakob’s Law, Mental Model |
| A label seems to belong to the wrong field | Adjust spacing first. Use a shared surface for an independent region or a connector for a real dependency. Hide outlines and inspect again. | Law of Proximity, Law of Common Region, Law of Uniform Connectedness |
| A readout looks clickable or structure disappears in noise | Give like behaviors like treatments. Reduce competing shapes and distinguish editable, selected and informational content. Test in grayscale. | Law of Similarity, Law of Prägnanz |
| A critical warning goes unnoticed | Move it to the affected decision, reduce competing emphasis and keep the key implication near the commitment. Ask what could go wrong before submission. | Selective Attention, Von Restorff Effect, Serial Position Effect |
| A frequent action is hard to reach | Expand the target and separate adjacent risks. Test touch, pointer movement and keyboard order. Make safe shortcuts discoverable. | Fitts’s Law, Pareto Principle |
| A long setup encourages guessing | Prepopulate verified values, show guidance at the first consequential choice and preserve expert speed. Test without a tutorial. Avoid arbitrary deadlines. | Paradox of the Active User, Parkinson’s Law, Flow |
| People repeat a request or lose their place | Acknowledge input quickly. Show real phases, remaining work when known and a route back. Simulate interruption, a late reply and a failed retry. | Doherty Threshold, Goal-Gradient Effect, Zeigarnik Effect |
| A valid pasted value changes meaning | Accept equivalent formats, show the normalized value and ask about ambiguous input. Verify the persisted quantity and unit. | Postel’s Law |
| A polished default persuades users to accept a poor result | Expose the basis, uncertainty and alternatives. Test a plausible misleading result. Record correctness separately from visual preference. | Cognitive Bias, Aesthetic-Usability Effect |
| A difficult moment or ending erodes confidence | Rehearse the most stressful failure and final transition. Show confirmed outcome, affected object, next step and recovery. Verify after reopening. | Peak-End Rule |

## Resolve tensions explicitly

- **Speed and trust.** Measure input acknowledgement separately from completion. Use a truthful pending state when duration is unknown. A response-time heuristic is a diagnostic cue. Never fabricate progress, introduce delay for persuasion or claim success in advance.
- **Simplicity and precision.** Automate conversions and calculations with clear provenance. Keep the assumptions, active overrides and irreversible consequences visible. A fixed number of choices, color ratio or column count cannot decide a design.
- **Consistency and context.** Preserve terminology and results across devices. A phone may use a separate detail view while a desktop keeps comparison columns visible. Check loss of context in both directions.
- **AI and autonomy.** Distinguish user input, imported data, inferred defaults, suggested edits and applied changes. Show a short change preview and the evidence behind it. Preserve manual edits across regeneration or ask before replacing them. Make refusal and correction as discoverable as acceptance. Keep the last confirmed state visible when automation fails. Test a stale suggestion after switching objects.
- **Attention and access.** Contrast, focus visibility, comfortable targets and nonvisual access constrain the visual treatment. Avoid hiding essential information in hover states, using weak text to make a screen feel quieter or relying on animation to carry meaning.

## Source trail

- [UX Design Institute, seven UX principles](https://www.uxdesigninstitute.com/blog/ux-design-principles-2026/) informs task context, consistency, hierarchy, user control, inclusive access, usability and automation.
- The [Figma resource library](https://www.figma.com/resource-library/ui-ux-design-principles/) leads to [UI design practices](https://www.figma.com/resource-library/ui-design-principles/) and [UX process and principles](https://www.figma.com/resource-library/what-is-ux-design/). Apply the research and iteration cycle to the workflow and the visual principles to each decision point.
- [Laws of UX](https://lawsofux.com/) supplies the behavioral vocabulary above. Treat its examples as possible mechanisms. Test their applicability and reject manipulative uses.
- Adam Wathan and Steve Schoger, *Refactoring UI*, supplied PDF. Pages 7–34 inform the feature-first design process and constrained scales. Pages 35–100 cover emphasis and layout, 101–136 type, 137–170 color, 171–198 depth, 199–218 imagery and 219–252 refinement and practice. The [visual guide](visual-composition.md) translates these ideas into rendering checks.
- [WCAG 2.2](https://www.w3.org/TR/WCAG22/) supplies web accessibility criteria. Use the applicable conformance target and exceptions. Record platform guidance separately.
