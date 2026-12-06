"""Isolated synthetic Streamlit demonstration; never point this at a consumer database.

Run from repository root:
uv run --frozen streamlit run evaluation_demo.py --server.address 127.0.0.1
"""

import json
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import streamlit as st

import app
from repositories.catalog import CatalogRepository, migrate
from repositories.reviews import ReviewRepository
from schemas.catalog import CatalogEnvelope
from schemas.ingredient_screening import IngredientRuleSet
from schemas.ranking_scores import ReviewScoringEvidence
from schemas.settings import Settings
from scripts.verify_usage_release import FIXTURE
from services.conversation_worker import ConversationWorker
from services.recommendation_controller import RecommendationController

DEMO_DIR = Path(__file__).resolve().parents[1] / "data/local/prd09-demo"


def demo_main() -> None:
    data = json.loads(FIXTURE.read_text())
    catalog = CatalogEnvelope.model_validate(data["catalog"])
    review = ReviewScoringEvidence.model_validate(data["reviews"])
    rules = IngredientRuleSet.model_validate(data["rules"])
    assessed = datetime.fromisoformat(data["assessed_at"])
    DEMO_DIR.mkdir(parents=True, exist_ok=True)
    path = DEMO_DIR / "synthetic.db"
    if not path.exists():
        migrate(path)
        CatalogRepository(path).save(catalog)
        ReviewRepository(path).replace(review.sample)
    rule_path = DEMO_DIR / "synthetic-rules.json"
    rule_path.write_text(rules.model_dump_json())
    settings = Settings(database_path=path)

    def worker(config: Settings) -> ConversationWorker:
        return ConversationWorker(
            config,
            controller_factory=lambda cfg, callback: RecommendationController(
                cfg, now=lambda: assessed, on_event=callback
            ),
        )

    # These patches exist only in this explicitly synthetic demo process. Production
    # app.py always uses real time, reviewed rules and the configured user database.
    with (
        patch("app.Settings", return_value=settings),
        # Post-generation freshness must compare the same isolated configuration.
        patch("ui.ranking.Settings", return_value=settings),
        patch("ui.ranking.assessment_time", return_value=assessed),
        patch("ui.ranking.RULE_MANIFEST_PATH", rule_path),
        patch("ui.conversation.load_rules", return_value=rules),
        patch("ui.conversation.new_worker", side_effect=worker),
    ):
        st.warning(
            "Synthetic evaluation demo — fictional products/reviews/rules, fixed assessment "
            f"{assessed.isoformat()}. Separate disposable database; no genuine consumer evidence."
        )
        app.main()
