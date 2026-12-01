"""
Tests for workmain/workflows/eod_workflow.py — the surface-agnostic service
layer extracted from cli/commands/eod.py in Phase 13 Sprint 2 Gate 2.

Covers EodStepResult/EodStepStatus, get_step_sequence, run_step, dry-run
returns, and review step subprocess dispatch (canonical location after
extraction).
"""

import threading
from datetime import date, datetime
from unittest.mock import ANY, MagicMock, patch

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from workmain.ai.base_provider import ConfigurationError, ProviderError, ProviderStatus
from workmain.daemon import state_io
from workmain.daemon.models import Observation, ObservationType
from workmain.database.models import Client, Report
from workmain.database.repositories.client_repository import ClientRepository
from workmain.database.repositories.notes_repo import NotesRepository
from workmain.database.repositories.reports_repo import ReportsRepository
from workmain.database.repositories.task_status_repo import TaskStatusRepository
from workmain.services import email_service
from workmain.services.email_service import EmailDraft, SavedDraft
from workmain.services.exceptions import NoReportFoundError
from workmain.utils.self_invoke import TIMEOUT_LOCAL, WorkmainRun
from workmain.workflows.eod_workflow import (
    EodStepResult,
    EodStepStatus,
    _build_step_sequence,
    _keyword_note_dedup_match,
    _keyword_score_match,
    _run_clockify_step,
    _run_condense_step,
    _run_email_step,
    _run_gdocs_step,
    _run_note_dedup_step,
    _run_report_step,
    _run_review_step,
    _run_slack_weekly_step,
    _run_sync_step,
    _run_task_match_step,
    _run_weekly_email_step,
    _run_weekly_report_step,
    _score_match,
    _tokenize,
    get_step_sequence,
    run_step,
)

MONDAY    = 0
THURSDAY  = 3
FRIDAY    = 4

SENTINEL_DATE = date(2099, 1, 1)


class TestEodStepResult:
    """Tests for EodStepResult dataclass and EodStepStatus enum."""

    def test_default_status_is_completed(self):
        result = EodStepResult()
        assert result.status == EodStepStatus.COMPLETED

    def test_failed_result_carries_error(self):
        result = EodStepResult(status=EodStepStatus.FAILED, error="test error")
        assert result.status == EodStepStatus.FAILED
        assert result.error == "test error"

    def test_paused_result_carries_pause_reason(self):
        result = EodStepResult(
            status=EodStepStatus.PAUSED,
            pause_reason="Are these entries correct?",
            pause_resume_hint="Edit then re-run",
        )
        assert result.status == EodStepStatus.PAUSED
        assert result.pause_reason == "Are these entries correct?"

    def test_status_enum_values(self):
        assert EodStepStatus.COMPLETED.value == 'completed'
        assert EodStepStatus.FAILED.value == 'failed'
        assert EodStepStatus.PAUSED.value == 'paused'
        assert EodStepStatus.SKIPPED.value == 'skipped'


class TestGetStepSequence:
    """Tests for get_step_sequence / _build_step_sequence step counts and keys."""

    def test_monday_returns_ten_steps(self):
        steps = get_step_sequence(MONDAY, [])
        keys = [s['key'] for s in steps]
        assert len(steps) == 10
        assert 'pre_flight_inspection' in keys
        assert 'task_match' in keys
        assert 'note_dedup' in keys
        assert 'weekly' not in keys
        assert 'weekly_report' not in keys

    def test_thursday_returns_eleven_steps(self):
        steps = get_step_sequence(THURSDAY, [])
        keys = [s['key'] for s in steps]
        assert len(steps) == 11
        assert 'weekly' in keys

    def test_friday_returns_twelve_steps(self):
        steps = get_step_sequence(FRIDAY, [])
        keys = [s['key'] for s in steps]
        assert len(steps) == 12
        assert 'weekly_report' in keys
        assert 'weekly_email' in keys

    def test_skip_weekly_thursday_returns_ten_steps(self):
        steps = get_step_sequence(THURSDAY, ['weekly'])
        keys = [s['key'] for s in steps]
        assert len(steps) == 10
        assert 'weekly' not in keys

    def test_skip_weekly_friday_returns_ten_steps(self):
        steps = get_step_sequence(FRIDAY, ['weekly'])
        keys = [s['key'] for s in steps]
        assert len(steps) == 10
        assert 'weekly_report' not in keys
        assert 'weekly_email' not in keys

    def test_step_dicts_have_required_keys(self):
        steps = get_step_sequence(MONDAY, [])
        for step in steps:
            assert 'key' in step
            assert 'num' in step
            assert 'desc' in step
            assert 'runner' in step
            assert callable(step['runner'])

    def test_step_num_denominator_matches_length(self):
        steps = get_step_sequence(MONDAY, [])
        N = len(steps)
        for step in steps:
            parts = step['num'].split('/')
            assert int(parts[1]) == N


class TestRunStep:
    """Tests for run_step() dispatch and return type."""

    def test_run_step_returns_eod_step_result(self):
        steps = get_step_sequence(MONDAY, [])
        condense = next(s for s in steps if s['key'] == 'condense')
        result = run_step(condense, dry_run=True, target_date=SENTINEL_DATE)
        assert isinstance(result, EodStepResult)

    def test_run_step_dry_run_all_return_completed(self):
        """All step runners return COMPLETED in dry-run mode."""
        steps = get_step_sequence(FRIDAY, [])  # Friday has all 12 steps
        for step in steps:
            result = run_step(step, dry_run=True, target_date=SENTINEL_DATE)
            assert result.status == EodStepStatus.COMPLETED, f"Step '{step['key']}' dry-run returned {result.status}"

    def test_run_step_dispatches_to_runner(self):
        """run_step calls step['runner'] and returns its result."""
        steps = get_step_sequence(MONDAY, [])
        sync_step = next(s for s in steps if s['key'] == 'sync')
        result = run_step(sync_step, dry_run=True, target_date=SENTINEL_DATE)
        assert result.status == EodStepStatus.COMPLETED


class TestReviewStepDispatch:
    """Tests that _run_review_step calls the correct time subcommand for the date.

    Canonical location after extraction from eod.py — mirrors TestReviewStepDispatch
    in test_eod_pipeline.py but patches the workflow module's subprocess directly.
    """

    def _run_review(self, target_date: date):
        with patch('workmain.workflows.eod_workflow.run_workmain',
                   return_value=WorkmainRun(returncode=0)) as mock_run, \
             patch('workmain.workflows.eod_workflow._confirm', return_value=True):
            _run_review_step(dry_run=False, target_date=target_date)
        return mock_run

    def test_review_step_uses_time_date_for_past_date(self):
        """Past date: review step runs 'time date YYYY-MM-DD', not 'time today'."""
        mock_run = self._run_review(date(2026, 4, 27))
        mock_run.assert_called_once_with(['time', 'date', '2026-04-27'], timeout=TIMEOUT_LOCAL)

    def test_review_step_uses_time_today_for_today(self):
        """Today: review step runs 'time today'."""
        mock_run = self._run_review(date.today())
        mock_run.assert_called_once_with(['time', 'today'], timeout=TIMEOUT_LOCAL)

    def test_review_step_dry_run_returns_completed(self):
        result = _run_review_step(dry_run=True, target_date=SENTINEL_DATE)
        assert result.status == EodStepStatus.COMPLETED

    def test_review_step_returns_eod_step_result(self):
        with patch('workmain.workflows.eod_workflow.run_workmain',
                   return_value=WorkmainRun(returncode=0)), \
             patch('workmain.workflows.eod_workflow._confirm', return_value=True):
            result = _run_review_step(dry_run=False, target_date=date(2026, 4, 27))
        assert isinstance(result, EodStepResult)
        assert result.status == EodStepStatus.COMPLETED


class TestTokenizeAndScore:
    """Tests for keyword matching helpers used in the task_match step."""

    def test_tokenize_removes_stop_words(self):
        tokens = _tokenize("the quick brown fox")
        assert 'the' not in tokens
        assert 'quick' in tokens
        assert 'brown' in tokens
        assert 'fox' in tokens

    def test_tokenize_lowercases(self):
        tokens = _tokenize("XSOAR Migration Review")
        assert 'xsoar' in tokens
        assert 'migration' in tokens
        assert 'review' in tokens

    def test_score_match_full_overlap(self):
        tokens = {'xsoar', 'migration', 'review'}
        score = _score_match(tokens, tokens)
        assert score == pytest.approx(1.0, abs=5e-8)

    def test_score_match_no_overlap(self):
        score = _score_match({'xsoar'}, {'unrelated', 'words'})
        assert score == pytest.approx(0.0, abs=5e-8)

    def test_score_match_empty_task_tokens(self):
        score = _score_match(set(), {'any', 'tokens'})
        assert score == pytest.approx(0.0, abs=5e-8)

    def test_keyword_score_match_returns_best_note(self):
        """Gate 5 §5.0: _keyword_score_match() compares notes directly now
        (task-to-entry rescoped to task-to-note) — candidates are Note
        objects, not TimeEntry-wrapping objects with a .note indirection."""
        class FakeNote:
            def __init__(self, content):
                self.content = content

        class FakeTask:
            def __init__(self, content):
                self.note = FakeNote(content)

        task = FakeTask("XSOAR migration review")
        notes = [
            FakeNote("email triage"),
            FakeNote("XSOAR migration work completed"),
        ]
        result = _keyword_score_match(task, notes)
        assert result["score"] > 0.0
        assert result["note"] is not None
        assert result["note"].content == "XSOAR migration work completed"


# ---------------------------------------------------------------------------
# Gate 5 §5.0/§5.4 — real-DB coverage (db_session fixture)
# ---------------------------------------------------------------------------

def _write_cf_state_file(target_date: date) -> None:
    """Write a last_inspection.json with a carry-forward observation for
    target_date — satisfies _run_task_match_step()'s entry condition."""
    state_io.write_last_inspection(
        [Observation(type=ObservationType.CARRY_FORWARD, message='CF item.')],
        '',
        target_date,
    )


