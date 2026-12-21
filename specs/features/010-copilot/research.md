# 010. Research

RPI phase 1. Facts with sources for spec.md. No code.

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1) |
| Feature | 010 Copilot and AI drafting on Amazon Bedrock |

## Inputs read

- Live portal mapping `screens/output-live/mapping/not-in-menu-copilot.json` (interface text only): route `/copilot`, title and heading text, one message box, one suggestion (generate a fire safety inspection template), Attach File, and a strap line that claims "compliance intelligence". No answers, conversation list, settings or limits are recorded. The strap line is not reused (constitution article 8).
- Live portal `api-endpoints.json`: no AI or Copilot endpoints are recorded.
- Demo portal mappings: template builder (Create with AI and Convert Document marked "Coming soon"), management view concept (AI insights tab, no content recorded).
- Constitution articles 8, 9, 10; 003 spec (content checks and field types), 007 spec Q2 and 009 spec Q7 (scope moved here), 008 library wording rules (`services/forms/src/getaudits_forms/library_files.py`, claim word check).
- Claude developer documentation, "Claude in Amazon Bedrock (bedrock-mantle)", platform.claude.com/docs/en/build-with-claude/claude-in-amazon-bedrock, read 20-12-2026.

## Questions to answer

| # | Question | Answer | Source |
|---|---|---|---|
| R1 | Which Bedrock interface? | Claude in Amazon Bedrock serves the Messages API at `https://bedrock-mantle.{region}.api.aws/anthropic/v1/messages` with the same request shape as the Claude API; the older `bedrock-runtime` endpoint serves InvokeModel and Converse. The Python client is `AnthropicBedrockMantle(aws_region=...)` from `anthropic[bedrock]`, signing with the standard AWS credential chain (the Lambda role). | Claude in Amazon Bedrock page, "Making your first request", "Install an SDK" |
| R2 | Model ids? | Ids carry an `anthropic.` prefix, for example `anthropic.claude-opus-5-5`, `anthropic.claude-sonnet-5-5`, `anthropic.claude-haiku-5-5`. Access to Opus 5.5 is granted per AWS account ("See Access"); the account owner enables it in the Bedrock console. | Same page, "Supported models", "Access" |
| R3 | Can inference stay in the EU? | Two endpoint types: Global ("dynamic routing across all available regions") and Regional ("resolves to the single AWS region you specify, for data-residency requirements"), and "Regional endpoints carry a 10 percent pricing premium over global endpoints". EU regions: eu-central-1, eu-central-2, eu-north-1, eu-south-1, eu-south-2, eu-west-1, eu-west-2, eu-west-3, all also Global; eu-north-1 and eu-west-1 are "In-region only" ("direct single-region routing without an inference profile"). Checked in T1: the pages do not say how an EU inference profile is chosen on this endpoint (no id prefix, header or client argument is documented). The Python SDK (`anthropic` 2.23.0) builds `https://bedrock-mantle.{aws_region}.api.aws/anthropic` from the client's region, and each reply reports `usage.inference_geo`. Decision in plan A2: the eu-west-1 Regional endpoint. | Same page, "Regions"; AWS "Cross-Region inference" and "Amazon Bedrock Mantle" pages; read 21-12-2026 |
| R4 | Data handling? | "Amazon Bedrock governs data handling for Claude in Amazon Bedrock"; "Anthropic personnel have no access to the inference infrastructure." AWS: "Amazon Bedrock doesn't share your content with model providers under any mode"; "AWS may retain your inputs and outputs for abuse detection. The model provider doesn't receive them"; "Default means the data retention policy of the model applies"; Claude Fable 5 traffic is kept up to 30 days for abuse detection, and "Claude models released before Claude Fable 5 don't require data retention". Not found in the pages read (T1): whether prompts are used to train models, and whether Opus 5.5 requires the 30 day mode (the endpoint's model record has `data_retention.allowed_modes`; a runbook check). The AI notice quotes only the sentences above. | Same page; AWS "Data protection in Amazon Bedrock", "Data retention" and "Abuse detection" pages; read 21-12-2026 |
| R5 | IAM? | Role-based access: the permission is `bedrock-mantle:CreateInference`, scoped to the allowed model ARNs. Bearer tokens (`bedrock-mantle:CallWithBearerToken`) are not needed and are denied. | Same page, "Authentication" |
| R6 | Which features work there? | Supported: Messages API, prompt caching, thinking, tool use, citations, structured outputs. Not supported: Files API and URL sources (send files inline), server tools, Message Batches, Models API, server-side fallback (use a client-side pattern). | Same page, "Feature support" |
| R7 | Limits? | Default quota 2 million input tokens a minute per account; up to 5 million input and 500,000 output tokens a minute on request. Requests a minute are set by AWS. Logs go to CloudWatch and CloudTrail. | Same page, "Quotas", "Monitoring and logging" |
| R8 | Documents? | PDFs are sent inline as base64 `document` blocks; images as `image` blocks. Word files are not a document block type, so the service extracts their text (a .docx is a zip with `word/document.xml`, readable with the Python standard library). | Claude API documentation (PDF support; vision); Office Open XML file structure (ECMA-376) |
| R9 | Model behaviour that affects the plan? | Claude Opus 5.5 always thinks (effort `low` to `max`, default `medium`); forced `tool_choice` `any` or `tool` is refused, so structured results use structured outputs (`output_config.format`) and read tools use `tool_choice` `auto`; responses can stop with `refusal`, which must be checked before reading content; assistant prefill is refused. | Claude API documentation (models, structured outputs, refusals) |
| R10 | How does Copilot read figures without reading other schemas? | The analytics service already answers the 007 dashboards from its facts. The copilot service calls analytics through its internal function (the `use_internal` pattern in `infra/stacks`, used by forms for platform in 008 T11), passing the person's access grant, so analytics applies the same scope checks. | 007 plan; `infra/stacks/forms.py` |

## Not found in the recordings

Conversation history, answers, settings, limits, upload rules, draft labels and the insights content are not recorded; the spec designs them.
