# `workmain/utils/cost_display.py` to `workmain/cli/` — Design Study

**Status:** Shipped

**Kind:** Design study

**Author:** Spanner

**Date:** 20261128

**Read at:** `4d0a22758ea205fd1795260fce3a2ad4a97a9638` (`origin/main`, equal in content to `origin/dev`)

**Originating item:** Issue #260

---

## 1. Purpose

Issue #260 moves `workmain/utils/cost_display.py` into `workmain/cli/` and changes nothing else. This study records what the move touches, which module in `workmain/cli/` is its home, and what the issue's acceptance criteria can and cannot see once the module is there. The read is read-only (`docs/standards/1-workflow.md` §1.1 Recon). The branch is `chore/issue-260-cost-display-to-cli`, on the direct path, by Ray's choice of 20261128 under the `docs/standards/2-git.md` §2.2 behaviour-neutral exception.

## 2. Scope of the read

- **Source:** `workmain/utils/cost_display.py` end to end. `workmain/cli/output.py` header and top-level names. The import blocks and call sites in `workmain/cli/commands/meetings.py`, `notes.py`, `providers.py` and `reports.py`. `answer_tokens` in `workmain/database/repositories/ai_costs_repo.py`.
- **Tests:** `tests/test_cost_display.py` imports, patches and every `cost_display.` reference.
- **References:** `git grep -n 'cost_display'` over the whole repository.
- **Checks:** `automation/architecture_check.py` (run, and its layer, ownership and section 3 matching read), `.github/workflows/tests.yml` run steps. `automation/session_param_check.py` header (session parameters; the move adds none). `automation/style_check.py` governs the markdown this work edits and was not otherwise read.
- **Issues by file** (`docs/standards/1-workflow.md` §1.3, Recon finds parked work by file): the search was run for each of the seven files the work changes.
- **Branches:** `git branch -a`, and the diff of the one other local feature branch.
- **Suite at Read at:** `pytest`: `1880 passed, 1 xfailed, 3 xpassed`.
- **Left out:** the body of each command that renders a cost view, beyond its import and call lines. The move does not change them.

## 3. Findings