def _cf_note_with_task(db_session, content: str, on_date: date):
    """Create a note tagged carry-forward on on_date and an active
    task_status record for it — mirrors what the real tagging flow does
    eagerly (TaskStatus is 1:1 with a carry-forward-tagged Note)."""
    note = NotesRepository(db_session).create(
        content=content,
        tags=['carry-forward'],
        source='ad-hoc',
        created_at=datetime(on_date.year, on_date.month, on_date.day, 9, 0, 0),
    )
    ts = TaskStatusRepository(db_session).create_active(note.id)
    return note, ts


class TestTaskMatchSelfExclusion:
    """Gate 5 §5.0 regression: a same-day carry-forward note's own task
    must not see itself in its candidate list, in both LLM and
    keyword-fallback scoring paths."""

    def _force_keyword_fallback(self):
        """Patch OllamaProvider unavailable so the keyword path is used."""
        return patch(
            'workmain.ai.providers.ollama.OllamaProvider.check_availability',
            return_value=ProviderStatus.UNAVAILABLE,
        )

    def test_self_match_excluded_keyword_fallback(self, tmp_path, db_session, monkeypatch):
        """A task whose only same-day note is its own → no self-match,
        result is COMPLETED with no candidates (not a trivial 1.0 match)."""
        monkeypatch.setenv('WORKMAIN_STATE_DIR', str(tmp_path))
        _write_cf_state_file(SENTINEL_DATE)
        _cf_note_with_task(db_session, "Write the integration spec", SENTINEL_DATE)

        with self._force_keyword_fallback():
            result = _run_task_match_step(
                dry_run=False, target_date=SENTINEL_DATE, non_interactive=True,
            )
        assert result.status == EodStepStatus.COMPLETED
        assert result.data is None

    def test_self_match_excluded_llm_mode(self, tmp_path, db_session, monkeypatch):
        """
        Same scenario, but with Ollama reported available.

        The candidate-list filter runs upstream of both paths, so IntentParser
        is never even asked to score the task against its own note.

        get_filtered() is scoped to exactly the one sentinel task here —
        this fixes the tasks the step receives and their order, so the
        test does not depend on get_filtered()'s own filtering or
        ordering. The assert_not_called() below relies on that."""
        monkeypatch.setenv('WORKMAIN_STATE_DIR', str(tmp_path))
        _write_cf_state_file(SENTINEL_DATE)
        _, ts = _cf_note_with_task(db_session, "Write the integration spec", SENTINEL_DATE)

        mock_parser = MagicMock()
        mock_parser.is_available.return_value = True
        with patch('workmain.ai.providers.ollama.OllamaProvider.check_availability',
                   return_value=ProviderStatus.AVAILABLE), \
             patch('workmain.ai.intent_parser.IntentParser', return_value=mock_parser), \
             patch('workmain.database.repositories.task_status_repo.TaskStatusRepository.get_filtered',
                   return_value=[ts]):
            result = _run_task_match_step(
                dry_run=False, target_date=SENTINEL_DATE, non_interactive=True,
            )
        assert result.status == EodStepStatus.COMPLETED
        mock_parser.parse_task_match.assert_not_called()

    def test_other_task_still_matchable_when_self_excluded(self, tmp_path, db_session, monkeypatch):
        """Self-exclusion is scoped per-task — a second active task with a
        genuine (non-self) same-day note can still match normally."""
        monkeypatch.setenv('WORKMAIN_STATE_DIR', str(tmp_path))
        _write_cf_state_file(SENTINEL_DATE)
        # Task whose only same-day note is itself — excluded, no match.
        _cf_note_with_task(db_session, "Self only, no other notes", SENTINEL_DATE)
        # A second active task (from a prior day) with genuine overlap
        # against a real same-day note.
        _, ts2 = _cf_note_with_task(db_session, "Deploy the XSOAR migration", SENTINEL_DATE)
        NotesRepository(db_session).create(
            content="Deploy the XSOAR migration completed today",
            tags=['internal-only'],
            source='ad-hoc',
            created_at=datetime(SENTINEL_DATE.year, SENTINEL_DATE.month, SENTINEL_DATE.day, 10, 0),
        )

        with self._force_keyword_fallback():
            result = _run_task_match_step(
                dry_run=False, target_date=SENTINEL_DATE, non_interactive=True,
            )
        assert result.status == EodStepStatus.PAUSED
        assert 'Deploy the XSOAR migration' in (result.pause_reason or '')


class TestStep3cUncappedQueries:
    """Gate 1 (Item 67): Step 3c's attempt-set query and its 'N active tasks
    remaining' summary count both request the full active pool (limit=0) —
    the 20-row CLI-list default would otherwise silently drop tasks beyond
    the newest 20 from consideration and from the remaining-count summary."""

    def test_step3c_attempt_set_uncapped(self, tmp_path, db_session, monkeypatch):
        monkeypatch.setenv('WORKMAIN_STATE_DIR', str(tmp_path))
        _write_cf_state_file(SENTINEL_DATE)
        _, ts = _cf_note_with_task(db_session, "Some task content", SENTINEL_DATE)

        mock_get_filtered = MagicMock(return_value=[ts])
        with patch('workmain.database.repositories.task_status_repo.TaskStatusRepository.get_filtered',
                   mock_get_filtered), \
             patch('workmain.ai.providers.ollama.OllamaProvider.check_availability',
                   return_value=ProviderStatus.UNAVAILABLE):
            _run_task_match_step(
                dry_run=False, target_date=SENTINEL_DATE, non_interactive=True,
            )

        first_call = mock_get_filtered.call_args_list[0]
        assert first_call.kwargs.get('limit') == 0

    def test_step3c_remaining_count_uncapped(self, tmp_path, db_session, monkeypatch):
        """Interactive path: after the review loop, the 'remaining' query
        also passes limit=0. _prompt_choice is forced to return its default
        ('s', as it does on end of input) so the loop skips without needing
        real stdin input."""
        monkeypatch.setenv('WORKMAIN_STATE_DIR', str(tmp_path))
        _write_cf_state_file(SENTINEL_DATE)
        _, ts = _cf_note_with_task(db_session, "Deploy the XSOAR migration", SENTINEL_DATE)
        NotesRepository(db_session).create(
            content="Deploy the XSOAR migration completed today",
            tags=['internal-only'],
            source='ad-hoc',
            created_at=datetime(SENTINEL_DATE.year, SENTINEL_DATE.month, SENTINEL_DATE.day, 10, 0),
        )

        mock_get_filtered = MagicMock(return_value=[ts])
        with patch('workmain.database.repositories.task_status_repo.TaskStatusRepository.get_filtered',
                   mock_get_filtered), \
             patch('workmain.ai.providers.ollama.OllamaProvider.check_availability',
                   return_value=ProviderStatus.UNAVAILABLE), \
             patch('workmain.workflows.eod_workflow._prompt_choice', return_value='s'):
            result = _run_task_match_step(
                dry_run=False, target_date=SENTINEL_DATE, non_interactive=False,
            )

        assert result.status == EodStepStatus.COMPLETED
        assert mock_get_filtered.call_count == 2
        remaining_call = mock_get_filtered.call_args_list[1]
        assert remaining_call.kwargs.get('limit') == 0


class TestTaskMatchCompleteSurvivesFailedForwardingNote:
    """A database error setting the forwarding note is contained by a
    savepoint, so the completion that precedes it is still committed (#96)."""

    def test_complete_survives_a_failed_forwarding_note(self, tmp_path, db_session, monkeypatch):
        monkeypatch.setenv('WORKMAIN_STATE_DIR', str(tmp_path))
        _write_cf_state_file(SENTINEL_DATE)
        note, ts = _cf_note_with_task(db_session, "Deploy the XSOAR migration", SENTINEL_DATE)
        NotesRepository(db_session).create(
            content="Deploy the XSOAR migration completed today",
            tags=['internal-only'],
            source='ad-hoc',
            created_at=datetime(SENTINEL_DATE.year, SENTINEL_DATE.month, SENTINEL_DATE.day, 10, 0),
        )
        db_session.commit()

        def failing_forwarding_note(self, *args, **kwargs):
            self.session.execute(text("SELECT 1/0"))

        with patch('workmain.ai.providers.ollama.OllamaProvider.check_availability',
                   return_value=ProviderStatus.UNAVAILABLE), \
             patch('workmain.workflows.eod_workflow._prompt_choice', return_value='c'), \
             patch.object(TaskStatusRepository, 'set_forwarding_note', failing_forwarding_note):
            result = _run_task_match_step(
                dry_run=False, target_date=SENTINEL_DATE, non_interactive=False,
            )

        assert result.status == EodStepStatus.COMPLETED
        db_session.expire_all()
        task = TaskStatusRepository(db_session).get_by_note_id(note.id)
        assert task.status == 'completed'


class TestTaskMatchCancellationAndNoTimeBudget:
    """Gate 5 §5.1: cancel_event stops the loop early; absent cancellation,
    the loop always runs to completion — no artificial time budget."""

    def test_cancel_event_set_before_loop_stops_immediately(self, tmp_path, db_session, monkeypatch):
        monkeypatch.setenv('WORKMAIN_STATE_DIR', str(tmp_path))
        _write_cf_state_file(SENTINEL_DATE)
        _cf_note_with_task(db_session, "Some task content", SENTINEL_DATE)
        cancel_event = threading.Event()
        cancel_event.set()

        with patch('workmain.ai.providers.ollama.OllamaProvider.check_availability',
                   return_value=ProviderStatus.UNAVAILABLE):
            result = _run_task_match_step(
                dry_run=False, target_date=SENTINEL_DATE, non_interactive=True,
                cancel_event=cancel_event,
            )
        assert result.status == EodStepStatus.SKIPPED
        assert 'cancelled' in (result.message or '').lower()

    def test_no_cancellation_runs_every_task_to_completion(self, tmp_path, db_session, monkeypatch):
        """
        With cancel_event never set, a multi-task loop completes fully.

        No per-task/per-step time budget exists to cut it short.

        get_filtered() scoped to exactly the 5 sentinel tasks — this fixes
        the tasks the step receives and their order, so the count this test
        asserts on does not depend on get_filtered()'s own filtering or
        ordering."""
        monkeypatch.setenv('WORKMAIN_STATE_DIR', str(tmp_path))
        _write_cf_state_file(SENTINEL_DATE)
        sentinel_tasks = [
            _cf_note_with_task(db_session, f"Unrelated task content {i}", SENTINEL_DATE)[1]
            for i in range(5)
        ]

        checked = []
        real_score_match = _keyword_score_match

        def _counting_score_match(task, notes):
            checked.append(task.id)
            return real_score_match(task, notes)

        with patch('workmain.ai.providers.ollama.OllamaProvider.check_availability',
                   return_value=ProviderStatus.UNAVAILABLE), \
             patch('workmain.workflows.eod_workflow._keyword_score_match',
                   side_effect=_counting_score_match), \
             patch('workmain.database.repositories.task_status_repo.TaskStatusRepository.get_filtered',
                   return_value=sentinel_tasks):
            result = _run_task_match_step(
                dry_run=False, target_date=SENTINEL_DATE, non_interactive=True,
            )
        assert result.status in (EodStepStatus.COMPLETED, EodStepStatus.PAUSED)
        assert len(checked) == 5


