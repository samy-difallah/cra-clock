# cra-clock

Open-source case manager for EU Cyber Resilience Act Article 14 reporting: tracks every deadline from the moment you become aware, drafts the reports field by field as ENISA's reporting platform expects them, and keeps the evidence.

cra-clock is not legal advice: it records the decisions people make and never decides whether a case must be reported.

## Usage

A case is a folder under `./cases` (change it with `--root DIR`, given before the command): `case.yaml`, written by people, describes the case; `events.jsonl`, written only by cra-clock and append-only, records what happened and when. Keep the folder in git.

```sh
# Open a case: prints its ID and writes a commented case.yaml to fill in by hand.
cra-clock open --kind vulnerability --title "Remote code execution in the update service" \
  --aware-at 2026-11-23T14:05:00+01:00 --vulnerability CVE-2026-1234

# Record what happens; --at defaults to now.
cra-clock record 2026-0001 decision --reported --rationale "Exploited in the wild."
cra-clock record 2026-0001 filed early-warning --reference SRP-42
cra-clock record 2026-0001 fix-available --at 2026-11-25T09:00:00Z
cra-clock record 2026-0001 filed notification

# A wrong event is never edited: retract it by its seq, then record the right one.
cra-clock record 2026-0001 retract 4

# Draft a report field by field, as the reporting platform asks for it: written to
# reports/early-warning.json and shown with the missing required fields first.
cra-clock draft 2026-0001 early-warning
cra-clock draft 2026-0001 final-report --format json

# Every deadline of every case, overdue cases first; or one case, as JSON.
cra-clock status
cra-clock status 2026-0001 --format json

# Check every case against the data contract: each problem with its file, line and field.
cra-clock validate
```

Times are RFC 3339 with an offset or `Z`; a time without one is an error, never assumed to be UTC. Reports are recorded in the order the reporting platform takes them: early warning, notification, final report. Fill in `case.yaml` by hand and run `draft` again until no required field is missing. `validate` exits with code 1 when it finds a problem, `draft` when a required field is still missing (the draft is written all the same), `record` when it refuses an event, and `status` when a case cannot be loaded (the other cases are shown all the same); an overdue deadline does not change the exit code.

Deadlines are computed from the recorded facts only: the early warning is due 24 hours and the notification 72 hours after `aware_at`; the final report 14 days after the `fix-available` event for a vulnerability, and one calendar month after the filed notification for an incident. Periods are exact durations, never extended past a weekend or holiday. A deadline whose trigger is not recorded is `waiting`; a `--not-reported` decision turns every unfiled deadline into `not_required`. `status` also flags what a case still lacks: a decision, the fix date, required fields of the next report to file, or a report filed late.

## Data contract

JSON Schemas describe the case file (`case.yaml`), the event lines (`events.jsonl`), the report drafts and the status document: see [`schemas/`](https://github.com/samy-difallah/cra-clock/tree/main/schemas). Report fields follow version 1.7 of ENISA's Single Reporting Platform glossary.
