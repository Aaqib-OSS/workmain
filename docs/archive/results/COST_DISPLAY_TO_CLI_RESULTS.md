# `workmain/utils/cost_display.py` to `workmain/cli/` — Implementation Results

**Status:** Shipped

**Author:** Spanner

**Date:** 20261130

**Spec:** `../specs/COST_DISPLAY_TO_CLI_SPEC.md`

**Released as:** `n/a`

---

## 1. Summary

Complete. `workmain/utils/cost_display.py` is now `workmain/cli/cost_display.py`, moved by `git mv` with its content unchanged, and its five importers import it from there. `docs/ARCHITECTURE.md` places it under Surfaces, and the section 3 `workmain/utils/` entry no longer covers it. The move is behaviour-neutral by the spec's DR5 proof (§5). The issue-body edits the spec lists under § Issue edits at close-out are made at close-out.

## 2. What shipped, by step

| Step | Delivered | Files changed | Tests |
| --- | --- | --- | --- |
| 1 | Module moved (`fa5a20e`) | `workmain/utils/cost_display.py` → `workmain/cli/cost_display.py` (100% rename), `workmain/cli/commands/meetings.py`, `workmain/cli/commands/notes.py`, `workmain/cli/commands/providers.py`, `workmain/cli/commands/reports.py`, `tests/test_cost_display.py` | +0 |
| 2 | Map edits (`19cbad6`) | `docs/ARCHITECTURE.md` | +0 |
| 3 | This artifact | `docs/dev/results/COST_DISPLAY_TO_CLI_RESULTS.md` | +0 |

## 3. Acceptance criteria

| AC | Status | Evidence |
| --- | --- | --- |
| AC1.1 | Met | `git ls-files workmain/utils/cost_display.py` printed nothing; `git ls-files workmain/cli/cost_display.py` printed `workmain/cli/cost_display.py`; the `git grep -n -E` over `*.py` printed nothing (exit 1) |
| AC1.2 | Met | `git diff -M --summary 4d0a227 HEAD -- workmain/utils/cost_display.py workmain/cli/cost_display.py` printed `rename workmain/{utils => cli}/cost_display.py (100%)`; DR5's script printed `PASS` (§5) |
| AC2.1 | Met | `grep -n 'utils/cost_display' docs/ARCHITECTURE.md` printed nothing (exit 1); the `grep -c` for the Surfaces line printed `1` |
| AC2.2 | Met | `python3 automation/architecture_check.py` printed `New findings: 0`; the spec's per-finding command printed one line: `Unconverted commands — #198 \| workmain/cli/cost_display.py:10 — a surface reaches data directly: workmain/database/repositories/ai_costs_repo.py` |
| AC2.3 | Met | Base `4d0a227` (worktree) against `HEAD`: the `workmain/utils/` entry 6 → 4, #198 30 → 31; #261 15, #262 3, #254 3, the #212 entry 9 and the #263 entry 16 unchanged (§5) |
| AC3.1 | Met | `pytest` at `19cbad6`: 1880 passed, 0 failed, 0 skipped (1 xfailed, 3 xpassed) |

## 4. Deviations and decisions

| # | Departure or ambiguity | Step stopped at | Resolution | Resolved by |
| --- | --- | --- | --- | --- |

None.

**Decisions below the contract.**

| # | Step | Decision | Considered instead | Why |
| --- | --- | --- | --- | --- |
| D1 | 1 | Placed each repointed import with `ruff check --select I --fix` on the five files, then confirmed `ruff check --select I` clean and each position as Step 1 states | Moving each statement by hand | ruff's rule is what decides the position (DR2), and the DR5 proof shows the fix moved nothing else |
| D2 | 3 | DR5's script removes the one repointed `ImportFrom` from each tree before comparing, rather than rewriting its module name in place | Rewriting the module name and comparing whole trees | The statement also changes position, so an in-place rewrite would compare unequal; removal compares everything else exactly, and the script separately checks the names imported are the same |

## 5. Verification