class TestNoteDedupPairingScope:
    """Gate 5 §5.4: candidate pairs are new×existing + C(new, 2), not
    full all-pairs across the entire active pool."""

    def test_pairing_count_matches_incremental_scope(self, tmp_path, db_session, monkeypatch):
        """
        get_filtered() scoped to exactly the 5 sentinel tasks.

        This fixes the tasks the step receives and their order, so the pair
        count this test asserts on does not depend on get_filtered()'s own
        filtering or ordering.
        """
        monkeypatch.setenv('WORKMAIN_STATE_DIR', str(tmp_path))
        prev_day = date(2098, 12, 31)
        # 2 "today" active tasks, 3 "existing" (prior-day) active tasks.
        today_tasks = [
            _cf_note_with_task(db_session, f"Today task {i}", SENTINEL_DATE)[1]
            for i in range(2)
        ]
        existing_tasks = [
            _cf_note_with_task(db_session, f"Existing task {i}", prev_day)[1]
            for i in range(3)
        ]

        calls = []

        def _counting_match(note_a, note_b):
            calls.append((note_a, note_b))
            return {"score": 0.0}

        with patch('workmain.ai.providers.ollama.OllamaProvider.check_availability',
                   return_value=ProviderStatus.UNAVAILABLE), \
             patch('workmain.workflows.eod_workflow._keyword_note_dedup_match',
                   side_effect=_counting_match), \
             patch('workmain.database.repositories.task_status_repo.TaskStatusRepository.get_filtered',
                   return_value=today_tasks + existing_tasks):
            result = _run_note_dedup_step(
                dry_run=False, target_date=SENTINEL_DATE, non_interactive=True,
            )
        # new x existing (2*3=6) + C(new,2) (C(2,2)=1) = 7 — not C(5,2)=10
        assert len(calls) == 7
        assert result.status == EodStepStatus.COMPLETED

    def test_no_today_tasks_skips_entirely(self, tmp_path, db_session, monkeypatch):
        monkeypatch.setenv('WORKMAIN_STATE_DIR', str(tmp_path))
        prev_day = date(2098, 12, 31)
        _cf_note_with_task(db_session, "Existing only", prev_day)
        result = _run_note_dedup_step(
            dry_run=False, target_date=SENTINEL_DATE, non_interactive=True,
        )
        assert result.status == EodStepStatus.COMPLETED


class TestNoteDedupMergeDirection:
    """Gate 5 §5.4: the more recently created note survives; the older
    note's forwarding_note_id points to it (interactive [m]erge path)."""

    def test_merge_survivor_is_more_recent_note(self, tmp_path, db_session, monkeypatch):
        """
        get_filtered() scoped to exactly the 2 sentinel tasks.

        This fixes the tasks the step receives and their order, so the merge
        this test asserts on under a blanket score=0.9 mock does not depend on
        get_filtered()'s own filtering or ordering.
        """
        monkeypatch.setenv('WORKMAIN_STATE_DIR', str(tmp_path))
        note_old, ts_old = _cf_note_with_task(db_session, "Older duplicate note", SENTINEL_DATE)
        note_old.created_at = datetime(2099, 1, 1, 9, 0, 0)
        note_new, ts_new = _cf_note_with_task(db_session, "Newer duplicate note", SENTINEL_DATE)
        note_new.created_at = datetime(2099, 1, 1, 14, 0, 0)
        db_session.commit()

        with patch('workmain.ai.providers.ollama.OllamaProvider.check_availability',
                   return_value=ProviderStatus.UNAVAILABLE), \
             patch('workmain.workflows.eod_workflow._keyword_note_dedup_match',
                   return_value={"score": 0.9}), \
             patch('workmain.workflows.eod_workflow._prompt_choice', return_value='m'), \
             patch('workmain.database.repositories.task_status_repo.TaskStatusRepository.get_filtered',
                   return_value=[ts_old, ts_new]):
            result = _run_note_dedup_step(
                dry_run=False, target_date=SENTINEL_DATE, non_interactive=False,
            )

        assert result.status == EodStepStatus.COMPLETED
        db_session.refresh(ts_old)
        db_session.refresh(ts_new)
        assert ts_old.status == 'dismissed'
        assert ts_old.forwarding_note_id == note_new.id
        assert ts_new.status == 'active'


class TestProviderErrorDemotion:
    """Hotfix Item #62 Gate 3 (Fix 3): Step 3c/3d demote ollama_available to
    False on the first ProviderError from a generate call and fall through
    to the keyword matcher for the item that raised and all remaining
    items — never silently skipped. Demotion is per-step local."""

    def test_task_match_demotes_on_provider_error(self, tmp_path, db_session, monkeypatch, capsys):
        """3 tasks, parse_task_match raises on the first call: exactly one
        LLM call total, all 3 tasks (including the first) scored by the
        keyword matcher, and the demotion warning printed."""
        monkeypatch.setenv('WORKMAIN_STATE_DIR', str(tmp_path))
        _write_cf_state_file(SENTINEL_DATE)
        tasks = [
            _cf_note_with_task(db_session, f"Task {i}", SENTINEL_DATE)[1]
            for i in range(3)
        ]

        mock_parser = MagicMock()
        mock_parser.is_available.return_value = True
        mock_parser.parse_task_match.side_effect = ProviderError("boom")

        keyword_calls = []
        real_keyword = _keyword_score_match

        def _counting_keyword(task, notes):
            keyword_calls.append(task.id)
            return real_keyword(task, notes)

        with patch('workmain.ai.providers.ollama.OllamaProvider.check_availability',
                   return_value=ProviderStatus.AVAILABLE), \
             patch('workmain.ai.intent_parser.IntentParser', return_value=mock_parser), \
             patch('workmain.workflows.eod_workflow._keyword_score_match',
                   side_effect=_counting_keyword), \
             patch('workmain.database.repositories.task_status_repo.TaskStatusRepository.get_filtered',
                   return_value=tasks):
            result = _run_task_match_step(
                dry_run=False, target_date=SENTINEL_DATE, non_interactive=True,
            )

        assert mock_parser.parse_task_match.call_count == 1
        assert sorted(keyword_calls) == sorted(t.id for t in tasks)
        assert result.status in (EodStepStatus.COMPLETED, EodStepStatus.PAUSED)
        assert 'falling back to keyword matching' in capsys.readouterr().out

    def test_task_match_llm_path_unchanged_when_healthy(self, tmp_path, db_session, monkeypatch):
        """No error: every task goes through parse_task_match; the keyword
        matcher is never invoked."""
        monkeypatch.setenv('WORKMAIN_STATE_DIR', str(tmp_path))
        _write_cf_state_file(SENTINEL_DATE)
        tasks = [
            _cf_note_with_task(db_session, f"Task {i}", SENTINEL_DATE)[1]
            for i in range(3)
        ]

        mock_parser = MagicMock()
        mock_parser.is_available.return_value = True
        mock_parser.parse_task_match.return_value = {
            "matched": False, "confidence": 0.0, "note_id": None,
        }

        with patch('workmain.ai.providers.ollama.OllamaProvider.check_availability',
                   return_value=ProviderStatus.AVAILABLE), \
             patch('workmain.ai.intent_parser.IntentParser', return_value=mock_parser), \
             patch('workmain.workflows.eod_workflow._keyword_score_match') as mock_keyword, \
             patch('workmain.database.repositories.task_status_repo.TaskStatusRepository.get_filtered',
                   return_value=tasks):
            result = _run_task_match_step(
                dry_run=False, target_date=SENTINEL_DATE, non_interactive=True,
            )

        assert mock_parser.parse_task_match.call_count == 3
        mock_keyword.assert_not_called()
        assert result.status == EodStepStatus.COMPLETED

    def test_note_dedup_demotes_on_provider_error(self, tmp_path, db_session, monkeypatch, capsys):
        """Mirror of the task-match demotion test for Step 3d: 3 today
        tasks (C(3,2)=3 pairs), parse_note_duplicate raises on the first
        pair — exactly one LLM call, all 3 pairs (including the one that
        raised) scored by the keyword matcher."""
        monkeypatch.setenv('WORKMAIN_STATE_DIR', str(tmp_path))
        today_tasks = [
            _cf_note_with_task(db_session, f"Today task {i}", SENTINEL_DATE)[1]
            for i in range(3)
        ]

        mock_parser = MagicMock()
        mock_parser.is_available.return_value = True
        mock_parser.parse_note_duplicate.side_effect = ProviderError("boom")

        keyword_calls = []
        real_keyword = _keyword_note_dedup_match

        def _counting_keyword(note_a, note_b):
            keyword_calls.append((note_a, note_b))
            return real_keyword(note_a, note_b)

        with patch('workmain.ai.providers.ollama.OllamaProvider.check_availability',
                   return_value=ProviderStatus.AVAILABLE), \
             patch('workmain.ai.intent_parser.IntentParser', return_value=mock_parser), \
             patch('workmain.workflows.eod_workflow._keyword_note_dedup_match',
                   side_effect=_counting_keyword), \
             patch('workmain.database.repositories.task_status_repo.TaskStatusRepository.get_filtered',
                   return_value=today_tasks):
            result = _run_note_dedup_step(
                dry_run=False, target_date=SENTINEL_DATE, non_interactive=True,
            )

        assert mock_parser.parse_note_duplicate.call_count == 1
        assert len(keyword_calls) == 3
        assert result.status in (EodStepStatus.COMPLETED, EodStepStatus.PAUSED)
        assert 'falling back to keyword matching' in capsys.readouterr().out

    def test_note_dedup_independent_of_task_match_demotion(self, tmp_path, db_session, monkeypatch):
        """3c demoted in its own run does not carry into a separate 3d
        run — each step holds its own local ollama_available (Design Rule
        6)."""
        monkeypatch.setenv('WORKMAIN_STATE_DIR', str(tmp_path))
        _write_cf_state_file(SENTINEL_DATE)
        task = _cf_note_with_task(db_session, "Some task", SENTINEL_DATE)[1]

        mock_parser_3c = MagicMock()
        mock_parser_3c.is_available.return_value = True
        mock_parser_3c.parse_task_match.side_effect = ProviderError("boom")

        with patch('workmain.ai.providers.ollama.OllamaProvider.check_availability',
                   return_value=ProviderStatus.AVAILABLE), \
             patch('workmain.ai.intent_parser.IntentParser', return_value=mock_parser_3c), \
             patch('workmain.database.repositories.task_status_repo.TaskStatusRepository.get_filtered',
                   return_value=[task]):
            _run_task_match_step(
                dry_run=False, target_date=SENTINEL_DATE, non_interactive=True,
            )

        today_tasks = [
            _cf_note_with_task(db_session, f"Dedup task {i}", SENTINEL_DATE)[1]
            for i in range(2)
        ]
        mock_parser_3d = MagicMock()
        mock_parser_3d.is_available.return_value = True
        mock_parser_3d.parse_note_duplicate.return_value = {
            "duplicate": False, "confidence": 0.0, "note_id": None,
        }

        with patch('workmain.ai.providers.ollama.OllamaProvider.check_availability',
                   return_value=ProviderStatus.AVAILABLE), \
             patch('workmain.ai.intent_parser.IntentParser', return_value=mock_parser_3d), \
             patch('workmain.workflows.eod_workflow._keyword_note_dedup_match') as mock_keyword, \
             patch('workmain.database.repositories.task_status_repo.TaskStatusRepository.get_filtered',
                   return_value=today_tasks):
            result = _run_note_dedup_step(
                dry_run=False, target_date=SENTINEL_DATE, non_interactive=True,
            )

        mock_parser_3d.parse_note_duplicate.assert_called()
        mock_keyword.assert_not_called()
        assert result.status == EodStepStatus.COMPLETED


