# `workmain/utils/cost_display.py` to `workmain/cli/` — Spec

**Status:** Approved

**Author:** Spanner

**Date:** 20261130

**Read at:** `480e67b`

**Branch:** `chore/issue-260-cost-display-to-cli` (base: `main`, merges to `main` and `dev`; `docs/standards/2-git.md` §2.1, §2.2)

**Target release:** none — `chore/*` carries no version bump, no `CHANGELOG.md` entry, no tag and no Release (`docs/standards/2-git.md` §2.2)

**Originating item:** Issue #260

**Design study:** `../design/DESIGN_COST_DISPLAY_TO_CLI.md`

---

## Decision Log

| Date | Source | Decision or finding | Resolution |
| --- | --- | --- | --- |
| 20261128 | Ray | Branch type `chore/*`, direct path, under the `docs/standards/2-git.md` §2.2 exception for a change to `workmain/**` and `tests/**` mechanically proven behaviour-neutral. | Accepted. DR5 states the proof method. |
| 20261130 | Ray | Study Q1: the module's home. Option A: `workmain/cli/cost_display.py`, moved unchanged by `git mv`, with a section 2 line under Surfaces describing only the part that stays after the conversions. No new general rule: section 1's "a layer's own shared types live in that layer" covers it, as it covers `params.py`. The module's docstring is not edited: it is part of the AST, so an edit breaks the exact proof, and its "the answer rule lives in the repository module" stays true until the conversions. | Accepted. DR1, DR4, Steps 1 and 2. |
| 20261130 | Ray | Study Q2: the moved module's import of `answer_tokens` from `workmain/database/repositories/ai_costs_repo.py` stays for this issue. It is temporary: `sum_rows` goes with #208, `format_call_tokens` with #211 and #212, and the import with the last caller of `answer_tokens` in the module. The conversion criteria search only `workmain/cli/commands/<group>.py`, so #208, #211 and #212 each gain the criterion in § Issue edits at close-out. | Accepted. DR3, § Issue edits at close-out. |
| 20261130 | Ray | Issue AC2's check is by path: `workmain/cli/cost_display.py` has one architecture-check finding, the line-10 import under #198, and no "no owner in map section 2" finding. Counts are stated relative to the branch base (#198 +1, the `workmain/utils/` entry −2), so a conversion landing first does not cause a false failure (study F6). | Accepted. AC2.2, AC2.3. The issue body is edited at close-out (`docs/standards/1-workflow.md` §1.2). |
| 20261130 | Spanner | Issue AC1's check, `git grep -n 'utils.cost_display\|utils import cost_display'` over the whole repository, matches the records that name the old path: `CHANGELOG.md` (lines 345, 352, 366), `docs/archive/`, the design study and this spec. They stay as written (`docs/standards/1-workflow.md` §1.5). The property is that no Python file imports the module from `workmain.utils`, so the check is narrowed to `*.py` and to the dotted forms. | AC1.1. The issue body is edited at close-out (`docs/standards/1-workflow.md` §1.2). |
| 20261130 | Ray | The criterion #208, #211 and #212 gain also moves the tests of `answer_tokens`. Its only tests, `tests/test_cost_display.py:63` and `:66`, reach it through the module, so deleting the module's import would delete or break them. | Accepted. § Issue edits at close-out. |
| 20261130 | Ray | Study Q3: #300 stays parked. | Out of scope (§1). |
| 20261130 | Ray | `NO_COUNT` in the module repeats `workmain/cli/output.py` `NO_VALUE` (study F9). It is noted in #208 as an existing defect that conversion fixes when it touches the cost views. | § Issue edits at close-out. |
| 20261130 | Caliper (post-implementation) | No findings. | n/a |

---

## 1. Scope

**In scope:**

