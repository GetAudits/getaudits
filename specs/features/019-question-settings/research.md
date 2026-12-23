# 019. Research

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1) |
| Spec | [spec.md](spec.md) |

## Inputs read

- spec.md (23-12-2026). The product owner's two screenshots of a recorded builder's question settings panel, and the form builder recording (`screenshots`, `form-builder-palette.json`, `form-builder-items.json`), read for content only (018 BR-018-01).
- `services/shared/src/getaudits_shared/checklist.py`: the content model every service checks.
- `services/audits/src/getaudits_audits/routes/lifecycle.py` (`submitted_data`), `services/actions/src/getaudits_actions/consumer_app.py`, `services/notifications/src/getaudits_notifications/notices.py`, `services/forms/src/getaudits_forms/internal_app.py`, `services/forms/src/getaudits_forms/routes/requests.py`, `services/shared/src/getaudits_shared/blobs.py`, `deploy/terraform/dev/services.tf`.

## Questions to answer

| # | Question | Finding | Source |
|---|---|---|---|
| R1 | Which of the reference panel's settings do we already have? | Mandatory (`required`), answers with colour, score, failed, photo and comment flags, N/A, help, default comments and up to five links (`links`, label and https URL). | `checklist.py` `_Question`, `Option`, `Link` |
| R2 | Which are missing? | Enabled, a reference picture, email on failure, action plan required, and tags on a question. | Same file; nothing else holds them |
| R3 | Is adding fields safe for saved drafts and published versions? | Yes when each has a default: the model fills defaults on read, so old content validates unchanged (AC-019-08). | `_Model` config in `checklist.py` |
| R4 | What does the submitted audit event say about failed questions? | `failed_questions: [{id, text}]` built from the version's content and the answers. New keys can be added without breaking consumers, which read by key. | `lifecycle.py` `submitted_data` |
| R5 | How are actions raised on failure today? | The actions consumer, on `audit.submitted`, finds the applying configuration (checklist, departments) and raises one action per failed question only when its `apply_mode` is `on_failure`. | `consumer_app.py` lines 205 to 240 |
| R6 | How are people told when a question fails today? | Custom notifications with trigger `failed_question` and a list of question ids, recipients users and roles, sent through each person's channel settings. | `notices.py` `triggered`, `custom` |
| R7 | Where can a picture be stored? | The forms service already writes uploads to its private bucket with presigned links and the shared upload checks (`allowed`, `MAX_SIZE` 10 MB). | `routes/requests.py`, `blobs.py` |
| R8 | How can the audit run show a picture stored by forms? | The audits service keeps its own copy of each published version and has no access to the forms bucket. The forms internal function (today called by analytics) can return a short-lived read link; audits needs the forms function name in its settings and an invoke grant, both additions in Terraform. | `internal_app.py`, `services.tf` (`analytics_env`, `invoke`) |
| R9 | What happens to a disabled question that another question's condition depends on? | Today publish checks reject a condition on a missing question; stripping disabled questions at publish would leave such a condition broken, so publish must refuse it with a clear problem first. | `checklist.py` publish checks |
| R10 | Correction to 018 open question 5 | It said links are missing; they exist (003, up to five). | R1 |

## Decisions carried to the plan

- Fields added to the shared model with defaults; no migration.
- Disabled questions are removed when a version is published; publish refuses conditions on disabled questions.
- Notify and action required travel in the submitted event; actions and notifications read them there.
- Pictures live in the forms bucket under a tenant prefix; the run gets a link from the forms internal function.