class TestCandidatePathTag:
    """Task_Match_Data_Integrity Sprint Gate 3 (Item 66, Design Rule 7/7a):
    candidate tuples carry a path-attribution tag ("llm"/"keyword"),
    rendered on both the interactive display and the non-interactive
    PAUSED block, with no change to the underlying confidence/score."""

    def _second_note(self, db_session, content: str):
        return NotesRepository(db_session).create(
            content=content,
            tags=['internal-only'],
            source='ad-hoc',
            created_at=datetime(SENTINEL_DATE.year, SENTINEL_DATE.month, SENTINEL_DATE.day, 10, 0),
        )

    def test_llm_match_tagged_interactive(self, tmp_path, db_session, monkeypatch, capsys):
        """LLM-path candidate renders '[LLM]' on the interactive display."""
        monkeypatch.setenv('WORKMAIN_STATE_DIR', str(tmp_path))
        _write_cf_state_file(SENTINEL_DATE)
        _, ts = _cf_note_with_task(db_session, "Deploy the XSOAR migration", SENTINEL_DATE)
        match_note = self._second_note(db_session, "Deploy the XSOAR migration completed today")

        mock_parser = MagicMock()
        mock_parser.is_available.return_value = True
        mock_parser.parse_task_match.return_value = {
            "matched": True, "confidence": 0.9, "note_id": match_note.id,
        }

        with patch('workmain.ai.providers.ollama.OllamaProvider.check_availability',
                   return_value=ProviderStatus.AVAILABLE), \
             patch('workmain.ai.intent_parser.IntentParser', return_value=mock_parser), \
             patch('workmain.workflows.eod_workflow._prompt_choice', return_value='s'):
            result = _run_task_match_step(
                dry_run=False, target_date=SENTINEL_DATE, non_interactive=False,
            )

        out = capsys.readouterr().out
        assert '[LLM]' in out
        assert result.status == EodStepStatus.COMPLETED

    def test_keyword_match_tagged_interactive(self, tmp_path, db_session, monkeypatch, capsys):
        """Keyword-path candidate renders '[keyword]' on the interactive display."""
        monkeypatch.setenv('WORKMAIN_STATE_DIR', str(tmp_path))
        _write_cf_state_file(SENTINEL_DATE)
        _cf_note_with_task(db_session, "Deploy the XSOAR migration", SENTINEL_DATE)
        self._second_note(db_session, "Deploy the XSOAR migration completed today")

        with patch('workmain.ai.providers.ollama.OllamaProvider.check_availability',
                   return_value=ProviderStatus.UNAVAILABLE), \
             patch('workmain.workflows.eod_workflow._prompt_choice', return_value='s'):
            result = _run_task_match_step(
                dry_run=False, target_date=SENTINEL_DATE, non_interactive=False,
            )

        out = capsys.readouterr().out
        assert '[keyword]' in out
        assert result.status == EodStepStatus.COMPLETED

    def test_llm_match_tagged_paused_block(self, tmp_path, db_session, monkeypatch):
        """LLM-path candidate renders '[LLM]' in the non-interactive
        PAUSED block (the daemon/Slack surface)."""
        monkeypatch.setenv('WORKMAIN_STATE_DIR', str(tmp_path))
        _write_cf_state_file(SENTINEL_DATE)
        _, ts = _cf_note_with_task(db_session, "Deploy the XSOAR migration", SENTINEL_DATE)
        match_note = self._second_note(db_session, "Deploy the XSOAR migration completed today")

        mock_parser = MagicMock()
        mock_parser.is_available.return_value = True
        mock_parser.parse_task_match.return_value = {
            "matched": True, "confidence": 0.9, "note_id": match_note.id,
        }

        with patch('workmain.ai.providers.ollama.OllamaProvider.check_availability',
                   return_value=ProviderStatus.AVAILABLE), \
             patch('workmain.ai.intent_parser.IntentParser', return_value=mock_parser):
            result = _run_task_match_step(
                dry_run=False, target_date=SENTINEL_DATE, non_interactive=True,
            )

        assert result.status == EodStepStatus.PAUSED
        assert '[LLM]' in (result.pause_reason or '')

    def test_keyword_match_tagged_paused_block(self, tmp_path, db_session, monkeypatch):
        """Keyword-path candidate renders '[keyword]' in the non-interactive
        PAUSED block (the daemon/Slack surface)."""
        monkeypatch.setenv('WORKMAIN_STATE_DIR', str(tmp_path))
        _write_cf_state_file(SENTINEL_DATE)
        _cf_note_with_task(db_session, "Deploy the XSOAR migration", SENTINEL_DATE)
        self._second_note(db_session, "Deploy the XSOAR migration completed today")

        with patch('workmain.ai.providers.ollama.OllamaProvider.check_availability',
                   return_value=ProviderStatus.UNAVAILABLE):
            result = _run_task_match_step(
                dry_run=False, target_date=SENTINEL_DATE, non_interactive=True,
            )

        assert result.status == EodStepStatus.PAUSED
        assert '[keyword]' in (result.pause_reason or '')


class TestConfigurationFaultReported:
    """AC5.3: a configuration fault in either EOD step is reported with
    its reason, not replaced by keyword matching (DR6)."""

    def test_task_match_step_reports_configuration_error(self, tmp_path, db_session, monkeypatch, capsys):
        monkeypatch.setenv('WORKMAIN_STATE_DIR', str(tmp_path))
        _write_cf_state_file(SENTINEL_DATE)
        _cf_note_with_task(db_session, "Write the integration spec", SENTINEL_DATE)

        with patch('workmain.ai.intent_parser.get_provider_manager',
                   side_effect=ConfigurationError("sentinel")), \
             patch('workmain.workflows.eod_workflow._keyword_score_match') as mock_keyword:
            result = _run_task_match_step(
                dry_run=False, target_date=SENTINEL_DATE, non_interactive=True,
            )

        assert result.status == EodStepStatus.COMPLETED
        assert 'failed (sentinel)' in capsys.readouterr().out
        mock_keyword.assert_not_called()

    def test_note_dedup_step_reports_configuration_error(self, tmp_path, db_session, monkeypatch, capsys):
        monkeypatch.setenv('WORKMAIN_STATE_DIR', str(tmp_path))
        today_tasks = [
            _cf_note_with_task(db_session, f"Today task {i}", SENTINEL_DATE)[1]
            for i in range(2)
        ]

        with patch('workmain.ai.intent_parser.get_provider_manager',
                   side_effect=ConfigurationError("sentinel")), \
             patch('workmain.workflows.eod_workflow._keyword_note_dedup_match') as mock_keyword, \
             patch('workmain.database.repositories.task_status_repo.TaskStatusRepository.get_filtered',
                   return_value=today_tasks):
            result = _run_note_dedup_step(
                dry_run=False, target_date=SENTINEL_DATE, non_interactive=True,
            )

        assert result.status == EodStepStatus.COMPLETED
        assert 'failed (sentinel)' in capsys.readouterr().out
        mock_keyword.assert_not_called()


# ---------------------------------------------------------------------------
# SlackEodManager — CONTROL_RESUME retry + mid-flight guard
# (Gate 5 §5.3/§5.3a — no prior automated coverage; manually verified at
# runtime during Gate 5 close-out, formalized here)
# ---------------------------------------------------------------------------

