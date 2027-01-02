# cra-clock

cra-clock: open-source case management for EU Cyber Resilience Act (CRA) Article 14 reporting, as a Python library first with a thin CLI on top. A case starts when the manufacturer becomes aware of an actively exploited vulnerability or a severe incident; cra-clock computes every deadline, builds and validates the report drafts, finds the coordinating CSIRT and keeps the proof that each step happened on time.

The design (data contract, SRP field reference, deadline rules, roadmap) is the reference for every decision:

@docs/design.md

## Scope

- Work only on the current milestone: the first roadmap milestone in `docs/design.md` that has no release yet (compare with `version` in `pyproject.toml` and `CHANGELOG.md`). Do not start features of later milestones.
- When the design doc is silent or ambiguous, ask instead of guessing. Items marked **Provisional** may be implemented as written but must stay easy to change.
- cra-clock records decisions; it never decides. No code, message or document states that a case must or need not be reported.
- Regulatory facts (deadlines, CSIRT rules, SRP fields) come from the sources in §11 of the design doc, never from memory: check them against the official text before writing code that depends on them, and keep the source URL in a comment next to that code.
- The SRP field reference (§3 of the design doc) follows one glossary version, `SRP_GLOSSARY_VERSION`. When ENISA publishes a new one, never patch a single field: update the table, the models, the constant and the tests in one pull request.
- Feed endpoints and formats change (v0.2): check them against the official documentation before writing a client, and keep the URL used in the code.

## Environment

- Package manager: pip + venv.
- No `requirements*.txt` — `pyproject.toml` is the single source of truth for dependencies. Never add a parallel requirements file.
- Setup: `python3 -m venv .venv && . .venv/bin/activate`
- Install: `pip install -e ".[dev]"` (aggregates `test` + `lint` + `release` groups; use `.[test]`, `.[lint]` or `.[release]` alone for a narrower install).
- Runtime stack: Pydantic v2 (single source of truth for the data contract), PyYAML (case files, safe loader only), Typer (CLI), Rich (tables), tzdata (time zones where the system has none). Test stack: pytest, pytest-cov.
- Add a dependency only when the feature that needs it is implemented (httpx and platformdirs arrive with the v0.2 exploitation check), in the same commit.

## Layout

- Flat layout, no `src/`: the package lives directly at the repo root as `cra_clock/`.
- Expected subpackages: `models/` (contract: case, events, drafts, status), `case/` (case folders, case file, events), `clock/` (deadline rules, states, flags, sort order; §4 of the design), `reports/` (drafts and the SRP field mapping), `csirt/` (§6, with its bundled data), `cli/`; from v0.2, `evidence/` (§7) and `feeds/` (§8). The library entry points of §5 are re-exported by `cra_clock`. Create subpackages progressively, as each feature is implemented — do not pre-create empty subpackages or empty test directories/files.
- `tests/` mirrors the package structure. No `__init__.py` in `tests/` or its subdirectories. Each test directory has its own `conftest.py` when it needs fixtures.
- Exception: `tests/examples/` runs `cra-clock status` and `cra-clock draft` end to end, offline and at a fixed `now`, on the example cases of `docs/examples/`. Known gaps are strict `xfail` tests asserting the expected behavior; a fix removes its marker.
- Each subpackage's `__init__.py` re-exports its public symbols via `__all__`. Code outside that subpackage imports from the subpackage itself (`from cra_clock.models import Case`), never by reaching into the submodule directly (`from cra_clock.models.case import Case`). Cross-imports within the same subpackage may use the direct submodule path.
- This convention is enforced by `import-linter` (`[tool.importlinter]` in pyproject.toml, run via `lint-imports`): one `forbidden` contract per subpackage bars every *other* subpackage (and `tests/`) from importing its submodules directly. Whenever a new subpackage or a new submodule with public exports is created, add or extend its contract in the same commit — otherwise the rule silently does not cover it.
- JSON Schemas generated from the Pydantic models (case file, event line, Report draft, Status; §5 of the design) live in `schemas/` and are committed; CI fails if they drift from the models. Regenerate them with `python scripts/generate_schemas.py`. The script and its drift check arrive with the first models: in that commit, add `python scripts/generate_schemas.py --check` to the CI `lint` job and to pre-commit.
- Bundled reference data (the CSIRT table, §6 of the design) lives in the package as a data file, with its source URL and retrieval date inside the file.

## Code style

Config lives in `pyproject.toml`. Rules are never disabled to make code pass; the code changes instead.

