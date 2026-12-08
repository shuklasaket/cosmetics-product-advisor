"""PRD 08 journeys use synthetic preferences and temporary real SQLite only."""

import json
from pathlib import Path

import httpx
import pytest
from streamlit.testing.v1 import AppTest
from test_controller_integration import response
from test_conversation_ui import page_with, submit

from repositories.catalog import migrate
from repositories.preferences import PreferenceRepository
from services.preferences import PreferenceMemory

APP = Path(__file__).resolve().parents[1] / "app.py"


def fresh_page(tmp_path, monkeypatch):
    path = tmp_path / "advisor.db"
    migrate(path)
    monkeypatch.setenv("ADVISOR_DATABASE_PATH", str(path))
    return AppTest.from_file(str(APP)).run(), path


def save(page, finish="matte"):
    page.toggle(key="remember_preferences").set_value(True).run()
    page.selectbox(key="memory_finish").set_value(finish).run()
    page.button(key="save_preferences").click().run()
    assert not page.exception


def test_review_enable_save_edit_and_reopen(tmp_path, monkeypatch):
    page, path = fresh_page(tmp_path, monkeypatch)
    assert not page.toggle(key="remember_preferences").value
    assert PreferenceRepository(path).read() is None
    page.toggle(key="remember_preferences").set_value(True).run()
    assert PreferenceRepository(path).read() is None
    page.selectbox(key="memory_finish").set_value("matte").run()
    assert PreferenceRepository(path).read() is None
    page.button(key="save_preferences").click().run()
    assert not page.exception
    assert PreferenceRepository(path).read().preferred_product_finish == "matte"
    page.selectbox(key="memory_finish").set_value("dewy").run()
    assert PreferenceRepository(path).read().preferred_product_finish == "matte"
    page.button(key="save_preferences").click().run()
    assert PreferenceRepository(path).read().preferred_product_finish == "dewy"
    reopened = AppTest.from_file(str(APP)).run()
    assert reopened.toggle(key="remember_preferences").value
    assert reopened.text_input(key="search_country").value == "India"
    assert reopened.text_input(key="search_currency").value == "INR"
    assert reopened.text_input(key="search_finish").value == "dewy"
    assert any("Saved defaults" in c.value and "dewy" in c.value for c in reopened.caption)


def test_conversation_reuses_default_and_explicit_finish_wins_without_save(tmp_path, monkeypatch):
    def handler(request):
        data = response(request)
        if request.url.path != "/api/chat":
            return data
        body = json.loads(request.content)
        if body["format"]["title"] != "IntakeCandidate":
            return data
        payload = data.json()
        candidate = {"category": "sunscreen", "skin_type": "oily", "budget_inr": "800"}
        if "dewy" in body["messages"][1]["content"]:
            candidate["finish"] = "dewy"
        payload["message"]["content"] = json.dumps(candidate)
        return httpx.Response(200, json=payload)

    page, worker = page_with(tmp_path, monkeypatch, handler)
    save(page)
    assert any("Saved defaults" in c.value and "matte" in c.value for c in page.caption)
    submit(page, worker, "sunscreen oily 800")
    assert worker.session.draft.preferences.finish == "matte"
    submit(page, worker, "sunscreen oily 800 dewy")
    assert worker.session.draft.preferences.finish == "dewy"
    assert (
        PreferenceRepository(worker.settings.database_path).read().preferred_product_finish
        == "matte"
    )
    assert any("Current request finish: dewy" in t.value for t in page.text)
    page.button(key="reset_conversation").click().run()
    submit(page, worker, "sunscreen oily 800 dewy")
    assert worker.session.draft.preferences.finish == "dewy"
    assert (
        PreferenceRepository(worker.settings.database_path).read().preferred_product_finish
        == "matte"
    )