class TestControlResumeRetries:
    """CONTROL_RESUME retries the current step — it does not skip it."""

    def _manager_with_session(self, tmp_path):
        from workmain.daemon.conversation_state import ConversationStore
        from workmain.integrations.slack.slack_eod import (
            SlackEodManager,
            SlackEodSession,
        )
        client = MagicMock()
        daemon = MagicMock()
        store = ConversationStore(path=tmp_path / 'conversation_state.json')
        manager = SlackEodManager(client, daemon, store)
        session = SlackEodSession(
            user_id='U1', channel_id='D1', target_date=SENTINEL_DATE,
            steps=[
                {'key': 'review', 'num': '1/2', 'desc': 'Review', 'runner': MagicMock()},
                {'key': 'report', 'num': '2/2', 'desc': 'Report', 'runner': MagicMock()},
            ],
            current_step_idx=0, paused=True, completed=[], skipped=[],
        )
        store.save_session(session)
        return manager, session, client

    def test_resume_does_not_append_to_skipped(self, tmp_path):
        manager, session, client = self._manager_with_session(tmp_path)
        with patch.object(manager, '_advance_step') as mock_advance:
            manager.handle_reply('U1', 'resume')
        assert session.skipped == []
        assert session.current_step_idx == 0  # unchanged — retry, not advance
        mock_advance.assert_called_once_with(session)

    def test_resume_unsets_paused(self, tmp_path):
        manager, session, client = self._manager_with_session(tmp_path)
        with patch.object(manager, '_advance_step'):
            manager.handle_reply('U1', 'resume')
        assert session.paused is False

    def test_skip_still_advances_and_records_skipped(self, tmp_path):
        """Contrast case — CONTROL_SKIP still advances current_step_idx and
        records the step key, unlike CONTROL_RESUME."""
        manager, session, client = self._manager_with_session(tmp_path)
        with patch.object(manager, '_advance_step'):
            manager.handle_reply('U1', 'skip')
        assert session.skipped == ['review']
        assert session.current_step_idx == 1


class TestHandleReplyMidFlightGuard:
    """§5.3a: CONTROL_SKIP/CONFIRM/RESUME are rejected with a 'still
    working' reply while session.paused is False (long-running step in
    flight); CONTROL_STOP is unaffected by the guard."""

    def _manager_with_running_session(self, tmp_path):
        from workmain.daemon.conversation_state import ConversationStore
        from workmain.integrations.slack.slack_eod import (
            SlackEodManager,
            SlackEodSession,
        )
        client = MagicMock()
        daemon = MagicMock()
        store = ConversationStore(path=tmp_path / 'conversation_state.json')
        manager = SlackEodManager(client, daemon, store)
        session = SlackEodSession(
            user_id='U1', channel_id='D1', target_date=SENTINEL_DATE,
            steps=[{'key': 'task_match', 'num': '1/1', 'desc': 'Task match', 'runner': MagicMock()}],
            current_step_idx=0, paused=False, completed=[], skipped=[],
        )
        session._cancel_event = threading.Event()
        store.save_session(session)
        return manager, session, client

    def test_skip_blocked_while_not_paused(self, tmp_path):
        manager, session, client = self._manager_with_running_session(tmp_path)
        manager.handle_reply('U1', 'skip')
        assert session.skipped == []
        assert session.current_step_idx == 0
        client.post_message.assert_called_once()
        assert 'still working' in client.post_message.call_args[0][1].lower()

    def test_confirm_blocked_while_not_paused(self, tmp_path):
        manager, session, client = self._manager_with_running_session(tmp_path)
        manager.handle_reply('U1', 'yes')
        assert session.completed == []
        assert session.current_step_idx == 0

    def test_resume_blocked_while_not_paused(self, tmp_path):
        manager, session, client = self._manager_with_running_session(tmp_path)
        with patch.object(manager, '_advance_step') as mock_advance:
            manager.handle_reply('U1', 'resume')
        mock_advance.assert_not_called()

    def test_stop_not_blocked_while_running(self, tmp_path):
        """CONTROL_STOP is deliberately excluded from the guard union —
        cancellation must work regardless of paused state."""
        manager, session, client = self._manager_with_running_session(tmp_path)
        manager.handle_reply('U1', 'stop')
        assert not manager.has_session('U1')
        assert session._cancel_event.is_set()


# Distinct from the module's SENTINEL_DATE.
GATE1_SENTINEL_DATE = date(2098, 11, 3)


def _seed_active_client(db_session: Session) -> None:
    """Seed a flagged client, so the weekly step finds an active client."""
    db_session.add(Client(name='Sentinel EOD Active Client 2098', is_active=True))
    db_session.commit()


class TestReportReviewStepCollapse:
    """Item #61 Gate 1 (Design Rules 1-2) — collapsed _run_report_review_step,
    exercised through its two public thin wrappers. Covers G2's re-review
    behavior (daily and weekly), the G1 no-active-client guard (weekly
    only), and the daily-fatal/weekly-non-fatal generation-error split
    (generation_error_fatal).
    """

    def _seed(self, db_session, report_type, status, report_date=GATE1_SENTINEL_DATE,
              content='Sentinel content for Item 61 Gate 1 tests.'):
        r = Report(
            report_type=report_type,
            report_date=report_date,
            content=content,
            status=status,
        )
        db_session.add(r)
        db_session.commit()
        db_session.refresh(r)
        return r

    # --- G2: existing confirmed/corrected report re-opens for review ---

    def test_daily_g2_existing_confirmed_report_skips_generation_and_reviews(self, db_session):
        self._seed(db_session, 'daily_internal', 'confirmed')
        with patch('workmain.workflows.eod_workflow._is_interactive', return_value=True), \
             patch('workmain.workflows.eod_workflow.run_workmain') as mock_run, \
             patch('workmain.workflows.eod_workflow._prompt_choice', return_value='s'):
            result = _run_report_step(dry_run=False, target_date=GATE1_SENTINEL_DATE)
        mock_run.assert_not_called()
        assert result.status == EodStepStatus.COMPLETED

    def test_weekly_g2_existing_corrected_report_skips_generation_and_reviews(self, db_session):
        self._seed(db_session, 'weekly_client', 'corrected')
        _seed_active_client(db_session)
        with patch('workmain.workflows.eod_workflow._is_interactive', return_value=True), \
             patch('workmain.workflows.eod_workflow.run_workmain') as mock_run, \
             patch('workmain.workflows.eod_workflow._prompt_choice', return_value='s'):
            result = _run_weekly_report_step(dry_run=False, target_date=GATE1_SENTINEL_DATE)
        mock_run.assert_not_called()
        assert result.status == EodStepStatus.COMPLETED

    def test_g2_confirmed_report_on_different_date_does_not_short_circuit(self, db_session):
        """G2 matches the exact date only — a confirmed report on a
        different date must not suppress generation for target_date."""
        self._seed(db_session, 'daily_internal', 'confirmed',
                    report_date=date(2098, 11, 4))
        with patch('workmain.workflows.eod_workflow._is_interactive', return_value=True), \
             patch('workmain.workflows.eod_workflow.run_workmain',
                   return_value=WorkmainRun(returncode=0)) as mock_run, \
             patch('workmain.workflows.eod_workflow._prompt_choice', return_value='s'):
            _run_report_step(dry_run=False, target_date=GATE1_SENTINEL_DATE)
        mock_run.assert_called_once()

    def test_g2_non_interactive_confirmed_report_returns_completed_no_menu(self, db_session):
        """AC5 — Slack EOD (surface #5) non-interactive path is unaffected:
        still returns COMPLETED with no menu when a confirmed report
        already exists for the exact date."""
        self._seed(db_session, 'daily_internal', 'confirmed')
        with patch('workmain.workflows.eod_workflow._is_interactive', return_value=False), \
             patch('workmain.workflows.eod_workflow.run_workmain') as mock_run, \
             patch('workmain.workflows.eod_workflow._prompt_choice') as mock_choice:
            result = _run_report_step(dry_run=False, target_date=GATE1_SENTINEL_DATE)
        mock_run.assert_not_called()
        mock_choice.assert_not_called()
        assert result.status == EodStepStatus.COMPLETED
        assert 'already confirmed' in result.message

    # --- G1 (weekly-only, unchanged): no active client skips entirely ---

    def test_weekly_g1_no_active_client_skips_without_generating(self, db_session: Session) -> None:
        ClientRepository(db_session).clear_active()
        with patch('workmain.workflows.eod_workflow.run_workmain') as mock_run:
            result = _run_weekly_report_step(dry_run=False, target_date=GATE1_SENTINEL_DATE)
        mock_run.assert_not_called()
        assert result.status == EodStepStatus.COMPLETED

    # --- generation_error_fatal split (daily fatal / weekly non-fatal) ---

    def test_daily_generation_error_always_fatal(self):
        """generation_error_fatal=True — daily FAILED even when
        interactive (unchanged from pre-collapse behavior)."""
        with patch('workmain.workflows.eod_workflow._is_interactive', return_value=True), \
             patch('workmain.workflows.eod_workflow.run_workmain',
                   side_effect=OSError('boom')):
            result = _run_report_step(dry_run=False, target_date=GATE1_SENTINEL_DATE)
        assert result.status == EodStepStatus.FAILED

    def test_weekly_generation_error_non_fatal_when_interactive(self, db_session: Session) -> None:
        """generation_error_fatal=False — weekly stays COMPLETED
        ("non-fatal in CLI") interactively (unchanged)."""
        _seed_active_client(db_session)
        with patch('workmain.workflows.eod_workflow._is_interactive', return_value=True), \
             patch('workmain.workflows.eod_workflow.run_workmain',
                   side_effect=OSError('boom')):
            result = _run_weekly_report_step(dry_run=False, target_date=GATE1_SENTINEL_DATE)
        assert result.status == EodStepStatus.COMPLETED

    def test_weekly_generation_error_fatal_when_non_interactive(self, db_session: Session) -> None:
        _seed_active_client(db_session)
        with patch('workmain.workflows.eod_workflow._is_interactive', return_value=False), \
             patch('workmain.workflows.eod_workflow.run_workmain',
                   side_effect=OSError('boom')):
            result = _run_weekly_report_step(dry_run=False, target_date=GATE1_SENTINEL_DATE)
        assert result.status == EodStepStatus.FAILED

    # --- AC1: both wrappers delegate to the same shared implementation ---

    def test_wrappers_delegate_to_shared_implementation(self):
        import inspect

        from workmain.workflows import eod_workflow
        daily_src = inspect.getsource(eod_workflow._run_report_step)
        weekly_src = inspect.getsource(eod_workflow._run_weekly_report_step)
        assert '_run_report_review_step' in daily_src
        assert '_run_report_review_step' in weekly_src


