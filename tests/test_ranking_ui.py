"""US-075 synthetic shopper journeys; these are not genuine release evidence."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest
from test_ranking_scores import snapshot

from repositories.catalog import CatalogRepository, migrate

APP = Path(__file__).resolve().parents[1] / "app.py"


def store(count=1, **facts):
    value = snapshot(count, **facts)
    now = datetime.now(UTC)
    value = value.model_copy(
        update={
            "observations": tuple(
                o.model_copy(update={"verified_at": now, "retrieved_at": now})
                for o in value.observations
            )
        }
    )
    path = Path("database/advisor.db")
    migrate(path)
    CatalogRepository(path).save(value)
    return value


def find(page=None, budget="800"):
    page = page or AppTest.from_file(str(APP), default_timeout=15).run()
    page.text_input(key="search_budget").set_value(budget)
    return page.button(key="submit_search").click().run()


@pytest.mark.parametrize("count", [0, 1, 2, 3, 5, 7])
def test_find_shows_truthful_shortlist_and_comparison(count):
    store(count)
    page = find()
    assert not page.exception
    assert "Ranked shortlist" not in [s.value for s in page.subheader]
    cards = [c for c in page.markdown if c.value.startswith("##### **Recommendation ")]
    assert len(cards) == min(5, count)
    if count:
        assert len(page.dataframe) == 1
        assert len(page.dataframe[0].value.columns) == min(5, count) + 1
        text = " ".join(t.value for t in (*page.text, *page.caption))
        for expected in ("₹800.00", "50 ml", "Ingredient evidence", "Affordability", "Unknown"):
            assert expected in text
        assert any("comparative fit" in c.value for c in page.caption)
    else:
        assert any("Edit the inputs" in i.value for i in page.info)


def test_changed_exclusions_and_clear_do_not_reuse_recommendations():
    store()
    page = find()
    assert any(c.value == "##### **Recommendation 1**" for c in page.markdown)
    page.text_area(key="search_exclusions").set_value("Synthetic A")
    page.button(key="submit_search").click().run()
    assert not any(c.value.startswith("##### **Recommendation ") for c in page.markdown)
    assert (
        page.table[0]
        .value["Withheld Products"][0]
        .startswith(r"1\. Synthetic Brand · Synthetic Screen")
    )
    assert not any("personal_exclusion_match" in t.value for t in page.text)
    page.button(key="clear_search").click().run()
    assert "active_search_request" not in page.session_state
    assert not any(c.value.startswith("##### **Recommendation ") for c in page.markdown)


def test_detail_uses_the_same_submitted_exclusions_as_ranking():
    store()
    page = find()
    page.text_area(key="search_exclusions").set_value("Synthetic A")
    page.button(key="submit_search").click().run()
    page.session_state["selected_product_id"] = "synthetic-50ml"
    page.run()
    assert not page.exception
    assert not any(t.key == "screening_avoid_list" for t in page.text_area)
    assert any("Personal exclusion match: Synthetic A" in w.value for w in page.warning)


def test_verification_group_is_separate():
    store(ingredient_declaration=None)
    page = find()
    assert not page.exception
    assert "Requires verification" in page.table[0].value.columns
    assert not any(c.value.startswith("##### **Recommendation ") for c in page.markdown)
    assert (
        page.table[0]
        .value["Requires verification"][0]
        .startswith(r"1\. Synthetic Brand · Synthetic Screen")
    )
    assert not any("incomplete_ingredient_evidence" in t.value for t in page.text)


def test_freshness_rechecked(monkeypatch):
    # An existing successful view cannot survive the critical 90-day boundary.
    from ui import ranking

    store()
    page = find()
    assert any(c.value == "##### **Recommendation 1**" for c in page.markdown)
    monkeypatch.setattr(ranking, "assessment_time", lambda: datetime.now(UTC) + timedelta(days=91))
    page.run()
    assert not any(c.value.startswith("##### **Recommendation ") for c in page.markdown)
    assert (
        page.table[0]
        .value["Requires verification"][0]
        .startswith(r"1\. Synthetic Brand · Synthetic Screen")
    )
    assert not any("stale_price" in t.value for t in page.text)


def test_review_findings_are_sourced_without_ranking_model_calls(monkeypatch):
    from test_ranking_scores import review_evidence

    from repositories.reviews import ReviewRepository
    from schemas.settings import Settings
    from services.review_analysis import AnalysisRun, OllamaAdapter, SamplePlan
    from services.review_validation import cache_key

    store(2)
    evidence = review_evidence()
    repo = ReviewRepository(Path("database/advisor.db"))
    repo.replace(evidence.sample)
    settings = Settings()
    page = find()

    def forbidden(*args, **kwargs):
        raise AssertionError("Ranking dispatched a model call")

    monkeypatch.setattr(OllamaAdapter, "request", forbidden)
    run = AnalysisRun(
        "synthetic-run",
        "completed",
        SamplePlan((), 1, 0, 0, 0),
        (),
        evidence.candidates,
        1,
        1,
        0,
        0,
    )
    identity = cache_key(evidence.sample.reviews, settings.model_dump_json())
    page.session_state["review_run_synthetic-50ml"] = (identity, run)
    page.run()
    assert not page.exception
    table = page.dataframe[0].value
    content = " ".join(table.iloc[:, 1].astype(str))
    assert "analyzed: 1" in content
    assert "lightweight (Single observation)" in content
    # Detailed references and policy weights remain available in collapsed evidence.
    card = page.get_by_key("recommendation_1")
    audit = " ".join(t.value for t in card.expander[0].text)
    assert evidence.sample.reviews[0].source_reference in audit
    assert "50.00 / 100 · weight 0.30" in audit
    # A changed sample cannot reuse an old extraction.
    changed = evidence.sample.model_copy(
        update={
            "reviews": (evidence.sample.reviews[0].model_copy(update={"text": "It is sticky."}),)
        }
    )
    repo.replace(changed)
    page.run()
    assert "analyzed: 0" in " ".join(t.value for t in page.text)
    assert not any("lightweight (Single observation)" in t.value for t in page.text)
    # Matching identity alone never authenticates unsupported model output.
    from dataclasses import replace

    invalid = evidence.candidates[0].model_copy(
        update={
            "findings": (
                evidence.candidates[0]
                .findings[0]
                .model_copy(update={"positive_aspects": ("PRIVATE_SENTINEL",)}),
            )
        }
    )
    page.session_state["review_run_synthetic-50ml"] = (
        cache_key(changed.reviews, settings.model_dump_json()),
        replace(run, candidates=(invalid,)),
    )
    page.run()
    assert not page.exception
    assert any(c.value == "##### **Recommendation 1**" for c in page.markdown)
    assert any("Review findings unavailable or invalid" in i.value for i in page.info)
    assert "PRIVATE_SENTINEL" not in " ".join(t.value for t in page.text)
    page.button(key="clear_search").click().run()
    assert "review_run_synthetic-50ml" not in page.session_state


def test_audit_failure_suppresses_previous_result_and_keeps_catalog(monkeypatch, caplog):
    from repositories.ranking_audit import RankingAuditError, RankingAuditRepository

    original = store()
    page = find()
    assert any(c.value == "##### **Recommendation 1**" for c in page.markdown)

    def fail(*args):
        raise RankingAuditError("PRIVATE_SENTINEL")

    monkeypatch.setattr(RankingAuditRepository, "save", fail)
    page.run()
    assert not page.exception
    assert not any(c.value.startswith("##### **Recommendation ") for c in page.markdown)
    assert not page.dataframe
    assert any("Ranking unavailable" in e.value for e in page.error)
    assert not page.table
    assert "PRIVATE_SENTINEL" not in " ".join(e.value for e in page.error) + caplog.text
    assert CatalogRepository(Path("database/advisor.db")).read() == original


def test_rule_and_policy_changes_are_recomputed_before_display(monkeypatch):
    from test_personal_exclusions import rules

    from schemas.ranking_scores import ScoringPolicy
    from services.ingredient_rules import RuleManifestOutcome, RuleManifestStore
    from ui import ranking

    store()
    page = find()
    next_rules = rules().model_copy(update={"version": "synthetic-next-rules"})
    monkeypatch.setattr(
        RuleManifestStore,
        "refresh",
        lambda *args: RuleManifestOutcome(
            rules=next_rules,
            status="loaded",
            message="",
        ),
    )
    page.run()
    assert any("synthetic-next-rules" in t.value for t in page.text)
    original_rank = ranking.rank_products

    def changed_policy(*args, **kwargs):
        return original_rank(
            *args,
            **kwargs,
            policy=ScoringPolicy().model_copy(
                update={"version": "unsupported-next-policy"},
            ),
        )

    monkeypatch.setattr(ranking, "rank_products", changed_policy)
    page.run()
    assert not page.exception
    assert not page.dataframe
    assert any("Ranking unavailable" in e.value for e in page.error)


def test_catalog_change_and_invalid_resubmit_never_show_old_shortlist():
    store()
    page = find()
    assert any(c.value == "##### **Recommendation 1**" for c in page.markdown)
    # Replace the temporary fixture database to model an operator restoring new evidence.
    Path("database/advisor.db").unlink()
    store(price_paise=80_001)
    page.run()
    assert not page.dataframe
    assert (
        page.table[0]
        .value["Withheld Products"][0]
        .startswith(r"1\. Synthetic Brand · Synthetic Screen")
    )
    assert not any("over_budget" in t.value for t in page.text)
    page.text_input(key="search_budget").set_value("invalid")
    page.button(key="submit_search").click().run()
    assert "active_search_request" not in page.session_state
    assert not page.dataframe
    assert not page.table


def test_private_form_values_never_enter_database_logs_or_url(caplog, capsys):
    from repositories.catalog import connection

    store()
    page = AppTest.from_file(str(APP)).run()
    page.text_area(key="search_exclusions").set_value("PRIVATE_EXCLUSION_SENTINEL")
    page.text_input(key="search_texture").set_value("PRIVATE_TEXTURE_SENTINEL")
    page.text_input(key="search_finish").set_value("PRIVATE_FINISH_SENTINEL")
    page = find(page, budget="713.29")
    assert not page.exception
    with connection(Path("database/advisor.db"), readonly=True) as con:
        payloads = con.execute("SELECT payload FROM ranking_audits").fetchall()
    assert payloads
    output = capsys.readouterr()
    persisted = Path("database/advisor.db").read_bytes().decode(errors="ignore")
    for sentinel in (
        "PRIVATE_EXCLUSION_SENTINEL",
        "PRIVATE_TEXTURE_SENTINEL",
        "PRIVATE_FINISH_SENTINEL",
        "713.29",
    ):
        assert sentinel not in persisted + caplog.text + output.out + output.err
    assert not dict(page.query_params)