def test_form_override_and_session_clear_keep_only_saved_values(tmp_path, monkeypatch):
    page, path = fresh_page(tmp_path, monkeypatch)
    save(page)
    page = AppTest.from_file(str(APP)).run()
    page.text_input(key="search_finish").set_value("dewy")
    page.text_input(key="search_budget").set_value("523.17")
    page.text_area(key="search_exclusions").set_value("PRIVATE_MEDICAL_SENTINEL_095")
    page.form_submit_button[0].click().run()
    assert page.session_state["active_search_request"].preferences.finish == "dewy"
    assert PreferenceRepository(path).read().preferred_product_finish == "matte"
    page.button(key="clear_current_session").click().run()
    assert not page.exception
    assert page.text_input(key="search_budget").value == ""
    assert page.text_area(key="search_exclusions").value == ""
    assert "active_search_request" not in page.session_state
    assert "active_search_result" not in page.session_state
    assert PreferenceRepository(path).read().preferred_product_finish == "matte"
    reopened = AppTest.from_file(str(APP)).run()
    assert reopened.text_input(key="search_finish").value == "matte"
    assert reopened.text_input(key="search_budget").value == ""
    assert reopened.text_area(key="search_exclusions").value == ""


@pytest.mark.parametrize("operation", ["delete", "disable"])
def test_delete_and_disable_cannot_recover_preferences_in_new_session(
    tmp_path, monkeypatch, operation
):
    page, path = fresh_page(tmp_path, monkeypatch)
    save(page)
    if operation == "delete":
        page.button(key="delete_preferences").click().run()
    else:
        page.toggle(key="remember_preferences").set_value(False).run()
    assert not page.exception
    assert PreferenceRepository(path).read() is None
    reopened = AppTest.from_file(str(APP)).run()
    assert not reopened.toggle(key="remember_preferences").value
    assert reopened.text_input(key="search_finish").value == ""
    assert not any("Saved defaults" in c.value for c in reopened.caption)


@pytest.mark.parametrize("operation", ["save", "delete", "disable"])
def test_storage_failure_is_truthful_preserves_values_and_can_retry(
    tmp_path, monkeypatch, operation
):
    import sqlite3

    page, path = fresh_page(tmp_path, monkeypatch)
    save(page)
    action = "UPDATE" if operation == "save" else "DELETE"
    with sqlite3.connect(path) as con:
        con.execute(
            f"CREATE TRIGGER fail_preferences BEFORE {action} ON local_preferences "
            "BEGIN SELECT RAISE(ABORT, 'PRIVATE_ERROR_095'); END"
        )
    if operation == "save":
        page.selectbox(key="memory_finish").set_value("dewy").run()
        page.button(key="save_preferences").click().run()
    elif operation == "delete":
        page.button(key="delete_preferences").click().run()
    else:
        page.toggle(key="remember_preferences").set_value(False).run()
    assert not page.exception
    assert PreferenceRepository(path).read().preferred_product_finish == "matte"
    displayed = " ".join(t.value for t in page.text)
    assert "could not be completed" in displayed
    assert "PRIVATE_ERROR_095" not in displayed
    assert "Saved preferences were deleted" not in displayed
    with sqlite3.connect(path) as con:
        con.execute("DROP TRIGGER fail_preferences")
    if operation == "save":
        page.button(key="save_preferences").click().run()
        assert PreferenceRepository(path).read().preferred_product_finish == "dewy"
    else:
        page.button(key="delete_preferences").click().run()
        assert PreferenceRepository(path).read() is None


@pytest.mark.parametrize("problem", ["invalid", "missing_table"])
def test_bad_preference_storage_explained_and_conversation_still_runs(
    tmp_path, monkeypatch, problem
):
    import sqlite3

    page, worker = page_with(tmp_path, monkeypatch)
    save(page)
    path = worker.settings.database_path
    with sqlite3.connect(path) as con:
        if problem == "invalid":
            con.execute("PRAGMA ignore_check_constraints=ON")
            con.execute("UPDATE local_preferences SET preferred_product_finish='unsupported'")
        else:
            con.execute("DROP TABLE local_preferences")
    page.run()
    assert not page.exception
    displayed = " ".join(t.value for t in page.text)
    assert ("ignored" if problem == "invalid" else "unavailable") in displayed
    assert not any("Saved defaults" in c.value for c in page.caption)
    submit(page, worker, "sunscreen oily")
    assert worker.snapshot().result.status == "awaiting_input"
    assert any("maximum budget" in t.value for t in page.text)