class TestReportReviewStepEditBranch:
    """Item #61 Gate 2 (Design Rules 3-4) — the shared [e]dit branch now
    routes through workmain.utils.editor.edit_in_editor() and a single
    ReportsRepository.apply_correction() call instead of setting fields
    directly and calling set_correction_note() separately.
    """

    def _seed(self, db_session, report_type, status='unconfirmed', report_date=GATE1_SENTINEL_DATE,
              content='Original content for Item 61 Gate 2 edit-branch tests.'):
        r = Report(report_type=report_type, report_date=report_date,
                          content=content, status=status)
        db_session.add(r)
        db_session.commit()
        db_session.refresh(r)
        return r

    def test_daily_edit_branch_applies_correction_with_note(self, db_session):
        report = self._seed(db_session, 'daily_internal')
        with patch('workmain.workflows.eod_workflow._is_interactive', return_value=True), \
             patch('workmain.workflows.eod_workflow.run_workmain',
                   return_value=WorkmainRun(returncode=0)), \
             patch('workmain.workflows.eod_workflow._prompt_choice', return_value='e'), \
             patch('workmain.workflows.eod_workflow._prompt_raw', return_value='Fixed a typo'), \
             patch('workmain.workflows.eod_workflow.edit_in_editor',
                   return_value='Edited via EOD.') as mock_edit:
            result = _run_report_step(dry_run=False, target_date=GATE1_SENTINEL_DATE)
        assert result.status == EodStepStatus.COMPLETED
        mock_edit.assert_called_once()
        db_session.refresh(report)
        assert report.corrected_content == 'Edited via EOD.'
        assert report.status == 'corrected'
        assert report.correction_note == 'Fixed a typo'

    def test_weekly_edit_branch_no_note_leaves_correction_note_unset(self, db_session):
        report = self._seed(db_session, 'weekly_client')
        _seed_active_client(db_session)
        with patch('workmain.workflows.eod_workflow._is_interactive', return_value=True), \
             patch('workmain.workflows.eod_workflow.run_workmain',
                   return_value=WorkmainRun(returncode=0)), \
             patch('workmain.workflows.eod_workflow._prompt_choice', return_value='e'), \
             patch('workmain.workflows.eod_workflow._prompt_raw', return_value=''), \
             patch('workmain.workflows.eod_workflow.edit_in_editor',
                   return_value='Edited weekly via EOD.'):
            result = _run_weekly_report_step(dry_run=False, target_date=GATE1_SENTINEL_DATE)
        assert result.status == EodStepStatus.COMPLETED
        db_session.refresh(report)
        assert report.corrected_content == 'Edited weekly via EOD.'
        assert report.status == 'corrected'
        assert report.correction_note is None

    def test_edit_no_changes_detected_leaves_status_unchanged(self, db_session):
        content = 'Unchanged content.'
        report = self._seed(db_session, 'daily_internal', content=content)
        with patch('workmain.workflows.eod_workflow._is_interactive', return_value=True), \
             patch('workmain.workflows.eod_workflow.run_workmain',
                   return_value=WorkmainRun(returncode=0)), \
             patch('workmain.workflows.eod_workflow._prompt_choice', return_value='e'), \
             patch('workmain.workflows.eod_workflow.edit_in_editor', return_value=content):
            result = _run_report_step(dry_run=False, target_date=GATE1_SENTINEL_DATE)
        assert result.status == EodStepStatus.COMPLETED
        db_session.refresh(report)
        assert report.status == 'unconfirmed'
        assert report.corrected_content is None


class TestReportReviewStepConfirmBranch:
    """Issue #167 — the [c]onfirm branch writes through
    ReportsRepository.confirm, the one confirm rule: a confirmed or corrected
    report is left unchanged.
    """

    def _seed(self, db_session, status):
        r = Report(report_type='daily_internal', report_date=GATE1_SENTINEL_DATE,
                   content='Original content for Issue 167 confirm-branch tests.',
                   status=status)
        db_session.add(r)
        db_session.commit()
        db_session.refresh(r)
        return r

    def _confirm(self, db_session, status):
        report = self._seed(db_session, status)
        before = report.updated_at
        real = ReportsRepository.confirm
        with patch('workmain.workflows.eod_workflow._is_interactive', return_value=True), \
             patch('workmain.workflows.eod_workflow.run_workmain',
                   return_value=WorkmainRun(returncode=0)), \
             patch('workmain.workflows.eod_workflow._prompt_choice',
                   return_value='c') as mock_choice, \
             patch.object(ReportsRepository, 'confirm', autospec=True,
                          side_effect=real) as spy:
            result = _run_report_step(dry_run=False, target_date=GATE1_SENTINEL_DATE)
        assert result.status == EodStepStatus.COMPLETED
        mock_choice.assert_called_once()
        spy.assert_called_once_with(ANY, report.id)
        db_session.refresh(report)
        return report, before

    def test_confirm_sets_unconfirmed_report_confirmed(self, db_session):
        report, before = self._confirm(db_session, 'unconfirmed')
        assert report.status == 'confirmed'
        assert report.updated_at > before

    def test_confirm_leaves_confirmed_report_unchanged(self, db_session):
        report, before = self._confirm(db_session, 'confirmed')
        assert report.status == 'confirmed'
        assert report.updated_at == before

    def test_confirm_leaves_corrected_report_unchanged(self, db_session):
        report, before = self._confirm(db_session, 'corrected')
        assert report.status == 'corrected'
        assert report.updated_at == before


class TestSubprocessHardening:
    """EOD subprocess hardening (Issue #94) — a timeout always fails the step
    (DR7); a non-zero exit keeps each site's existing policy, except step 1
    (condense), which fails the step (issue #148, DR14).
    """

    def _run_condense(self, run_result):
        fake_mtg = MagicMock(id=1, title='Fake Meeting', condensed_summary=None,
                             start_time=datetime(2099, 1, 1, 10, 0))
        repo = MagicMock()
        repo.get_by_date.return_value = [fake_mtg]
        repo.get_note_count.return_value = 3
        with patch('workmain.workflows.eod_workflow.get_db'), \
             patch('workmain.workflows.eod_workflow.MeetingsRepository', return_value=repo), \
             patch('workmain.workflows.eod_workflow._confirm', return_value=True), \
             patch('workmain.workflows.eod_workflow.run_workmain',
                   return_value=run_result) as m:
            result = _run_condense_step(dry_run=False, target_date=date(2099, 1, 1))
        return result, m

    # --- AC3.1 / AC3.2: a timeout returns FAILED with the timeout named ---

    def test_condense_timeout_returns_failed(self):
        result, _ = self._run_condense(
            WorkmainRun(returncode=None, timed_out=True, timeout=1800))
        assert result.status == EodStepStatus.FAILED
        assert '1800' in result.error

    def test_review_timeout_returns_failed(self):
        with patch('workmain.workflows.eod_workflow.run_workmain',
                   return_value=WorkmainRun(returncode=None, timed_out=True, timeout=120)), \
             patch('workmain.workflows.eod_workflow._confirm', return_value=True):
            result = _run_review_step(dry_run=False, target_date=date(2026, 4, 27))
        assert result.status == EodStepStatus.FAILED
        assert '120' in result.error

    # --- AC4.1: a non-zero exit at a FAILED site carries captured stderr ---

    # --- AC4.2: a non-zero exit changes no site's existing policy ---

    def test_condense_nonzero_returns_failed(self):
        result, _ = self._run_condense(WorkmainRun(returncode=1, stderr='boom'))
        assert result.status == EodStepStatus.FAILED
        assert 'boom' in result.error

    def test_review_nonzero_policy_unchanged_continues(self):
        with patch('workmain.workflows.eod_workflow.run_workmain',
                   return_value=WorkmainRun(returncode=1, stderr='boom')), \
             patch('workmain.workflows.eod_workflow._confirm', return_value=True):
            result = _run_review_step(dry_run=False, target_date=date(2026, 4, 27))
        assert result.status == EodStepStatus.COMPLETED

    def test_sync_retry_nonzero_policy_unchanged_continues(self):
        with patch('workmain.workflows.eod_workflow.run_workmain',
                   return_value=WorkmainRun(returncode=1, stderr='conflict')) as m, \
             patch('workmain.workflows.eod_workflow._prompt_choice', return_value='r'):
            result = _run_sync_step(dry_run=False, target_date=date(2099, 1, 1))
        assert result.status == EodStepStatus.COMPLETED
        assert m.call_count == 2


class TestClockifyCallSites:
    """The EOD steps that run a clockify command as a child process handle the
    exit 3 the converted commands produce on a Clockify API failure (#202)."""

    def test_e1_sync_step_exit_3_asks_to_continue_and_carries_the_error_line(self):
        stderr = "Error: 1 of 2 entries were not pushed to Clockify\n"
        with patch('workmain.workflows.eod_workflow.run_workmain',
                   return_value=WorkmainRun(returncode=3, stderr=stderr)) as m, \
             patch('workmain.workflows.eod_workflow._prompt_choice', return_value='y'):
            result = _run_sync_step(dry_run=False, target_date=date(2099, 1, 1))
        assert result.status == EodStepStatus.COMPLETED
        assert "Error: 1 of 2 entries were not pushed to Clockify" in result.message
        assert m.call_count == 1

    def test_e2_clockify_step_exit_3_can_be_skipped_when_interactive(self):
        with patch('workmain.workflows.eod_workflow.run_workmain',
                   return_value=WorkmainRun(returncode=3, stderr="Error: x\n")), \
             patch('workmain.workflows.eod_workflow._is_interactive', return_value=True), \
             patch('workmain.workflows.eod_workflow._prompt_choice', return_value='s'):
            result = _run_clockify_step(dry_run=False, target_date=date(2099, 1, 1))
        assert result.status == EodStepStatus.COMPLETED

    def test_e3_clockify_step_exit_3_fails_the_step_when_not_interactive(self):
        stderr = "Error: Clockify request failed: 401\n"
        with patch('workmain.workflows.eod_workflow.run_workmain',
                   return_value=WorkmainRun(returncode=3, stderr=stderr)), \
             patch('workmain.workflows.eod_workflow._is_interactive', return_value=False):
            result = _run_clockify_step(dry_run=False, target_date=date(2099, 1, 1))
        assert result.status == EodStepStatus.FAILED
        assert "exit code 3" in result.error
        assert "Error: Clockify request failed: 401" in result.error