- Line length: 79 (PEP 8, not Black's 88).
- Docstrings: Google convention, required on every module (including test files and `conftest.py`) and every function/class/method.
- Blank line after a module docstring, before the first import/statement.
- No blank line after a function/method docstring (`D202`, enforced, not disabled).
- `# pragma: no cover` is for genuinely non-testable infrastructure lines only (e.g. reading package version via `importlib.metadata`) — not a shortcut to dodge the coverage threshold.
- The library never prints; only `cli/` writes to the terminal.
- Deadline periods, SRP limits, rule IDs, state and flag names are named constants, never inline literals.
- Determinism: stable sort orders, RFC 3339 UTC timestamps, uppercase vulnerability IDs.

## Time

- Every `datetime` is timezone-aware (ruff `DTZ` enforces it) and stored in UTC. A naive timestamp in input is rejected, never assumed to be UTC.
- Library functions never read the clock: anything that depends on the current time takes `now: datetime` as a parameter. Only the CLI calls `datetime.now(UTC)`. Tests pass fixed times; no time-freezing library is needed.
- Deadlines follow §4 of the design: exact elapsed durations from the trigger, calendar months clamped to the month's last day and read in the EU local time that gives the earliest deadline, no rounding or weekend extension. Uncertainty never extends a deadline.
- A deadline whose trigger is not recorded is `waiting`, never computed from an assumed date.
- Test every deadline and every state boundary at its edges: one second before, exactly at, and one second after. Calendar months are tested on 31 January, 29 February and the last day of a 30-day month.

## Security

- Case files are evidence: validate them strictly (unknown fields and values over SRP limits are errors, never ignored or truncated) and read YAML with `yaml.safe_load` only.
- Commands never rewrite `case.yaml`; `events.jsonl` is only ever appended to, one complete line per write, flushed and synced. Every other file is written to a temporary file in the same directory, then renamed.
- Nothing leaves the machine unless the user asks; v0.1 has no network access at all.
- Ruff's `S` (bandit) rules apply everywhere except `assert` in tests.

## Type hints

Enforced by ruff `ANN` rules — never disabled to make code pass.

- Every function, method, and `__init__` must have full annotations: every parameter and the return type, including `-> None` where nothing is returned.
- Use built-in generics (`list[str]`, `dict[str, int]`), not `List`/`Dict` from `typing` (PEP 585).
- Use `X | None`, not `Optional[X]` (PEP 604).
- Pydantic model fields are typed directly on the class body; do not re-annotate them in a custom `__init__`.
- `Any` is a last resort, not a convenience — prefer a precise type, a `TypeVar`, or a `Protocol`.
- Exception: `tests/**` is exempt from `ANN` (`per-file-ignores` in `pyproject.toml`). Docstrings are still required there.

## Comments

- Comments explain why a choice was made, not what the code does.
- No commented-out code committed, ever — delete it, Git keeps the history.
- Skip comments that restate the obvious.

## Tests

- `pytest`, with `--import-mode=importlib`.
- Coverage via `pytest-cov`, threshold `fail_under = 80` in `pyproject.toml`.
- Run: `pytest` (all config comes from `pyproject.toml`, no flags needed).
- Tests never hit the network and never depend on the current date. Case folders used as fixtures are small committed files in a `fixtures/` directory beside the tests that use them; tests that write cases use `tmp_path`.

## Commits and branches

- Conventional Commits for commit messages and pull request titles: `^(feat|fix|docs|style|refactor|perf|test|build|ci|chore|revert)(\([a-z0-9._/-]+\))?!?: .{1,100}`. Commit messages are checked locally by the pre-commit `commit-msg` hook; PR titles are not checked automatically, so get them right by hand.
- Branch names: `^(feature|fix|hotfix|release|docs|chore|refactor|test|ci|build|perf|style)/[a-z0-9]+(?:[-.][a-z0-9]+)*$`
- Group commits by unit of meaning, not by file — never one giant commit, never one commit per file.
- `develop` is the default branch; `main` holds the latest stable release only. Both are protected by repository rulesets: PR required, no direct or force push, no deletion, `lint` and `test` checks required.
- All other branches are ephemeral: force pushes are blocked everywhere (no `push --force` after a rebase or an amend), and head branches are deleted automatically once their PR is merged.
- Merge methods (rebase merging is disabled):
  - ephemeral branch → `develop`: **squash**. The PR title becomes the commit subject, which git-cliff turns into the changelog line; GitHub fills the body with the list of the branch's commits.
  - `release/X.Y.Z` or `hotfix/<name>` → `main`: **merge commit** (the only method the `main` ruleset allows).
  - `main` → `develop` (merge back): **merge commit**. The `develop` ruleset allows both squash and merge, so choosing the right one here is a convention.
- Pull requests: the description follows `.github/PULL_REQUEST_TEMPLATE.md` exactly, no emojis. `## Changes`: one bullet per commit, in commit order, as `**type(scope)**` — what and why (release and hotfix PRs: every commit they bring into `main`, each ending with its PR reference, e.g. `— what and why (#51).`). `## Tests`: `**Files**:` with one sub-bullet per modified test file (`- **Files**: none.` when none), then `**pytest**:` (the result) and `**Coverage**:` (e.g. `97%`), each on its own line. Every list item ends with a period, except `**Files**:` when it introduces its sub-list; headings never do.
- Dependabot (`.github/dependabot.yml`): monthly grouped `ci(deps)` PRs for GitHub Actions, skipped by git-cliff; pip gets security updates only (`fix(deps)`, raising a minimum in `pyproject.toml`), never version updates, since users' installs pick the versions. Its branch names and PR descriptions are exempt from the conventions above.
- `CONTRIBUTING.md` is the contributor-facing version of these rules: when a convention here changes, update it in the same commit.

## Pre-commit

- `.pre-commit-config.yaml` mirrors the CI `lint` job: `ruff check`, `ruff format --check`, `lint-imports`, `python scripts/generate_schemas.py --check`, plus a `commit-msg` hook validating Conventional Commits. `pytest` stays out of it (CI runs it).
- `pre-commit` belongs to the `lint` dependency group. Install the hooks with `pre-commit install --hook-type pre-commit --hook-type commit-msg`.
- When a check is added to the CI `lint` job, add it to pre-commit in the same commit.

## Documentation

- Markdown files: no hard-wrapped lines (one paragraph or list item per line), exactly one blank line between blocks, headings in sentence case, and text after a `**Label**:` continues in lowercase unless it starts with a proper noun.
- Links in `README.md` are absolute URLs to the `main` branch (`blob/main/` for files, `tree/main/` for directories, `raw.githubusercontent.com/.../main/` for images): it is also the PyPI project page.
- The terminal images of the README, in `docs/assets/terminal/`, are generated by `python scripts/generate_images.py`, which runs the real commands at fixed times, `status` and `draft` on the example cases. Run it again when the output of one of these commands changes, and never edit the images by hand.
- The README describes the code of its branch: a feature merged into `develop` is documented in the same pull request, and reaches `main` and the PyPI page only with the release that ships it. The roadmap section of the README may announce later milestones as planned.
- Do not mention other projects as consumers of cra-clock in public documentation.
- The README, `status` and `draft` state that cra-clock is not legal advice.
- A change that users can see updates `README.md` (and, once it exists, the documentation site) in the same pull request.

## CI

`.github/workflows/ci.yml` runs on `push`/`pull_request` to `main`/`develop` only: a `lint` job (`ruff check` + `ruff format --check` + `lint-imports` + `python scripts/generate_schemas.py --check`) on Python 3.12 and a `test-matrix` job (`pytest`) on Python 3.12, 3.13 and 3.14, summed up by a `test` job. Each installs only its own dependency group (`.[lint]` or `.[test]`), not `.[dev]`.

The rulesets require the `lint` and `test` checks by name: never rename these jobs.

`.github/workflows/publish.yml` publishes through PyPI trusted publishing (OIDC, no token): a push to `release/**` publishes a `X.Y.Z.devN` rehearsal to TestPyPI (environment `testpypi`); a `vX.Y.Z` tag checks it matches `pyproject.toml`, publishes to PyPI (environment `pypi`) and creates the GitHub release with the version's `CHANGELOG.md` section as notes.

## Releases

Versions follow SemVer `X.Y.Z`, configured in `[tool.git-cliff.bump]` with `features_always_bump_minor = true` and `breaking_always_bump_major = false`: until 1.0, `fix` bumps the patch version, while `feat` and breaking changes bump the minor one. A roadmap milestone `v0.N` is the `0.N.x` release series, so the features of one milestone ship together in one release. The version is hardcoded in `pyproject.toml` (`0.0.0` until the first release); `CHANGELOG.md` is generated by git-cliff (`[tool.git-cliff]` in `pyproject.toml`) and created by the first release.

1. Create `release/X.Y.Z` from `develop` (hotfix: `hotfix/<name>` from `main`).
2. Set `version` in `pyproject.toml` to `git cliff --bumped-version` (without the `v`), then run `git cliff --unreleased --tag vX.Y.Z --prepend CHANGELOG.md` and review the new section. Commit both together as `chore(release): prepare X.Y.Z`.
3. Push the branch: the TestPyPI rehearsal runs. Install it in a clean venv (`pip install --index-url https://test.pypi.org/simple/ --extra-index-url https://pypi.org/simple/ cra-clock==X.Y.Z.devN`, with the version the workflow published; `--pre` would also pull pre-releases of the dependencies) and run `cra-clock` on a sample case.
4. Open the PR from `release/X.Y.Z` into `main` and merge it with a merge commit. Make sure the changelog date is the release day.
5. Tag the merge commit on `main` (`git tag -a vX.Y.Z -m vX.Y.Z`) and push the tag: PyPI publishing and the GitHub release follow. Release tags `v*` cannot be moved or deleted.
6. Open a PR from `main` into `develop` and merge it with a merge commit, never a squash: git-cliff only sees tags that are ancestors of the current branch. If it conflicts, resolve on a temporary branch created from `main` (`git merge develop`, fix, PR into `develop` with a merge commit), never by committing to `main`.

## Working with Claude Code

- Plan first (plan mode), then implement in small steps; run `ruff check`, `ruff format --check`, `lint-imports` and `pytest` after each step.
- Use available skills when their description matches the task; do not ask before using one.