def test_global_clear_cancels_inflight_work_and_revokes_save_authority(tmp_path, monkeypatch):
    from threading import Event

    entered, release = Event(), Event()

    def blocked(request):
        entered.set()
        assert release.wait(5)
        return response(request)

    page, worker = page_with(tmp_path, monkeypatch, blocked)
    save(page)
    memory = page.session_state["preference_memory"]
    value = memory.get_preferences().preferences
    memory.review_preferences(value)
    authority = memory.record_user_save()
    try:
        page.chat_input[0].set_value("PRIVATE_MEDICAL_SENTINEL_095").run()
        assert entered.wait(5)
        page.button(key="clear_current_session").click().run()
        assert not worker.turns and worker.snapshot().result is None
        assert not page.chat_message
        assert memory.save_preferences(value, action=authority).status == "rejected"
        assert memory.get_preferences().preferences == value
    finally:
        release.set()
        assert worker.wait(5)
    page.run()
    assert worker.snapshot().status == "idle" and worker.snapshot().result is None


def test_unsaved_sensitive_inputs_never_reach_persistent_bytes_or_logs(
    tmp_path, monkeypatch, caplog, capsys
):
    from repositories.catalog import CatalogRepository

    page, path = fresh_page(tmp_path, monkeypatch)
    sentinel = "PRIVATE_MEDICAL_SENTINEL_095"
    page.text_input(key="search_budget").set_value("523.17")
    page.text_area(key="search_exclusions").set_value(sentinel)
    page.text_input(key="search_finish").set_value(sentinel)
    page.form_submit_button[0].click().run()
    save(page)
    CatalogRepository(path).backup()
    page.button(key="clear_current_session").click().run()
    output = capsys.readouterr()
    assert sentinel not in caplog.text + output.out + output.err
    for artifact in tmp_path.rglob("*"):
        if artifact.is_file():
            assert sentinel.encode() not in artifact.read_bytes()
            assert b"523.17" not in artifact.read_bytes()
    assert not dict(page.query_params)
    assert (
        PreferenceMemory(PreferenceRepository(path))
        .save_preferences({"consent": True, "medical": sentinel})
        .status
        == "rejected"
    )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("memory_currency", "EUR"),
        ("memory_country", "Elsewhere"),
        ("memory_finish", "PRIVATE_MEDICAL_SENTINEL_095"),
    ],
)
def test_tampered_widget_values_are_rejected_by_save_handler(tmp_path, monkeypatch, field, value):
    from types import SimpleNamespace

    from ui import preferences

    _, path = fresh_page(tmp_path, monkeypatch)
    memory = PreferenceMemory(PreferenceRepository(path))
    memory.set_enabled(True)
    state = {"memory_currency": "INR", "memory_country": "India", "memory_finish": "matte"}
    state[field] = value
    monkeypatch.setattr(preferences, "st", SimpleNamespace(session_state=state))
    preferences._save(memory)
    assert PreferenceRepository(path).read() is None
    assert "were not saved" in state["memory_notice"]
    assert value not in state["memory_notice"]


def test_corrupt_database_does_not_prevent_opening_session_conversation(tmp_path, monkeypatch):
    from ui import conversation

    monkeypatch.setattr(conversation, "CONVERSATION_UI_ENABLED", True)
    page, path = fresh_page(tmp_path, monkeypatch)
    path.write_bytes(b"synthetic corrupt database")
    page.segmented_control(key="input_mode").set_value("Conversation").run()
    assert not page.exception
    assert page.chat_input
    assert any("storage is unavailable" in t.value for t in page.text)


def test_release_verifier_restarts_real_app_processes():
    from scripts.verify_preference_release import verify_preference_release

    report = verify_preference_release()
    assert report["passed"], report
    assert len(report["stages"]) == 9
    assert report["unauthorized_write_rejected"]
    assert report["persistent_private_bytes_absent"]


def test_release_verifier_reports_timeout_without_child_output(monkeypatch):
    import subprocess

    from scripts import verify_preference_release as verifier

    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired("synthetic", 30, output=b"PRIVATE_MEDICAL_SENTINEL_095")

    monkeypatch.setattr(verifier.subprocess, "run", timeout)
    report = verifier.verify_preference_release()
    assert not report["passed"]
    assert report["stages"] == [{"stage": "fresh-save", "passed": False}]
    assert "PRIVATE_MEDICAL_SENTINEL_095" not in json.dumps(report)
