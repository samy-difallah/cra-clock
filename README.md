<h1 align="center">cra-clock</h1>

<p align="center"><a href="https://pypi.org/project/cra-clock/"><img src="https://img.shields.io/pypi/v/cra-clock" alt="PyPI version"></a> <a href="https://pypi.org/project/cra-clock/"><img src="https://img.shields.io/pypi/pyversions/cra-clock" alt="Python versions"></a> <a href="https://github.com/samy-difallah/cra-clock/actions/workflows/ci.yml?query=branch%3Amain"><img src="https://github.com/samy-difallah/cra-clock/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI status"></a> <a href="https://github.com/samy-difallah/cra-clock/blob/main/LICENSE"><img src="https://img.shields.io/github/license/samy-difallah/cra-clock" alt="License"></a></p>

Open-source case manager for EU Cyber Resilience Act [Article 14](https://eur-lex.europa.eu/eli/reg/2024/2847/oj/eng#art_14) reporting: tracks every deadline from the moment you become aware, drafts the reports field by field as ENISA's [reporting platform](https://www.enisa.europa.eu/topics/product-security/single-reporting-platform-srp) expects them, and keeps the evidence.

cra-clock is not legal advice: it records the decisions people make and never decides whether a case must be reported.

The [design document](https://github.com/samy-difallah/cra-clock/blob/main/docs/design.md) describes the data contract, the deadline rules and their official sources.

## Installation

cra-clock needs Python 3.12 or later:

```sh
pip install cra-clock
```

It runs offline: no command makes a network request.

## Usage

A case is a folder under `./cases` (change it with `--root DIR`, given before the command): `case.yaml`, written by people, describes the case; `events.jsonl`, written only by cra-clock and append-only, records what happened and when. Keep the folder in git.

```sh
# Open a case: prints its ID and writes a commented case.yaml to fill in by hand;
# what to do next goes to stderr.
cra-clock open --kind vulnerability --title "Remote code execution in the update service" \
  --aware-at 2026-11-23T14:05:00+01:00 --vulnerability CVE-2026-1234

# Record what happens; --at defaults to now. Each event is shown on one line, with its number:
# ✓ 2026-0001 #2  decision: reported  2026-11-23 14:10 UTC
cra-clock record 2026-0001 decision --reported --rationale "Exploited in the wild."
cra-clock record 2026-0001 filed early-warning --reference SRP-42
cra-clock record 2026-0001 fix-available --at 2026-11-25T09:00:00Z
cra-clock record 2026-0001 filed notification

# A wrong event is never edited: retract it by its number, then record the right one.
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

# The coordinating CSIRT: from the case's manufacturer.establishment, or for a Member State.
cra-clock csirt 2026-0001
cra-clock csirt --member-state GR --format json
```

Three example cases show a vulnerability with its final report next, an incident whose notification is due soon with required fields missing, and a case recorded as not reported: see [`docs/examples/`](https://github.com/samy-difallah/cra-clock/tree/main/docs/examples), and try `cra-clock --root docs/examples status`. Their deadlines fall in late 2026, so run today their unfiled deadlines show as overdue; the tests show them as of 1 December 2026, 09:00 UTC.

- **Times**: RFC 3339 with an offset or `Z`; a time without one is an error, never assumed to be UTC. The current time is rounded up to a whole second; the times you give are kept as given.
- **Filling in a case**: edit `case.yaml` by hand and run `draft` again until no required field is missing. Its table groups the fields by what the platform requires, missing ones first, and keeps the empty optional ones so that you see what else can be given.
- **Filing order**: reports are recorded in the order the reporting platform takes them: early warning, notification, final report.
- **Validation**: `validate` lists every case, valid or not, with its problems under it; the closing summary goes to stderr.
- **Errors**: every error goes to stderr and starts with `Error:`, with what to do next on the line below when cra-clock knows it.

Exit codes:

| Code | Meaning |
|---|---|
| `0` | Success. An overdue deadline does not change the exit code. |
| `1` | `validate` found a problem. |
| `1` | `draft` left a required field missing; the draft is written all the same. |
| `1` | `record` refused an event. |
| `1` | A case could not be loaded; `status` shows the other cases all the same. |
| `1` | `csirt CASE` found no `manufacturer.establishment` in the case. |
| `1` | A file could not be read or written, or the root folder of `status` or `validate` does not exist. |
| `2` | Usage error, such as a case given by its path instead of its ID (`2026-0001`). |

Deadlines are computed from the recorded facts only:

| Report | Trigger | Due |
|---|---|---|
| Early warning | `aware_at` | 24 hours later |
| Notification | `aware_at` | 72 hours later |
| Final report, vulnerability | `fix-available` event | 14 days later |
| Final report, incident | filed notification | One calendar month later |

Periods are exact durations, never extended past a weekend or holiday. A deadline whose trigger is not recorded is `waiting`; a `--not-reported` decision turns every unfiled deadline into `not_required`.

`status` also flags what a case still lacks: a decision, the fix date, required fields of the next report to file, or a report filed late. Its table marks the next deadline with `▶` and shows times to the minute, in UTC then in local time; the JSON holds the exact times and the rule IDs.

The coordinating CSIRT is the one of the Member State recorded in `manufacturer.establishment` (`basis` and `member_state`, the outcome of the Article 14(7) choice, which cra-clock never makes). The bundled table has one CSIRT per EU Member State: the Member States and their websites come from ENISA's list of CSIRTs designated as coordinators, and the names from the CSIRTs Network member list; `csirt` shows both sources and the retrieval date, and never breaks a link, so that you can copy it. The reporting platform pre-fills the coordinator: `csirt` lets you check it before filing. Member States are ISO 3166-1 alpha-2 codes, so Greece is `GR`, not `EL`.

## Python library

The command line is a thin layer over a library. This example reads one of the example cases, from a clone of the repository:

```python
from datetime import UTC, datetime
from pathlib import Path

from cra_clock import build_draft, compute_status, load_case
from cra_clock.models import Report

folder = load_case(Path("docs/examples/2026-0002"))
now = datetime(2026, 12, 1, 9, tzinfo=UTC)

for deadline in compute_status(folder, now).deadlines:
    print(deadline.report, deadline.state, deadline.due_at)
# early_warning filed_late 2026-11-29 12:00:00+00:00
# notification due_soon 2026-12-01 12:00:00+00:00
# final_report waiting None

draft = build_draft(folder, Report.NOTIFICATION, now)
print(draft.missing)
# ['i32', 'i39']
```

The library never reads the clock: a function that depends on the current time takes it as `now`, a `datetime` with a timezone. `load_case` raises `CaseError` with every problem of the case at once. `open_case`, `record_event` and `find_csirt` cover the other commands.

## Data contract

JSON Schemas describe the case file (`case.yaml`), the event lines (`events.jsonl`), the report drafts and the status document: see [`schemas/`](https://github.com/samy-difallah/cra-clock/tree/main/schemas). Report fields follow version 1.7 of ENISA's Single Reporting Platform glossary.

## Roadmap

Each milestone ships as one release series.

- **v0.1** (released): case folders and events, deadlines and status, report drafts with validation, CSIRT lookup.
- **v0.2** (planned): evidence for an auditor, with a hash chain over the events, an exploitation check against CISA KEV and the EUVD exploited list (only when asked), and an audit export.
- **v0.3** (planned): copy-ready text laid out like the reporting platform's form, a draft of the user notice (Article 14(8)), several products per case.
- **v0.4** (planned): reminders by email or chat, and import of cases from CSV or JSON.
