# Contributing to cra-clock

Thanks for your interest in cra-clock. This guide covers the conventions every change follows. The design document, [docs/design.md](docs/design.md), is the reference for every decision: read it before proposing a feature.

## Issues

Report bugs and propose features through the [issue forms](https://github.com/samy-difallah/cra-clock/issues/new/choose). Issues are public: never paste a real case, reproduce the problem with made-up data. Security vulnerabilities are reported privately, as described in [SECURITY.md](SECURITY.md), never in a public issue.

## Scope

Work happens one roadmap milestone at a time: the current milestone is the first one in the design document that has no release yet. Features of later milestones are not accepted ahead of time. When the design document is silent or ambiguous, open an issue to discuss it before writing code.

## Setup

cra-clock uses pip and a virtual environment. `pyproject.toml` is the single source of truth for dependencies: there is no `requirements*.txt`, and none should be added.

```sh
python3 -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
pre-commit install --hook-type pre-commit --hook-type commit-msg
```

The `dev` extra aggregates `test`, `lint` and `release`; install one of them alone (`.[test]`, `.[lint]` or `.[release]`) for a narrower environment. The pre-commit hooks run the tools from the virtual environment, so activate it before committing.

## Checks

Run these before pushing; CI runs the same ones:

```sh
ruff check
ruff format --check
lint-imports
python scripts/generate_schemas.py --check
pytest
```

The pre-commit hooks mirror the CI `lint` job (`ruff check`, `ruff format --check`, `lint-imports`, the schema drift check) and validate commit messages. `pytest` is left to CI. When a check is added to the CI `lint` job, it is added to pre-commit in the same commit.

## Branches

`develop` is the default branch; `main` holds the latest stable release only. Both are protected: changes go through a pull request with the `lint` and `test` checks passing.

Branch names follow `^(feature|fix|hotfix|release|docs|chore|refactor|test|ci|build|perf|style)/[a-z0-9]+(?:[-.][a-z0-9]+)*$`, for example `feature/case-file` or `fix/final-report-deadline`. Branches are deleted automatically once merged.

Force pushes are blocked everywhere: do not rebase or amend commits that are already pushed, push new commits instead.

## Commits

Commit messages follow [Conventional Commits](https://www.conventionalcommits.org/): `^(feat|fix|docs|style|refactor|perf|test|build|ci|chore|revert)(\([a-z0-9._/-]+\))?!?: .{1,100}`. The `commit-msg` hook checks them locally.

Group commits by unit of meaning, not by file: neither one giant commit nor one commit per file.

## Pull requests

- **Title**: a Conventional Commits subject as well. It is not checked automatically, so get it right by hand: on merge into `develop` it becomes the commit subject that the changelog keeps.
- **Description**: follow the template exactly, without emojis. Under `## Changes`, one bullet per commit, in commit order, as `**type(scope)**` — what and why; release and hotfix pull requests list every commit they bring into `main`, each ending with its pull request reference (`— what and why (#51).`). Under `## Tests`, `**Files**:` with one sub-bullet per modified test file and what its cases cover (`- **Files**: none.` when no test changed), then the `pytest` result and the coverage (`97%`), each on its own line. Every list item ends with a period, except `**Files**:` when it introduces its sub-list; headings never do.
- **Merge method**: pull requests into `develop` are squashed: the title becomes the commit subject, which git-cliff turns into the changelog line, and GitHub fills the body with the list of the branch's commits. Release and hotfix branches are merged into `main` with a merge commit, and `main` is merged back into `develop` with a merge commit, never a squash.
- **Dependabot**: it opens a monthly `ci(deps)` pull request for GitHub Actions, left out of the changelog, and a `fix(deps)` pull request when a security advisory affects a dependency, which raises its minimum version in `pyproject.toml`. Its branch names and descriptions are its own: they are exempt from the conventions above, but its titles follow Conventional Commits.

## Code layout

- The package lives at the repository root as `cra_clock/` (no `src/`). Subpackages are created when a feature needs them, never in advance.
- Each subpackage re-exports its public symbols from its `__init__.py` via `__all__`. Code outside a subpackage imports from the subpackage (`from cra_clock.models import Case`), never from its submodules. `import-linter` enforces this: when you add a submodule with public exports, add it to the `forbidden_modules` of its subpackage's contract in `pyproject.toml`, in the same commit.
- The JSON Schemas in `schemas/` are generated from the Pydantic models and committed. After changing a model, run `python scripts/generate_schemas.py` and commit the result: CI fails when they drift.
- The library never prints; only the CLI writes to the terminal.
- Deadline periods, SRP limits, rule IDs, state and flag names are named constants, never inline literals.
- Output is deterministic: stable sort orders, RFC 3339 UTC timestamps, uppercase vulnerability IDs.
- Every `datetime` is timezone-aware and stored in UTC; a naive timestamp in input is rejected. Library code never reads the clock: it takes `now` as a parameter; only the CLI calls `datetime.now(UTC)`.
- Deadlines follow the design document: exact elapsed durations from the trigger, calendar months clamped to the month's last day and read in the EU local time that gives the earliest deadline, no rounding or weekend extension. Uncertainty never extends a deadline.
- Case files are validated strictly and read with `yaml.safe_load` only. Commands never rewrite `case.yaml`, and `events.jsonl` is only ever appended to.

## Code style

The ruff configuration in `pyproject.toml` is authoritative. Rules are never disabled to make code pass: the code changes instead.

- Line length is 79.
- Every module (test files and `conftest.py` included), class, function and method has a Google-style docstring.
- Every function and method is fully annotated, including `-> None`. Use built-in generics (`list[str]`) and `X | None`. `Any` is a last resort. Tests are exempt from annotations, not from docstrings.
- Comments explain why, not what. Commented-out code is never committed.
- `# pragma: no cover` is reserved for genuinely untestable infrastructure lines, not for reaching the coverage threshold.

## Tests

- `tests/` mirrors the package structure, without `__init__.py` files. A test directory gets its own `conftest.py` when it needs fixtures.
- `tests/examples/` is the exception: it runs `cra-clock status` and `cra-clock draft` end to end, offline and at a fixed `now`, on the example cases of `docs/examples/`. A known gap is a strict `xfail` test asserting the expected behavior, so its fix makes the test pass and the marker must then be removed.
- Coverage must stay at or above 80%.
- Tests never hit the network and never depend on the current date: library functions take `now` as a parameter, and tests pass fixed times.
- Every deadline and state boundary is tested at its edges: one second before, exactly at, and one second after. Calendar months are tested on 31 January, 29 February and the last day of a 30-day month.
- Case folders used as fixtures are small committed files in a `fixtures/` directory beside the tests that use them; tests that write cases use `tmp_path`.

## Documentation

Markdown files use one line per paragraph or list item (no hard wrapping), exactly one blank line between blocks and sentence-case headings. Text after a `**Label**:` continues in lowercase unless it starts with a proper noun.

Other projects are not mentioned as consumers of cra-clock in public documentation.

Links in `README.md` are absolute URLs to the `main` branch, because the README is also the PyPI project page. The README describes the code of its branch: a feature merged into `develop` is documented in the same pull request, and reaches `main` and the PyPI page only with the release that ships it. The README roadmap may announce later milestones as planned. A change that users can see updates the README in the same pull request.

The terminal images of the README, in `docs/assets/terminal/`, are generated by `python scripts/generate_images.py`, which runs the real commands at fixed times, `status` and `draft` on the example cases. Run it again when the output of one of these commands changes, and never edit the images by hand.

## Regulatory content

cra-clock records the decisions people make; it never decides whether a case must be reported, and it is not legal advice. Deadlines, CSIRT rules and report fields come from the official sources listed in the design document, never from memory: a change to them cites its source in the pull request and next to the code.

Report fields follow one version of ENISA's SRP glossary, named by `SRP_GLOSSARY_VERSION`. When a new version is published, one pull request updates the field reference of the design document, the models, the constant and the tests together; single fields are never patched on their own.

## Releases

Versions follow SemVer. Until 1.0, `fix` bumps the patch version, while `feat` and breaking changes bump the minor one. A roadmap milestone `v0.N` is the `0.N.x` release series. `CHANGELOG.md` is generated by git-cliff from the commit history.

Maintainers release as follows:

1. Create `release/X.Y.Z` from `develop` (for a hotfix: `hotfix/<name>` from `main`).
2. Set `version` in `pyproject.toml` to `git cliff --bumped-version` (without the `v`), run `git cliff --unreleased --tag vX.Y.Z --prepend CHANGELOG.md` and review the new section. Commit both as `chore(release): prepare X.Y.Z`.
3. Push the branch: a `X.Y.Z.devN` rehearsal is published to TestPyPI. Install it in a clean virtual environment (`pip install --index-url https://test.pypi.org/simple/ --extra-index-url https://pypi.org/simple/ cra-clock==X.Y.Z.devN`, with the version the workflow published; `--pre` would also pull pre-releases of the dependencies) and run `cra-clock` on a sample case.
4. Open the pull request from `release/X.Y.Z` into `main` and merge it with a merge commit. Make sure the changelog date is the release day.
5. Tag the merge commit on `main` (`git tag -a vX.Y.Z -m vX.Y.Z`) and push the tag: PyPI publishing and the GitHub release follow. Release tags cannot be moved or deleted.
6. Open a pull request from `main` into `develop` and merge it with a merge commit. If it conflicts, resolve it on a temporary branch created from `main` (`git merge develop`, fix, pull request into `develop` with a merge commit), never by committing to `main`.
