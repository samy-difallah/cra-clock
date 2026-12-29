# Security policy

## Supported versions

Only the latest release receives security fixes.

## Reporting a vulnerability

Report vulnerabilities privately through GitHub: on the repository, open **Security**, then **Report a vulnerability**. Do not open a public issue.

Include the affected version, the steps to reproduce and the impact you observed. cra-clock is maintained on a best-effort basis: expect an acknowledgement within a week. Fixes are released as a patch version and disclosed through a GitHub security advisory, crediting the reporter unless they prefer otherwise.

## Scope

cra-clock stores case files, report drafts and an evidence log on the local disk. Issues of interest include cra-clock itself losing or altering recorded events, wrong deadline computations, unsafe parsing of case files, and data leaving the machine without the user asking.

cra-clock cannot tell yet whether the evidence log was edited by hand: `validate` checks that the log follows the format and the rules of the timeline, not that nobody changed it. Anyone who can write to a case folder can rewrite its history, so this is a known limit, not a vulnerability to report. A hash chain over the events is planned for v0.2; until then, keep case folders in git to have a separate record of every change.
