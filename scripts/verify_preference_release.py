"""Repeatable preference UI/restart verification on isolated synthetic data only."""

import argparse
import json
import os
import platform
import sqlite3
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from streamlit.testing.v1 import AppTest

from repositories.catalog import CatalogRepository, migrate
from repositories.preferences import PreferenceRepository
from schemas.preferences import SavedPreferences
from services.preferences import PreferenceMemory

ROOT = Path(__file__).resolve().parents[1]
STAGES = (
    "fresh-save",
    "restart-override-clear",
    "failed-write",
    "corrupt",
    "delete",
    "absent",
    "fresh-save",
    "disable",
    "absent",
)
SENTINEL = "SYNTHETIC_PRIVATE_MEDICAL_095"


def _finish(repository: PreferenceRepository) -> str:
    saved = repository.read()
    assert saved is not None
    return saved.preferred_product_finish


def _stage(stage: str, path: Path) -> None:
    """Every invocation is a fresh app process, never the operator's real profile."""
    page = AppTest.from_file(str(ROOT / "app.py")).run()
    repository = PreferenceRepository(path)
    if stage == "fresh-save":
        assert not page.toggle(key="remember_preferences").value
        assert repository.read() is None
        page.text_input(key="search_budget").set_value("523.17")
        page.text_area(key="search_exclusions").set_value(SENTINEL)
        page.button(key="submit_search").click().run()
        page.toggle(key="remember_preferences").set_value(True).run()
        assert repository.read() is None
        page.button(key="save_preferences").click().run()
        assert repository.read() == SavedPreferences(
            preferred_currency="INR",
            preferred_purchase_country="India",
            preferred_product_finish="matte",
        )
    elif stage == "restart-override-clear":
        assert page.text_input(key="search_country").value == "India"
        assert page.text_input(key="search_currency").value == "INR"
        assert page.text_input(key="search_finish").value == "matte"
        assert any("Saved defaults" in c.value for c in page.caption)
        assert page.text_input(key="search_budget").value == ""
        assert page.text_area(key="search_exclusions").value == ""
        page.text_input(key="search_finish").set_value("dewy")
        page.text_input(key="search_budget").set_value("523.17")
        page.button(key="submit_search").click().run()
        assert page.session_state["active_search_request"].preferences.finish == "dewy"
        assert _finish(repository) == "matte"
        page.button(key="clear_current_session").click().run()
        assert "active_search_request" not in page.session_state
        assert page.text_input(key="search_budget").value == ""
        assert _finish(repository) == "matte"
    elif stage == "failed-write":
        with sqlite3.connect(path) as con:
            con.execute(
                "CREATE TRIGGER fail_preferences BEFORE UPDATE ON local_preferences "
                "BEGIN SELECT RAISE(ABORT, 'synthetic failure'); END"
            )
        page.selectbox(key="memory_finish").set_value("dewy").run()
        page.button(key="save_preferences").click().run()
        assert _finish(repository) == "matte"
        assert any("could not be completed" in t.value for t in page.text)
        with sqlite3.connect(path) as con:
            con.execute("DROP TRIGGER fail_preferences")
    elif stage == "corrupt":
        with sqlite3.connect(path) as con:
            con.execute("PRAGMA ignore_check_constraints=ON")
            con.execute("UPDATE local_preferences SET preferred_product_finish='unsupported'")
        page.run()
        assert any("ignored" in t.value for t in page.text)
        assert not any("Saved defaults" in c.value for c in page.caption)
    elif stage == "delete":
        page.button(key="delete_preferences").click().run()
        assert repository.read() is None
    elif stage == "disable":
        page.toggle(key="remember_preferences").set_value(False).run()
        assert repository.read() is None
    elif stage == "absent":
        assert not page.toggle(key="remember_preferences").value
        assert repository.read() is None
        assert page.text_input(key="search_finish").value == ""
    else:
        raise ValueError("Unknown verification stage.")
    assert not page.exception


def verify_preference_release() -> dict[str, Any]:
    records = []
    with TemporaryDirectory(prefix="advisor-preferences-") as scratch:
        path = Path(scratch) / "synthetic.db"
        migrate(path)
        env = {k: v for k, v in os.environ.items() if not k.startswith("ADVISOR_")}
        env["ADVISOR_DATABASE_PATH"] = str(path)
        for stage in STAGES:
            try:
                result = subprocess.run(
                    [
                        sys.executable,
                        "-m",
                        "scripts.verify_preference_release",
                        "--stage",
                        stage,
                        "--database",
                        str(path),
                    ],
                    cwd=ROOT,
                    env=env,
                    capture_output=True,
                    timeout=30,
                    check=False,
                )
                passed = result.returncode == 0
            except (OSError, subprocess.TimeoutExpired):
                passed = False
            records.append({"stage": stage, "passed": passed})
            if not passed:
                break  # Never export child output, paths, widget values or exceptions.
        memory = PreferenceMemory(PreferenceRepository(path))
        denied = (
            memory.save_preferences({"consent": True, "medical": SENTINEL}).status == "rejected"
        )
        CatalogRepository(path).backup()
        private_bytes_absent = all(
            SENTINEL.encode() not in p.read_bytes() and b"523.17" not in p.read_bytes()
            for p in Path(scratch).rglob("*")
            if p.is_file()
        )
    return {
        "evidence": "synthetic preferences; real SQLite; fresh app process per stage",
        "platform": platform.system(),
        "python": platform.python_version(),
        "stages": records,
        "unauthorized_write_rejected": denied,
        "persistent_private_bytes_absent": private_bytes_absent,
        "passed": len(records) == len(STAGES)
        and all(r["passed"] for r in records)
        and denied
        and private_bytes_absent,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", choices=STAGES, help=argparse.SUPPRESS)
    parser.add_argument("--database", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.stage:
        if args.database is None:
            parser.error("Internal stage requires a temporary database.")
        _stage(args.stage, args.database)
        return 0
    report = verify_preference_release()
    print(json.dumps(report, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