- `workmain/utils/cost_display.py`, renamed to `workmain/cli/cost_display.py` with its content unchanged.
- The one import statement of the module in each of `workmain/cli/commands/meetings.py`, `workmain/cli/commands/notes.py`, `workmain/cli/commands/providers.py`, `workmain/cli/commands/reports.py` and `tests/test_cost_display.py`.
- `docs/ARCHITECTURE.md` section 2 (one line removed from Shared, one added to Surfaces) and section 3 (the `workmain/utils/` entry drops #260 and the module).
- The results artifact.
- The issue-body edits § Issue edits at close-out lists, to #260, #208, #211 and #212.

**Out of scope:**

- Any change to the module's content, its docstring included (Decision Log, Q1).
- The `answer_tokens` import, `sum_rows` and `format_call_tokens`: they stay until #208, #211 and #212 remove them (Decision Log, Q2).
- `NO_COUNT` duplicating `NO_VALUE` (Decision Log; #208).
- #300, comma-option splitting in `workmain/cli/commands/notes.py` (Decision Log, Q3).
- Every other line of the four command modules and the test, including the command conversions #208, #209, #211 and #212, and #280's cost-report reads.
- `workmain/utils/ai_arguments.py` (#211) and `workmain/utils/ics_parser.py` (#159), which stay in the section 3 entry.
- `CHANGELOG.md` and `docs/archive/`, which are records.
- `tests/test_cost_display.py`'s name: it names the component, which keeps its name (`docs/standards/7-file-placement.md` §7).

## 2. Verified current state

Left out on the direct path (`docs/dev/specs/_TEMPLATE_SPEC.md`). Each step quotes the text it replaces. The full set of importers and references is the design study's F2 and F4, verified at `4d0a227`, which is equal in content to the **Read at:** commit outside `docs/dev/`.

## 3. Design rules

- **DR1 —** The module moves by `git mv` and its bytes do not change, so git records the move as a 100% rename.
- **DR2 —** Each importer changes one statement: the module path in its `from` import. The names it imports do not change. The statement moves to the position ruff's import-order rule (`pyproject.toml` `[tool.ruff.lint]` `I`, `docs/standards/3-code.md` §3.2) gives it, and nothing else in the file moves.
- **DR3 —** No other code changes. The module keeps its `from workmain.database.repositories.ai_costs_repo import answer_tokens` import (Decision Log, Q2).
- **DR4 —** The `docs/ARCHITECTURE.md` edits are exactly the text Step 2 quotes.
- **DR5 —** Behaviour-neutral proof (`docs/standards/2-git.md` §2.2), following `docs/archive/specs/NOTIFICATION_CONFIG_AND_POSTGRES_VERSION_TEXT_SPEC.md` DR2. A throwaway script, kept in the session scratchpad and not in the repository, parses each file at the branch's merge base with `main` and in the working tree with `ast.parse`, and compares `ast.dump` of the trees:
  - `workmain/utils/cost_display.py` at the base against `workmain/cli/cost_display.py`: equal.
  - Each importer: the base holds exactly one `ImportFrom` from `workmain.utils.cost_display` (in the test, `from workmain.utils import cost_display`) and the tip exactly one from `workmain.cli.cost_display` (`from workmain.cli import cost_display`), naming the same names in the same order. With that statement removed from each tree, the two trees are equal.
  - The results artifact records the script, the command that ran it and its output.

## 4. Steps

| Step | Deliverable | Files |
| --- | --- | --- |
| 1 | The module lives at `workmain/cli/cost_display.py`, and its five importers import it from there | `workmain/utils/cost_display.py` → `workmain/cli/cost_display.py`, `workmain/cli/commands/meetings.py`, `workmain/cli/commands/notes.py`, `workmain/cli/commands/providers.py`, `workmain/cli/commands/reports.py`, `tests/test_cost_display.py` |
| 2 | The map names `workmain/cli/cost_display.py` as a Surfaces module, and its `workmain/utils/` entry no longer covers it | `docs/ARCHITECTURE.md` |
| 3 | The results artifact | `docs/dev/results/COST_DISPLAY_TO_CLI_RESULTS.md` |

Each step ends with a commit (`docs/standards/1-workflow.md` §1.1).

### Step 1 — move the module and repoint its importers

Run `git mv workmain/utils/cost_display.py workmain/cli/cost_display.py`. The module's content is not edited (DR1).

In each importer, replace the statement below. Where the replacement goes is the position ruff gives it, which is the one stated; `ruff check --select I <file>` reports nothing once it is there.

`workmain/cli/commands/meetings.py`. Replace:

```python
from workmain.utils.cost_display import (
    BY_PROVIDER,
    detail_view,
    format_token_line,
    sum_rows,
    totals_fields,
)
```

with this, placed directly before `from workmain.cli.output import (`:

```python
from workmain.cli.cost_display import (
    BY_PROVIDER,
    detail_view,
    format_token_line,
    sum_rows,
    totals_fields,
)
```

`workmain/cli/commands/notes.py`. Replace:

```python
from workmain.utils.cost_display import BY_PROVIDER, detail_view, totals_fields
```

with this, placed directly before `from workmain.cli.output import (`:

```python
from workmain.cli.cost_display import BY_PROVIDER, detail_view, totals_fields
```

`workmain/cli/commands/providers.py`. Replace:

```python
from workmain.utils.cost_display import (
    BY_PROVIDER,
    BY_TYPE,
    format_call_tokens,
    totals_fields,
)
```

with this, placed directly before `from workmain.cli.output import (`:

```python
from workmain.cli.cost_display import (
    BY_PROVIDER,
    BY_TYPE,
    format_call_tokens,
    totals_fields,
)
```

`workmain/cli/commands/reports.py`. Replace:

```python
from workmain.utils.cost_display import detail_view, format_call_tokens, totals_fields
```

with this, placed directly before `from workmain.cli.output import (`:

```python
from workmain.cli.cost_display import detail_view, format_call_tokens, totals_fields
```

`tests/test_cost_display.py`. Replace:

```python
from workmain.utils import cost_display
```

with this, placed directly after `from workmain.ai.base_provider import ProviderType`:

```python
from workmain.cli import cost_display
```

The suite passes at the end of this step: the map's `workmain/utils/` entry still names the old path, and the architecture check files the moved module's two findings under #198, so it still prints `New findings: 0`.

### Step 2 — the map

In `docs/ARCHITECTURE.md` section 2, under `### Surfaces`, replace:

```markdown
- `workmain/cli/params.py` — Click parameter types shared by the command groups.
```

with:

```markdown
- `workmain/cli/params.py` — Click parameter types shared by the command groups.
- `workmain/cli/cost_display.py` — views and formatters for AI cost figures, shared by the cost commands.
```

In section 2, under `### Shared`, delete this line:

```markdown
- `workmain/utils/cost_display.py` — CLI views for AI cost figures. Moving to `workmain/cli/` (section 3).
```

In section 3, replace:

```markdown
**Code in `workmain/utils/` that a layer owns — #260, #211 and #159.** Covers `workmain/utils/cost_display.py`, `workmain/utils/ai_arguments.py` and `workmain/utils/ics_parser.py`. `workmain/utils/cost_display.py` builds CLI views and belongs in `workmain/cli/`. `workmain/utils/ai_arguments.py` checks command arguments, prints and exits, and belongs in `workmain/cli/`. `workmain/utils/ics_parser.py`'s `import_events_to_db` and its meeting queries decide and write an import, and belong in `workmain/services/calendar_service.py` and `MeetingsRepository`; ICS parsing stays in `workmain/utils/`.
```

with:

```markdown
**Code in `workmain/utils/` that a layer owns — #211 and #159.** Covers `workmain/utils/ai_arguments.py` and `workmain/utils/ics_parser.py`. `workmain/utils/ai_arguments.py` checks command arguments, prints and exits, and belongs in `workmain/cli/`. `workmain/utils/ics_parser.py`'s `import_events_to_db` and its meeting queries decide and write an import, and belong in `workmain/services/calendar_service.py` and `MeetingsRepository`; ICS parsing stays in `workmain/utils/`.
```

### Step 3 — results artifact

Write `docs/dev/results/COST_DISPLAY_TO_CLI_RESULTS.md` from `docs/dev/results/_TEMPLATE_RESULTS.md`, with **Released as:** `n/a`. It checks every criterion in §5 against the delivered branch, and records DR5's script, command and output.

### Authorization points

None.

### Issue edits at close-out

Made at close-out, each by `gh issue edit <N> --body-file <file>` from a file holding the issue's whole current body with the edit applied, checked non-empty before it runs (`CLAUDE.md` § Common Pitfalls, "A destructive write is checked before it runs").

- **#260.** AC1's and AC2's checks are replaced by §5's AC1.1 and AC2.2–AC2.3 checks.
- **#208, #211 and #212.** Each gains this criterion, with `<group>` set to `meetings`, `providers` and `reports` respectively:

  > - `<group>` calls neither `sum_rows` nor `format_call_tokens` from `workmain/cli/cost_display.py`. A function there with no caller left in `workmain/` or `tests/` is deleted, together with its tests in `tests/test_cost_display.py`, and the module's `ai_costs_repo` import is deleted with the last caller of `answer_tokens`. The tests that reach `answer_tokens` through the module move to the repository's tests, importing it from `workmain/database/repositories/ai_costs_repo.py`, in the same change that deletes the import.
  >   - Checked by: `git grep -n 'sum_rows\|format_call_tokens' workmain/cli/commands/<group>.py` returning nothing, and `git grep -n 'ai_costs_repo' workmain/cli/cost_display.py` returning nothing once neither function remains, and `git grep -n 'answer_tokens(' -- tests` still printing at least two hits after the import is deleted

- **#208.** Its context also gains: `workmain/cli/cost_display.py` `NO_COUNT = "—"` repeats `workmain/cli/output.py` `NO_VALUE = "—"`. It is an existing defect this conversion fixes when it touches the cost views.

## 5. Acceptance criteria

`<base>` is `git merge-base HEAD origin/main`.

| AC | Criterion | How it is checked |
| --- | --- | --- |
| AC1.1 | The module lives under `workmain/cli/`, and no Python file imports it from `workmain.utils`. Restates issue AC1's check, which also matches the records of the old path (Decision Log). | `git ls-files workmain/utils/cost_display.py` prints nothing; `git ls-files workmain/cli/cost_display.py` prints that path; `git grep -n -E 'workmain\.utils(\.cost_display\| import .*cost_display)' -- '*.py'` prints nothing |
| AC1.2 | The move changed no behaviour: the module is unchanged and each importer changed only the path of its one import of it (DR1, DR2, DR5) | `git diff -M --summary <base> HEAD -- workmain/utils/cost_display.py workmain/cli/cost_display.py` prints `rename workmain/{utils => cli}/cost_display.py (100%)`, and DR5's script, run from the repository root as `python3 -I <script> <base>`, prints `PASS` |
| AC2.1 | The map's section 2 and section 3 no longer place the module in `workmain/utils/`, and section 2 gives `workmain/cli/cost_display.py` an owner under Surfaces | `grep -n 'utils/cost_display' docs/ARCHITECTURE.md` prints nothing, and `grep -c '^- .workmain/cli/cost_display.py. — ' docs/ARCHITECTURE.md` prints `1` |
| AC2.2 | The module has exactly one architecture-check finding, its line-10 repository import, filed under #198, and no ownership finding. Restates issue AC2's check, which `New findings: 0` alone cannot answer, because #198 covers all of `workmain/cli/` (Decision Log; study F6). | `python3 automation/architecture_check.py` prints `New findings: 0`, and the command below prints exactly one line: `Unconverted commands — #198 \| workmain/cli/cost_display.py:10 — a surface reaches data directly: workmain/database/repositories/ai_costs_repo.py` |
| AC2.3 | Relative to the branch base, the move takes two findings out of the `workmain/utils/` entry and adds one to #198, and nothing else | `python3 automation/architecture_check.py` run in a worktree of `<base>` and on `HEAD`: the count of the entry whose title begins "Code in `workmain/utils/`" on `HEAD` is its count at `<base>` minus 2, `Unconverted commands — #198`'s is its count at `<base>` plus 1, and every other entry's count is equal |
| AC3.1 | The full suite passes | `pytest` reports `0 failed` |

The command AC2.2 runs, from the repository root. The check's own output gives counts per entry, not the findings, so this calls its functions and prints each finding for the module's path with the entry that files it:

```bash
P=workmain/cli/cost_display.py python3 -c "
import os, sys; sys.path.insert(0, 'automation'); import architecture_check as a
s = a._sections(a.MAP_PATH.read_text(encoding='utf-8')); m = a.modules(); e = a.read_deficiencies(s)
for p, t in a.check_layers(m, a.read_layers(s)) + a.check_ownership(m, a.read_owned(s)):
    if p == os.environ['P']: print(next((x[0] for x in e if any(r.match(p) for r in x[2])), 'NEW'), '|', t)"
```

## 6. Test plan

- **Baseline before this work:** 1880 passed, 0 failed, 0 skipped (1 xfailed, 3 xpassed), from a bare `pytest` at `4d0a227`.
- **Expected after:** 1880 passed, 0 failed, 0 skipped (1 xfailed, 3 xpassed). No test is added or removed.
- **Test files:** `tests/test_cost_display.py` changes its import of the module only (Step 1).

## 7. Risks and rollback

- **A conversion lands on `dev` first.** #208, #209, #211 or #212 may change the same import lines. No branch for any of them exists at **Read at:** (study F12). Whichever lands second takes the other's lines at its merge; AC2.3 is relative to the base for this reason.
- **Import cycle.** `workmain/cli/cost_display.py` imports `workmain.cli.output`, which it already did from `workmain/utils/`; importing it now runs `workmain/cli/__init__.py` first, which every importer already does. The suite at Step 1 shows it.
- **Rollback.** Each step is one commit, reverted on its own: reverting Step 2 restores the map, and reverting Step 1 restores the old path. Step 2 is reverted before Step 1, so the map never names a module that does not exist.