class TestEmailStepService:
    """Step 4b saves the daily draft in process through email_service."""

    @staticmethod
    def _saved(tmp_path, to=("a@test.invalid",), cc=()):
        draft = EmailDraft(
            template="daily_internal", subject="Daily Report", to=to, cc=cc,
            report_date=date(2099, 1, 1), content="body",
        )
        return SavedDraft(draft=draft, path=tmp_path / "daily_internal_20990101_120000.txt")

    def test_t10_step_saves_the_draft_in_process(self, tmp_path):
        reports = tmp_path / "reports"
        drafts = tmp_path / "email"
        reports.mkdir()
        (reports / "daily_internal_2099-01-01.md").write_text("report body text", encoding="utf-8")
        step = next(s for s in get_step_sequence(0, []) if s['key'] == 'email')

        with patch.object(email_service, "REPORTS_DIR", reports), \
             patch.object(email_service, "EMAIL_DIR", drafts), \
             patch('workmain.workflows.eod_workflow.run_workmain', side_effect=AssertionError), \
             patch('workmain.workflows.eod_workflow._is_interactive', return_value=False):
            result = run_step(step, dry_run=False, target_date=date(2099, 1, 1), non_interactive=True)

        assert result.status == EodStepStatus.COMPLETED
        files = list(drafts.iterdir())
        assert len(files) == 1
        assert "report body text" in files[0].read_text(encoding="utf-8")
        assert str(files[0]) in result.message

    def test_t11_non_interactive_failure_carries_the_error(self):
        with patch.object(email_service, "save_draft", autospec=True,
                          side_effect=NoReportFoundError("daily_internal")), \
             patch('workmain.workflows.eod_workflow._is_interactive', return_value=False):
            result = _run_email_step(dry_run=False, target_date=date(2099, 1, 1))

        assert result.status == EodStepStatus.FAILED
        assert "No report found for template 'daily_internal'" in result.error

    def test_t12_interactive_retry_then_skip_completes(self, capsys):
        with patch.object(email_service, "save_draft", autospec=True,
                          side_effect=NoReportFoundError("daily_internal")) as save, \
             patch('workmain.workflows.eod_workflow._is_interactive', return_value=True), \
             patch('workmain.workflows.eod_workflow._prompt_choice', return_value='r'):
            result = _run_email_step(dry_run=False, target_date=date(2099, 1, 1))

        assert result.status == EodStepStatus.COMPLETED
        assert save.call_count == 2
        assert "Retry failed" in capsys.readouterr().out

    def test_t13_message_names_missing_recipients(self, tmp_path):
        saved = self._saved(tmp_path, to=(), cc=())
        with patch.object(email_service, "save_draft", autospec=True, return_value=saved):
            result = _run_email_step(dry_run=False, target_date=date(2099, 1, 1))

        assert result.status == EodStepStatus.COMPLETED
        assert str(saved.path) in result.message
        assert "no recipients assigned" in result.message

    def test_t14_weekly_step_fails_on_exit_1(self):
        run = WorkmainRun(
            returncode=1,
            stderr="Error: No report found for template 'weekly_client'. Generate one first: workmain reports save weekly_client",
        )
        with patch('workmain.workflows.eod_workflow.run_workmain', return_value=run), \
             patch('workmain.workflows.eod_workflow._is_interactive', return_value=False):
            result = _run_weekly_email_step(dry_run=False, target_date=date(2099, 1, 2))

        assert result.status == EodStepStatus.FAILED
        assert "No report found" in result.error


# ---------------------------------------------------------------------------
# Issue #148 Step 4 — the report and condense steps report what happened
# ---------------------------------------------------------------------------

class TestReportStepOutcome:
    """DR9 (EOD message), DR11 — AC3.4, AC3.5, AC6.1 (c), AC6.7."""

    def _seed(self, db_session, metadata):
        r = Report(
            report_type='daily_internal', report_date=GATE1_SENTINEL_DATE,
            content='Sentinel body', status='unconfirmed', report_metadata=metadata,
        )
        db_session.add(r)
        db_session.commit()
        db_session.refresh(r)

    def _reports_save_run(self, tmp_path):
        """The WorkmainRun that 'reports save daily_internal' really produces
        when the only provider's reply is cut off (§6 fixture rule)."""
        from click.testing import CliRunner

        from tests.mocks.stub_providers import cut_off, stubbed_manager
        from workmain.ai import provider_manager as pm_module
        from workmain.ai.base_provider import ProviderType
        from workmain.cli.commands.reports import reports

        manager = stubbed_manager(
            tmp_path, {'gemini': cut_off(ProviderType.GEMINI)},
            routing={"daily_internal": ("gemini", None)},
        )
        with patch.object(pm_module, '_provider_manager_instance', manager):
            result = CliRunner(mix_stderr=False).invoke(
                reports, ['save', 'daily_internal', '--date', GATE1_SENTINEL_DATE.isoformat()])
        return WorkmainRun(returncode=result.exit_code, stderr=result.stderr)

    def test_non_interactive_failure_carries_cli_refusal_on_one_line(self, tmp_path):
        """AC3.4."""
        run = self._reports_save_run(tmp_path)
        assert run.returncode != 0
        with patch('workmain.workflows.eod_workflow._is_interactive', return_value=False), \
             patch('workmain.workflows.eod_workflow.run_workmain', return_value=run):
            result = _run_report_step(dry_run=False, target_date=GATE1_SENTINEL_DATE)
        assert result.status == EodStepStatus.FAILED
        assert 'daily_internal' in result.error
        assert '16000' in result.error
        assert 'report_types.daily_internal.max_tokens' in result.error
        assert len(result.error.splitlines()) == 1

    def test_interactive_skip_after_failure_returns_failed(self):
        """AC3.5."""
        run = WorkmainRun(returncode=3, stderr='Error: cut off at 16000')
        with patch('workmain.workflows.eod_workflow._is_interactive', return_value=True), \
             patch('workmain.workflows.eod_workflow.run_workmain', return_value=run), \
             patch('workmain.workflows.eod_workflow._prompt_choice', return_value='s'), \
             patch('builtins.print') as printed:
            result = _run_report_step(dry_run=False, target_date=GATE1_SENTINEL_DATE)
        assert result.status == EodStepStatus.FAILED
        assert 'cut off at 16000' in result.error
        assert 'unconfirmed' not in ' '.join(str(c) for c in printed.call_args_list)

    def test_interactive_failed_retry_returns_failed_with_cause(self):
        """AC3.5."""
        run = WorkmainRun(returncode=3, stderr='Error: first')
        retry = WorkmainRun(returncode=3, stderr='Error: retry cut off at 16000')
        with patch('workmain.workflows.eod_workflow._is_interactive', return_value=True), \
             patch('workmain.workflows.eod_workflow.run_workmain', side_effect=[run, retry]), \
             patch('workmain.workflows.eod_workflow._prompt_choice', return_value='r'), \
             patch('builtins.print') as printed:
            result = _run_report_step(dry_run=False, target_date=GATE1_SENTINEL_DATE)
        assert result.status == EodStepStatus.FAILED
        assert 'retry cut off at 16000' in result.error
        assert 'unconfirmed' not in ' '.join(str(c) for c in printed.call_args_list)

    def test_non_interactive_message_names_provider_and_fallback_reason(self, db_session):
        """AC6.1 (c)."""
        self._seed(db_session, {
            'ai_provider': 'claude',
            'fallback_reason': 'claude answered daily_internal because gemini failed: cut off',
        })
        with patch('workmain.workflows.eod_workflow._is_interactive', return_value=False), \
             patch('workmain.workflows.eod_workflow.run_workmain',
                   return_value=WorkmainRun(returncode=0)):
            result = _run_report_step(dry_run=False, target_date=GATE1_SENTINEL_DATE)
        assert result.status == EodStepStatus.COMPLETED
        assert 'generated by claude' in result.message
        assert 'because gemini failed' in result.message

    def test_non_interactive_zero_exit_with_no_row_fails(self):
        """AC6.7."""
        with patch('workmain.workflows.eod_workflow._is_interactive', return_value=False), \
             patch('workmain.workflows.eod_workflow.run_workmain',
                   return_value=WorkmainRun(returncode=0)):
            result = _run_report_step(dry_run=False, target_date=GATE1_SENTINEL_DATE)
        assert result.status == EodStepStatus.FAILED
        assert 'Daily' in result.error
        assert GATE1_SENTINEL_DATE.isoformat() in result.error


