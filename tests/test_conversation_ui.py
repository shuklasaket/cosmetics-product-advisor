"""AppTest uses a real session worker and deterministic synthetic model transport."""

from decimal import Decimal
from pathlib import Path
from threading import Event

import httpx
import pytest
from streamlit.testing.v1 import AppTest
from test_controller_integration import prepare, response
from test_conversation_worker import runner_with, turns
from test_personal_exclusions import rules
from test_ranking_scores import snapshot

from repositories.catalog import CatalogRepository, migrate
from services.conversation_worker import ConversationWorker

APP = Path(__file__).resolve().parents[1] / "app.py"


def page_with(tmp_path, monkeypatch, handler=turns, *, count=1):
    from ui import conversation

    monkeypatch.setattr(conversation, "CONVERSATION_UI_ENABLED", True)
    runner, _, _, _ = prepare(tmp_path, handler=handler, count=count)
    monkeypatch.setenv("ADVISOR_DATABASE_PATH", str(runner.settings.database_path))
    monkeypatch.setenv("ADVISOR_OLLAMA_MODEL", "qwen3:4b")
    monkeypatch.setenv("ADVISOR_EXPLANATION_CONTEXT_TOKENS", "32768")
    worker = ConversationWorker(
        runner.settings, controller_factory=lambda s, cb: runner_with(runner, cb)
    )
    monkeypatch.setattr(conversation, "new_worker", lambda s: worker)
    monkeypatch.setattr(conversation, "load_rules", rules)
    page = AppTest.from_file(str(APP), default_timeout=15).run()
    page.button(key="show_conversation").click().run()
    return page, worker


def submit(page, worker, text):
    page.chat_input[0].set_value(text).run()
    assert worker.wait(5)
    page.run()
    assert not page.exception


def test_ui_clarifies_defaults_corrects_and_shows_actual_trace(tmp_path, monkeypatch):
    page, worker = page_with(tmp_path, monkeypatch)
    assert any("India / INR" in c.value for c in page.caption)
    submit(page, worker, "I need sunscreen for oily skin.")
    assert any("maximum budget" in t.value for t in page.text)
    assert not any("##### **Recommendation 1**" in c.value for c in page.markdown)
    submit(page, worker, "My maximum is INR 800")
    assert worker.snapshot().result.ranking
    assert any("Execution details" in e.label for e in page.expander)
    assert any("catalog-evidence" in str(d.value) for d in page.dataframe)
    submit(page, worker, "Show cheaper options")
    assert worker.snapshot().result.status == "awaiting_input"
    assert not any("##### **Recommendation 1**" in c.value for c in page.markdown)
    submit(page, worker, "600.25")
    assert worker.session.draft.budget_inr == Decimal("600.25")
    old = worker.snapshot().result
    page.run()
    assert worker.snapshot().result == old
    page.button(key="reset_conversation").click().run()
    assert not worker.turns and worker.snapshot().result is None
    assert not page.chat_message
    assert not dict(page.query_params)


def test_ui_cancel_is_responsive_while_model_is_blocked(tmp_path, monkeypatch):
    entered, release = Event(), Event()

    def blocked(req):
        entered.set()
        assert release.wait(5)
        return turns(req)

    page, worker = page_with(tmp_path, monkeypatch, blocked)
    try:
        page.chat_input[0].set_value("I need sunscreen for oily skin").run()
        assert entered.wait(5)
        page.button(key="cancel_conversation").click().run()
        assert any("Cancelled" in i.value for i in page.info)
        assert worker.snapshot().result is None
    finally:
        release.set()
        assert worker.wait(5)
    page.run()
    assert not page.exception
    assert worker.snapshot().result is None


@pytest.mark.parametrize("case", ["completed", "partial", "empty", "failed"])
def test_terminal_ui_outcomes_display_only_validated_current_results(tmp_path, monkeypatch, case):
    def handler(req):
        import json

        if (
            case == "partial"
            and req.url.path == "/api/chat"
            and json.loads(req.content)["format"]["title"] == "ReviewCandidate"
        ):
            return httpx.Response(503)
        return response(req)

    page, worker = page_with(tmp_path, monkeypatch, handler)
    if case in {"empty", "failed"}:
        worker.settings.database_path.unlink()
        if case == "empty":
            migrate(worker.settings.database_path)
            CatalogRepository(worker.settings.database_path).save(snapshot(0))
    submit(page, worker, "sunscreen oily INR 800")
    assert worker.snapshot().result.status == case
    assert any("Controller outcome: " + case in c.value for c in page.caption)
    if case == "empty":
        assert any("No eligible products" in i.value for i in page.info)
    elif case == "failed":
        assert page.error and not any(
            "##### **Recommendation 1**" in c.value for c in page.markdown
        )
    else:
        assert any("##### **Recommendation 1**" in c.value for c in page.markdown)
        assert bool(page.warning) == (case == "partial")
    old = worker.snapshot().result
    page.run()
    assert worker.snapshot().result == old