- **Test suite:** 1880 passed, 0 failed, 0 skipped, with 1 xfailed and 3 xpassed (baseline: the spec's §6, the same counts).
- **Defect shown before the fix:** no test shows this defect; it is a placement the architecture check reports. At the base, the check filed `workmain/utils/cost_display.py:9` and `:10` as upward imports from Shared under the #260 entry; at `HEAD` neither exists, and the module's one finding is AC2.2's.
- **Close-out run:** pull request #316's checks passed at `a08e11e`: Application suite, Style check on changed lines, Commit messages, Session rules, CodeQL. Close-out preflight P1–P11 passed, with `pytest`: 1880 passed, 0 failed, 0 skipped (1 xfailed, 3 xpassed), and `python3 automation/closeout_acs.py --branch chore/issue-260-cost-display-to-cli` exit 0.
- **Live verification:** n/a. No application behaviour changed (AC1.2).
- **Daemon restart:** n/a. `chore/*` carries no restart (`docs/standards/2-git.md` §2.6).

**DR5 proof.** Run from the repository root as `python3 -I <scratchpad>/ast_proof_260.py 4d0a22758ea205fd1795260fce3a2ad4a97a9638`, where the argument is `git merge-base HEAD origin/main`. The script, kept in the session scratchpad:

```python
"""Behaviour-neutral proof for issue #260: run from the repository root as
python3 -I <this> <base-commit>. Compares each file at <base> with the working tree."""
import ast, subprocess, sys
base = sys.argv[1]
OLD, NEW = "workmain/utils/cost_display.py", "workmain/cli/cost_display.py"
IMPORTERS = ["workmain/cli/commands/meetings.py", "workmain/cli/commands/notes.py",
             "workmain/cli/commands/providers.py", "workmain/cli/commands/reports.py",
             "tests/test_cost_display.py"]
def at_base(p): return subprocess.run(["git", "show", f"{base}:{p}"], capture_output=True, text=True, check=True).stdout
def now(p): return open(p, encoding="utf-8").read()
def is_target(n, mod, name=None):
    return isinstance(n, ast.ImportFrom) and n.module == mod and (name is None or [a.name for a in n.names] == [name])
ok = True
same = ast.dump(ast.parse(at_base(OLD))) == ast.dump(ast.parse(now(NEW)))
print(f"{OLD} -> {NEW}: {'identical' if same else 'DIFFERS'}"); ok &= same
for p in IMPORTERS:
    b, a = ast.parse(at_base(p)), ast.parse(now(p))
    if p.startswith("tests/"):
        old = [n for n in b.body if is_target(n, "workmain.utils", "cost_display")]
        new = [n for n in a.body if is_target(n, "workmain.cli", "cost_display")]
    else:
        old = [n for n in b.body if is_target(n, "workmain.utils.cost_display")]
        new = [n for n in a.body if is_target(n, "workmain.cli.cost_display")]
    names = len(old) == len(new) == 1 and [x.name for x in old[0].names] == [x.name for x in new[0].names]
    b.body = [n for n in b.body if n not in old]; a.body = [n for n in a.body if n not in new]
    rest = ast.dump(b) == ast.dump(a)
    print(f"{p}: one import repointed, same names: {names}; everything else identical: {rest}")
    ok &= names and rest
print("PASS" if ok else "FAIL"); sys.exit(0 if ok else 1)
```

Output:

```text
workmain/utils/cost_display.py -> workmain/cli/cost_display.py: identical
workmain/cli/commands/meetings.py: one import repointed, same names: True; everything else identical: True
workmain/cli/commands/notes.py: one import repointed, same names: True; everything else identical: True
workmain/cli/commands/providers.py: one import repointed, same names: True; everything else identical: True
workmain/cli/commands/reports.py: one import repointed, same names: True; everything else identical: True
tests/test_cost_display.py: one import repointed, same names: True; everything else identical: True
PASS
```

**AC2.3 counts.** `python3 automation/architecture_check.py`, known deficiencies:

| Entry | Base `4d0a227` | `HEAD` |
| --- | --- | --- |
| Unconverted commands — #198 | 30 | 31 |
| The daemon reading data directly — #261 | 15 | 15 |
| AI cost recording inside capabilities — #262 | 3 | 3 |
| EOD and the Slack conversation code — #254 | 3 | 3 |
| Code in `workmain/utils/` that a layer owns | 6 | 4 |
| Capabilities fetching their own data — #212, and #208 | 9 | 9 |
| Packages — #263, and #108 | 16 | 16 |

## 6. Follow-ups

| Item | Description | Why deferred |
| --- | --- | --- |
| #208, #211, #212 | Gain the criterion that removes `sum_rows`, `format_call_tokens` and the `ai_costs_repo` import from `workmain/cli/cost_display.py`, with the `answer_tokens` tests moved; #208 also gains the `NO_COUNT` note. Edited at close-out (spec § Issue edits at close-out) | The conversions own that code (spec Decision Log, Q2) |
| #260 | Its AC1 and AC2 checks are replaced by the spec's AC1.1, AC2.2 and AC2.3. Edited at close-out | §1.2 |
| #300 | Stays parked | Spec Decision Log, Q3 |