class TestCondenseStepOutcome:
    """DR9 (EOD condense), DR14 — AC3.8, AC6.8, through the real command."""

    def _condense_run(self, db_session, tmp_path, stubs):
        """The WorkmainRun 'meetings condense' really produces for these stubs."""
        from click.testing import CliRunner

        from tests.mocks.stub_providers import stubbed_manager
        from workmain.ai import provider_manager as pm_module
        from workmain.cli.commands.meetings import meetings
        from workmain.database.models import Meeting

        meeting = Meeting(
            title='Sentinel Eod Condense 2099', start_time=datetime(2099, 6, 4, 9, 0),
            end_time=datetime(2099, 6, 4, 9, 30), is_recurring=False,
        )
        db_session.add(meeting)
        db_session.commit()
        db_session.refresh(meeting)
        NotesRepository(db_session).create(
            content='Discussed', tags=['client-report'], meeting_id=meeting.id,
            source='meeting', created_at=datetime(2099, 6, 4, 9, 0),
        )
        manager = stubbed_manager(tmp_path, stubs, {"note_condensation": ("gemini", "claude")})
        with patch.object(pm_module, '_provider_manager_instance', manager):
            result = CliRunner(mix_stderr=False).invoke(meetings, ['condense', str(meeting.id)])
        return WorkmainRun(returncode=result.exit_code, stderr=result.stderr)

    def _step(self, titles, runs):
        fakes = [
            MagicMock(id=i, title=t, condensed_summary=None,
                      start_time=datetime(2099, 1, 1, 10, 0))
            for i, t in enumerate(titles, 1)
        ]
        repo = MagicMock()
        repo.get_by_date.return_value = fakes
        repo.get_note_count.return_value = 3
        with patch('workmain.workflows.eod_workflow.get_db'), \
             patch('workmain.workflows.eod_workflow.MeetingsRepository', return_value=repo), \
             patch('workmain.workflows.eod_workflow._confirm', return_value=True), \
             patch('workmain.workflows.eod_workflow._is_interactive', return_value=False), \
             patch('workmain.workflows.eod_workflow.run_workmain',
                   side_effect=runs) as run_workmain:
            result = _run_condense_step(dry_run=False, target_date=date(2099, 1, 1))
        return result, run_workmain

    def test_refused_condensation_fails_step_and_still_condenses_the_rest(self, db_session, tmp_path):
        """AC3.8."""
        from tests.mocks.stub_providers import cut_off
        from workmain.ai.base_provider import ProviderType
        refused = self._condense_run(db_session, tmp_path, {
            'gemini': cut_off(ProviderType.GEMINI), 'claude': cut_off(ProviderType.CLAUDE),
        })
        result, run_workmain = self._step(
            ['First Meeting', 'Second Meeting'], [refused, WorkmainRun(returncode=0)])
        assert run_workmain.call_count == 2
        assert result.status == EodStepStatus.FAILED
        assert 'First Meeting' in result.error
        assert 'note_condensation' in result.error
        assert '4000' in result.error
        assert 'Second Meeting' not in result.error

    def test_recovered_fallback_is_reported_in_the_step_message(self, db_session, tmp_path):
        """AC6.8."""
        from tests.mocks.stub_providers import complete, cut_off
        from workmain.ai.base_provider import ProviderType
        recovered = self._condense_run(db_session, tmp_path, {
            'gemini': cut_off(ProviderType.GEMINI),
            'claude': complete(ProviderType.CLAUDE, content='Recovered summary'),
        })
        assert recovered.returncode == 0
        result, _ = self._step(['Only Meeting'], [recovered])
        assert result.status == EodStepStatus.COMPLETED
        assert "'Only Meeting'" in result.message
        assert 'claude answered note_condensation because gemini failed' in result.message
        assert len(result.message.splitlines()) == 1


class TestTaskMatchStepDatabaseFailure:
    """A database failure inside the step is reported, not raised."""

    def test_database_failure_in_the_step_reports_and_continues(
        self, tmp_path, monkeypatch, capsys
    ):
        monkeypatch.setenv('WORKMAIN_STATE_DIR', str(tmp_path))
        _write_cf_state_file(SENTINEL_DATE)

        def failing_get_filtered(self, **kwargs):
            self.session.execute(text('SELECT 1/0'))

        monkeypatch.setattr(TaskStatusRepository, 'get_filtered', failing_get_filtered)

        result = _run_task_match_step(
            dry_run=False, target_date=SENTINEL_DATE, non_interactive=True,
        )

        assert result.status == EodStepStatus.COMPLETED
        assert 'Task match step failed' in capsys.readouterr().out


_RECORD_FAILURE_LINE = (
    "✗ Entry 7 is in Clockify as cid-7, but recording it failed: boom. "
    "The next push will create it again."
)


class TestRecordFailureReachesTheOperator:
    """A child that exits 0 with a record-failure line on stderr is warning its
    caller: the terminal echoes it and never offers a retry, and the Slack EOD
    path receives it as the step's completion message (#96)."""

    @staticmethod
    def _run(stderr=_RECORD_FAILURE_LINE):
        return WorkmainRun(returncode=0, stderr=stderr)

    def test_t27_sync_step_echoes_the_line_and_offers_no_retry(self, capsys):
        with patch('workmain.workflows.eod_workflow.run_workmain', return_value=self._run()), \
             patch('workmain.workflows.eod_workflow._prompt_choice') as prompt:
            result = _run_sync_step(dry_run=False, target_date=SENTINEL_DATE)

        prompt.assert_not_called()
        assert result.status == EodStepStatus.COMPLETED
        assert _RECORD_FAILURE_LINE in capsys.readouterr().out

    def test_t29_gdocs_step_echoes_the_line_and_completes(self, capsys):
        with patch('workmain.workflows.eod_workflow.run_workmain', return_value=self._run()):
            result = _run_gdocs_step(dry_run=False, target_date=SENTINEL_DATE)

        assert result.status == EodStepStatus.COMPLETED
        assert _RECORD_FAILURE_LINE in capsys.readouterr().out

    @pytest.mark.parametrize('step', [_run_sync_step, _run_gdocs_step, _run_slack_weekly_step],
                             ids=['sync', 'gdocs', 'slack_weekly'])
    def test_t30_to_t32_slack_path_carries_the_line_in_the_message(self, step):
        with patch('workmain.workflows.eod_workflow.run_workmain', return_value=self._run()), \
             patch('workmain.workflows.eod_workflow._is_interactive', return_value=False):
            result = step(dry_run=False, target_date=SENTINEL_DATE)

        assert result.status == EodStepStatus.COMPLETED
        assert _RECORD_FAILURE_LINE in result.message


class TestGDocsCallSite:
    """
    _run_gdocs_step handles each non-zero exit `gdocs upload all` produces.

    Exit 1 is a ServiceValidationError and exit 3 an IntegrationError (#207).
    """

    _STDERR = {
        1: "Error: 1 of 3 Drive uploads failed\n",
        3: "Error: No Google Drive token at /zqv/token.json.\nRun: workmain gdocs auth\n",
    }

    def _step(
        self, code: int, *, interactive: bool, answer: str | None = None
    ) -> tuple[EodStepResult, MagicMock]:
        run = WorkmainRun(returncode=code, stderr=self._STDERR[code])
        with patch('workmain.workflows.eod_workflow.run_workmain', return_value=run), \
             patch('workmain.workflows.eod_workflow._is_interactive', return_value=interactive), \
             patch('workmain.workflows.eod_workflow._prompt_choice',
                   return_value=answer) as prompt:
            result = _run_gdocs_step(dry_run=False, target_date=SENTINEL_DATE)
        return result, prompt

    @pytest.mark.parametrize('code', [1, 3])
    def test_interactive_answered_yes_skips_the_upload_and_completes(
        self, code: int, capsys: pytest.CaptureFixture[str]
    ) -> None:
        result, prompt = self._step(code, interactive=True, answer='y')

        prompt.assert_called_once_with('  Skip Drive upload? [Y/n]', default='y')
        assert result.status == EodStepStatus.COMPLETED
        assert '  Drive upload skipped' in capsys.readouterr().out

    @pytest.mark.parametrize('code', [1, 3])
    def test_interactive_declined_fails_with_the_one_generic_line(
        self, code: int, capsys: pytest.CaptureFixture[str]
    ) -> None:
        result, prompt = self._step(code, interactive=True, answer='n')

        prompt.assert_called_once_with('  Skip Drive upload? [Y/n]', default='y')
        assert result.status == EodStepStatus.FAILED
        assert result.error == 'Drive upload declined by user'
        out = capsys.readouterr().out
        assert '  Fix the error above, then retry eod' in out
        assert 'gdocs auth' not in out.replace(self._STDERR[code], '')

    @pytest.mark.parametrize('code', [1, 3])
    def test_unattended_fails_with_the_childs_stderr_in_the_error(self, code: int) -> None:
        result, prompt = self._step(code, interactive=False)

        prompt.assert_not_called()
        assert result.status == EodStepStatus.FAILED
        assert f'exit code {code}' in result.error
        assert self._STDERR[code].strip() in result.error


class TestSlackWeeklyStepFailure:
    """A failed `slack post weekly` child is a FAILED step unattended and names its exit code."""

    def test_unattended_nonzero_is_failed_with_stderr(self):
        from click.testing import CliRunner

        from workmain.cli.commands.slack import slack
        from workmain.integrations.slack.auth import SlackAuthError

        with patch('workmain.cli.commands.slack.get_token',
                   side_effect=SlackAuthError("SLACK_BOT_TOKEN not set in .env")):
            result = CliRunner(mix_stderr=False).invoke(
                slack, ['post', 'weekly', '-d', '20981012', '--channel', '#t'],
            )
        run = WorkmainRun(returncode=result.exit_code, stderr=result.stderr)

        with patch('workmain.workflows.eod_workflow.run_workmain', return_value=run), \
             patch('workmain.workflows.eod_workflow._is_interactive', return_value=False):
            step = _run_slack_weekly_step(dry_run=False, target_date=SENTINEL_DATE)

        assert step.status == EodStepStatus.FAILED
        assert 'exit code 3' in step.error
        assert 'SLACK_BOT_TOKEN not set' in step.error

    def test_interactive_nonzero_reports_exit_code(self, capsys):
        run = WorkmainRun(returncode=3, stderr='Error: SLACK_BOT_TOKEN not set in .env')
        with patch('workmain.workflows.eod_workflow.run_workmain', return_value=run), \
             patch('workmain.workflows.eod_workflow._is_interactive', return_value=True):
            step = _run_slack_weekly_step(dry_run=False, target_date=SENTINEL_DATE)

        out = capsys.readouterr().out
        assert step.status == EodStepStatus.COMPLETED
        assert 'Slack post weekly exited with code 3' in out
        assert 'user aborted' not in out
