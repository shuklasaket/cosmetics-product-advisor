"""US-099 running app reporting is read-only, recoverable and explicitly redacted."""

from pathlib import Path

from streamlit.testing.v1 import AppTest
from test_usage_reporting import attempt

from repositories.catalog import migrate
from repositories.model_usage import ModelUsageRepository

ROOT = Path(__file__).resolve().parents[1]


def test_usage_navigation_displays_measured_totals_and_download_without_inference(
    tmp_path, monkeypatch
):
    database = tmp_path / "catalog.db"
    migrate(database)
    ModelUsageRepository(database).save(attempt())
    monkeypatch.setenv("ADVISOR_DATABASE_PATH", str(database))
    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=20).run()
    app.segmented_control(key="input_mode").set_value("Usage").run()
    assert not app.exception
    assert any(m.value == "10" for m in app.metric)
    assert any("API expenditure $0" in c.value for c in app.caption)
    assert len(app.get("download_button")) == 1
    assert len(ModelUsageRepository(database).read("run")) == 1


def test_usage_storage_error_is_actionable_not_zero(tmp_path, monkeypatch):
    monkeypatch.setenv("ADVISOR_DATABASE_PATH", str(tmp_path / "absent.db"))
    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=20).run()
    app.segmented_control(key="input_mode").set_value("Usage").run()
    assert not app.exception
    assert any("Usage history unavailable" in e.value for e in app.warning)
    assert not app.metric and not app.get("download_button")


def test_isolated_demo_has_visible_synthetic_boundary_and_frozen_recommendations(
    tmp_path, monkeypatch
):
    import scripts.evaluation_demo as demo

    monkeypatch.setattr(demo, "DEMO_DIR", tmp_path / "demo")
    app = AppTest.from_file(str(ROOT / "evaluation_demo.py"), default_timeout=20).run()
    assert not app.exception
    assert any("Synthetic evaluation demo" in w.value for w in app.warning)
    app.text_input(key="search_budget").set_value("800")
    app.button(key="FormSubmitter:catalog_search-Find products").click().run()
    assert not app.exception
    assert not any(h.value == "Ranked shortlist" for h in app.subheader)
    assert any("Recommendation 1" in c.value for c in app.caption)
    assert (tmp_path / "demo/synthetic.db").exists()


def test_demo_can_publish_explicit_explanations_without_extra_rerun_calls(tmp_path, monkeypatch):
    """US-084: demo settings must agree at the post-generation freshness boundary."""
    from test_explanation_ui import install_model

    import scripts.evaluation_demo as demo

    calls = install_model(monkeypatch)
    monkeypatch.setattr(demo, "DEMO_DIR", tmp_path / "demo")
    page = AppTest.from_file(str(ROOT / "evaluation_demo.py"), default_timeout=5).run()
    page.text_input(key="search_budget").set_value("800")
    page.button(key="FormSubmitter:catalog_search-Find products").click().run()
    assert calls == []
    before = page.dataframe[0].value.copy()
    page.button(key="generate_explanations").click().run()
    assert not page.exception
    assert any("AI explanation validated" in item.value for item in page.info)
    assert before.equals(page.dataframe[0].value)
    assert len(calls) == 1
    page.run()
    assert len(calls) == 1
    assert any("AI explanation validated" in item.value for item in page.info)