| # | Finding | Evidence |
| --- | --- | --- |
| F1 | The module is 128 lines. Its public names are `NO_COUNT`, `format_count`, `format_cost`, `format_refused`, `format_provider_name`, `format_thinking`, `totals_fields`, `BY_PROVIDER`, `BY_TYPE`, `detail_view`, `format_token_line`, `format_call_tokens` and `sum_rows`. It imports `CollectionView`, `Column`, `Field` from `workmain.cli.output`, and `answer_tokens` from `workmain.database.repositories.ai_costs_repo`. | `workmain/utils/cost_display.py:9-10` |
| F2 | The issue names four import sites and the test. That is the complete set: `git grep -n 'cost_display'` finds no other importer in `workmain/`, `tests/`, `automation/` or `scripts/`, and no `patch()` target string naming the module. | `workmain/cli/commands/meetings.py:32` (`BY_PROVIDER`, `detail_view`, `format_token_line`, `sum_rows`, `totals_fields`); `notes.py:38` (`BY_PROVIDER`, `detail_view`, `totals_fields`); `providers.py:48` (`BY_PROVIDER`, `BY_TYPE`, `format_call_tokens`, `totals_fields`); `reports.py:44` (`detail_view`, `format_call_tokens`, `totals_fields`); `tests/test_cost_display.py:32` `from workmain.utils import cost_display` |
| F3 | The test reaches `answer_tokens` through the module's namespace, not from the repository: `cost_display.answer_tokens(202, 196)`. It keeps working after the move, because the moved module still imports the name. | `tests/test_cost_display.py:63`, `:66` |
| F4 | The other live references are `docs/ARCHITECTURE.md` section 2 line 103 and the section 3 entry "Code in `workmain/utils/` that a layer owns — #260, #211 and #159". `CHANGELOG.md` lines 29, 156, 345, 352 and 366 and 28 files in `docs/archive/` are records, and stay as written (`docs/standards/1-workflow.md` §1.5, Rules). | `docs/ARCHITECTURE.md:103`, `:136` |
| F5 | The architecture check passes today with `New findings: 0`. The #260 entry holds 6 findings, two of them this module's: `cost_display.py:9 — Shared imports Surfaces (upward): workmain/cli/output.py` and `cost_display.py:10 — Shared imports Data (upward): workmain/database/repositories/ai_costs_repo.py`. The other four are `ai_arguments.py` (#211) and `ics_parser.py` (#159). `Unconverted commands — #198` holds 30. | `python3 automation/architecture_check.py` at Read at |
| F6 | **The issue's second criterion cannot see the move go wrong.** The `Unconverted commands — #198` entry covers all of `workmain/cli/`, and the check files any finding under a path an entry covers as that entry (`automation/architecture_check.py` `main`, the `entry = next(...)` loop). Once the module sits in `workmain/cli/`, both of its possible findings land under #198: a missing section 2 owner (`check_ownership`; no section 2 pattern matches `workmain/cli/cost_display.py` today), and line 10's repository import as "a surface reaches data directly" (`check_layers`). `New findings: 0` therefore prints whether or not the map gives the module an owner. Simulated in the scratchpad by renaming the module's key in `modules()` output: with the map unchanged, 0 new and #198 at 32 (both findings); with Option A's map edits, 0 new and #198 at 31 (line 10 only), and the #260-free entry at 4. | `automation/architecture_check.py` `check_ownership`, `check_layers`, `main`; `docs/ARCHITECTURE.md:136` (#198 entry, "the check cannot see a converted command fall back to reading the database directly") |
| F7 | Line 10's import is a surface importing a repository module. It is a pure function (`answer_tokens`, completion less thinking), and the same rule is used by `ai_costs_repo._add_to_bucket` and `ai_cost_service`. The CLI uses it in `format_call_tokens` (providers, reports) and `sum_rows` (the `meetings condense` command, which itself reads `get_ai_cost_repository(session).get_by_ids`). Removing the import means the application layer hands the CLI answer counts, which is the conversions' work (#208, #211, #212), not a move. | `workmain/database/repositories/ai_costs_repo.py:219`; `workmain/services/ai_cost_service.py:188`; `workmain/utils/cost_display.py:111`, `:124`; `workmain/cli/commands/meetings.py:870-871` |
| F8 | `workmain/cli/output.py` is the generic renderer: its docstring scopes it to `CollectionView`, `RecordView`, `ReportView`, `Renderer` and `WorkmAInGroup`, and none of its top-level names is domain-specific. Each converted group declares its own views in `workmain/cli/commands/<group>.py` (views are built in `clockify.py`, `calendar.py`, `clients.py`, `tasks.py`, `meetings.py`, `reports.py`, `notes.py`, `providers.py`). The cost views are the one set four groups share. | `workmain/cli/output.py:1-21`, `:42-445`; `grep -ln 'CollectionView(\|RecordView(\|ReportView(' workmain/cli/commands/*.py` |
| F9 | `NO_COUNT = "—"` repeats `workmain/cli/output.py` `NO_VALUE = "—"`. Outside this issue: a move changes nothing. Ray, 20261130: noted in #208 as an existing defect that conversion fixes when it touches the cost views, edited into #208's body at #260 close-out. | `workmain/utils/cost_display.py:12`; `workmain/cli/output.py:43` |
| F10 | **Behaviour-neutral proof** (`docs/standards/2-git.md` §2.2): the precedent is `docs/archive/specs/NOTIFICATION_CONFIG_AND_POSTGRES_VERSION_TEXT_SPEC.md` DR2, a throwaway scratchpad script comparing `ast.dump` of each file at `main` and at the branch tip, with its command and output in the results artifact. Here it compares the moved module with the original as-is, and each of the five importing files with its `ImportFrom` module rewritten from the old dotted path to the new one. Nothing else may differ. | `docs/archive/specs/NOTIFICATION_CONFIG_AND_POSTGRES_VERSION_TEXT_SPEC.md` DR2 |
| F11 | Open issues the file search returns. Each conversion that touches a call site changes only its own command bodies: #208 (meetings, and the test), #209 (notes), #211 (providers), #212 (reports), #280 (cost-report reads, and the test). Others: #139, #141, #142, #73, #228, #132, #147, #230 (`meetings.py`/`notes.py`/`providers.py`, behaviour unrelated to the import line); `docs/ARCHITECTURE.md` returns every issue with a section 3 entry or a map mention. One is `parked`: #300 (Q3). | `gh issue list --search "\"<path>\" in:body"`, per file, at Read at |
| F12 | No other branch touches these files. `feature/issue-121-provider-capability-check` changes only `docs/dev/design/DESIGN_PROVIDER_CAPABILITY_CHECK.md`. The chore branch merges to `main` and `dev`; a conversion branch cut later starts from the new path. | `git diff --stat` of that branch from its merge base with `origin/dev` |

## 4. Governing rules and options

**Governing rules.**

- `docs/ARCHITECTURE.md` section 1: a layer's own shared helper lives in that layer; `workmain/utils/` holds only what no layer owns.
- `docs/ARCHITECTURE.md` opening, and `CLAUDE.md` § Critical Rules, Find the owner first: a module goes to an existing owner, or Ray approves a new one. The map changes only by Ray's decision.
- `docs/ARCHITECTURE.md` section 2: `workmain/cli/output.py` owns "every terminal rendering: views, `Renderer`, and the group-level error wiring"; `workmain/cli/commands/<group>.py` is "one Click group each".
- `docs/standards/1-workflow.md` §1.2: a criterion's check must be able to produce the answer it states.
- `docs/standards/2-git.md` §2.2: `chore/*` on `workmain/**` and `tests/**` needs a stated mechanical proof.

### Option A — new module `workmain/cli/cost_display.py`, with its own section 2 line

- **Approach:** `git mv` the file unchanged. Section 2 moves its line from Shared to Surfaces, as `workmain/cli/cost_display.py` — CLI views and formatters for AI cost figures, shared by the cost commands. Section 3's entry drops #260 and its `cost_display.py` sentence and path.
- **Pros:** The move is a rename and five import lines, so the AST proof is exact. It follows how `params.py` sits beside `output.py`: a CLI helper several groups share gets its own module. `output.py` stays domain-free (F8).
- **Cons:** Adds a section 2 line, which is a map change Ray approves.

### Option B — fold the contents into `workmain/cli/output.py`

- **Approach:** append the module's names to `output.py` and repoint the importers there.
- **Pros:** No new section 2 line; `output.py`'s line already says "views".
- **Cons:** Puts AI-cost formatting into the generic renderer, against its own docstring and the per-group pattern (F8). The AST proof is no longer a rename: two files merge, so a reviewer checks the merge by hand. It also brings `output.py` its first repository import (F7), which hides under #198 (F6).

Defeated, and not offered: moving the views into one command group, because four groups import them (F2); and removing the `answer_tokens` import in this issue, because it needs the application layer to return answer counts (F7), which is beyond "nothing else changes".

**Recommendation:** Option A. It keeps the move a move, keeps `output.py` generic, and is the only option whose behaviour-neutral proof is mechanical.

**Applied by rule, not open:**

- **The second criterion's check is strengthened** (F6; `docs/standards/1-workflow.md` §1.2). `New findings: 0` alone cannot show that the module has an owner. The main check is by path: `workmain/cli/cost_display.py` has one finding, the line-10 repository import under #198, and no "no owner in map section 2" finding. The counts are stated relative to the branch base, #198 one more and the `workmain/utils/` entry two fewer, so a conversion landing first does not cause a false failure (Ray, 20261130, Q2). The spec restates the criterion in its §5, and the issue body is edited at close-out.
- **The behaviour-neutral proof** is F10's AST comparison, kept in the scratchpad, with its command and output in the results artifact.

## 5. Open questions

| Q | Question | Answer |
| --- | --- | --- |
| Q1 | Where in `workmain/cli/` does the module go? This is a real choice, because `docs/ARCHITECTURE.md` section 2 gives no CLI module the cost views today, and picking the wrong home either mixes domain code into the generic renderer or adds a map line Ray has not approved. Option A (new `workmain/cli/cost_display.py` with its own section 2 line, recommended) or Option B (fold into `workmain/cli/output.py`). | Q1 answered 20261130: Option A. `workmain/cli/cost_display.py`, moved unchanged by `git mv`. Section 2 line under Surfaces, describing only the part that stays after the conversions: `workmain/cli/cost_display.py` — views and formatters for AI cost figures, shared by the cost commands. No new general rule: section 1's "a layer's own shared types live in that layer" covers it, as it covers `params.py`. The module's docstring is not edited: it is part of the AST, so an edit breaks the exact proof, and its "the answer rule lives in the repository module" stays true until the conversions. |
| Q2 | The moved module keeps importing `answer_tokens` from `workmain/database/repositories/ai_costs_repo.py` (F7). Once it is in `workmain/cli/`, that import is "a surface reaches data directly", filed under #198 (F6). Is that acceptable for this issue? The only option that survives is to accept it: removing it needs the service to return answer counts, which is conversion work (#208, #211, #212). If #198 closes with the import still there, the check reports it as a new finding, so it is not lost. | Q2 answered 20261130: accepted for this issue. The import is temporary code, not part of what the module is for, and the conversions remove it: `sum_rows` goes with #208, once the service returns condense's cost totals; `format_call_tokens` goes with #211 and #212, once the service returns answer counts and the commands call `format_token_line` directly; the import goes with the last caller of `answer_tokens` in the module. The conversion criteria in #198, #208, #211 and #212 search only `workmain/cli/commands/<group>.py`, so #208, #211 and #212 each gain a criterion covering `workmain/cli/cost_display.py`, edited into their bodies at #260 close-out. The second criterion of #260 is checked by path, with counts relative to the branch base. |
| Q3 | Parked #300 (comma-delimited option splitting, eight copies; four of them in `workmain/cli/commands/notes.py`, which this work touches at line 38 only): fold it in, or leave it parked? Leaving it parked is the only valid option: folding it changes how `--tags` input is parsed, which breaks the behaviour-neutral condition that puts this work on `chore/*`. | Q3 answered 20261130: #300 stays parked. |

## 6. Disposition

- Promoted to: `../specs/COST_DISPLAY_TO_CLI_SPEC.md`, and the `docs/ARCHITECTURE.md` section 2 and 3 edits it made
- Superseded by: n/a
