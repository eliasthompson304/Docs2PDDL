# Pipeline A and B test results

Slides 9–10 of *AI Planning for Agentic AI* present eight selected Gemma runs across five documents. These historical results predate the Docs2PDDL refactor. The slide reports a selection of runs, so it cannot establish an overall winner.

**Admission** counts action definitions that compiled out of those extracted. **Source-rule agreement** counts actions whose roles, requirements and effects all matched the document. For example, Pipeline B with Gemma E4B compiled all three employee access actions with a task, but none matched every source rule.

| Document | Gemma | Pipeline | Admitted / extracted | Compilation | Source-rule audit |
|---|---|---|---:|---|---|
| Arithmetic and concatenation | 12B | B Source-first | 5/5 | with task | 5/5 match the source |
| Arithmetic and concatenation | E4B | A Staged | 5/5 | with task | 4/5 match. Result type too broad. |
| Meeting rooms | 12B | A Staged | 4/4 | together | 3/4 match. Finished state missing. |
| Meeting rooms | 12B | B Source-first | 4/4 | together | 4/4 match the source |
| Employee access | 12B | B Source-first | 3/3 | together | 3/3 match the source |
| Employee access | E4B | B Source-first | 3/3 | with task | 0/3 match all source rules |
| SAP Concur recall | 12B | A Staged | 6/8 | individually | Recall captured. Restart rule missing. |
| Niryo pick-and-place | 12B | B Source-first | 5/6 | individually | Stop captured. Movement rule rejected. |

## Reading the results

- **Together** means the full set of actions compiled as one domain.
- **With task** means the reported compilation used a specific planning task.
- **Individually** means the full domain failed to compile. The count covers actions accepted separately. The slide gives qualitative findings for these two procedures, so the [JSON data](results.json) uses `null` for their source-rule scores.

## Supporting records

The presentation and supporting records are in the original OntoExecute research workspace. The paths in [results.json](results.json) refer to that workspace. This repository includes the eight reported results.

- The original benchmark rescore (`Pipeline_A_and_B_Original_Benchmark_Rescore_20261208.json`) records action-level differences for the authored examples.
- The staged meeting-room rescore (`Slide_11_Staged_12B_Meeting_Rooms_Rescore.json`) treats `organize_meeting` and `organizes` as equivalent. The missing `finished` effect accounts for the remaining mismatch.
- The published-procedure comparison (`comparison_rows.csv`) and experiment report (`final_report.md`) distinguish whole-domain compilation from individual action checks.
