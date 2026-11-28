# cra-clock

Open-source case manager for EU Cyber Resilience Act Article 14 reporting: tracks every deadline from the moment you become aware, drafts the reports field by field as ENISA's reporting platform expects them, and keeps the evidence.

cra-clock is not legal advice: it records the decisions people make and never decides whether a case must be reported.

## Data contract

JSON Schemas describe the case file (`case.yaml`), the event lines (`events.jsonl`), the report drafts and the status document: see [`schemas/`](https://github.com/samy-difallah/cra-clock/tree/main/schemas). Report fields follow version 1.6 of ENISA's Single Reporting Platform glossary.
