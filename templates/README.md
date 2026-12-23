# Templates

Blank templates for the documents govkit reads or helps with. `govkit init`
copies them into a new project's `templates/` folder.

| Template | What it is for | Used by |
|---|---|---|
| `metadata.yaml` | Describing a dataset: owner, purpose, classification, fields | `govkit validate-metadata`, `govkit run` |
| `quality-rules.yaml` | Every kind of quality rule, with an example of each | `govkit quality` |
| `deidentification-plan.yaml` | What happens to each field before data leaves the program | `govkit deidentify` |
| `govkit.yaml` | Every option for a full run | `govkit run` |
| `pia-worksheet.md` | Gathering what a privacy impact assessment needs | by hand, or `govkit pia-draft` |
| `ai-use-checklist.md` | Questions to answer before using an AI tool at work | by hand |
| `algorithmic-impact-self-assessment.md` | Weighing a system that makes or recommends decisions about people | by hand |

`starter/` is the small working project `govkit init` creates around them.
