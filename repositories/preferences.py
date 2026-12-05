"""Single allowlisted local profile; all public writes go through PreferenceMemory."""

import sqlite3
from pathlib import Path

from repositories.catalog import SCHEMA_VERSION, CatalogStorageError, _version, connection
from schemas.preferences import SavedPreferences, validate_preferences


class PreferenceStorageError(Exception):
    """Fixed diagnostics without payloads, SQL, exception context or local paths."""


class InvalidPreferencesError(PreferenceStorageError):
    """Stored values are unusable, but the rest of the application can continue."""


def _check_schema(con: sqlite3.Connection) -> None:
    if _version(con) != SCHEMA_VERSION:
        raise PreferenceStorageError("Preference storage requires an explicit schema upgrade.")


def _read_profile(con: sqlite3.Connection) -> SavedPreferences | None:
    rows = con.execute(
        "SELECT profile_id, preferred_currency, preferred_purchase_country, "
        "preferred_product_finish FROM local_preferences"
    ).fetchall()
    if not rows:
        return None
    if len(rows) != 1 or rows[0][0] != 1:
        raise InvalidPreferencesError("Unsupported saved preferences were ignored.")
    try:
        return validate_preferences(
            dict(zip(SavedPreferences.model_fields, rows[0][1:], strict=True))
        )
    except ValueError:
        raise InvalidPreferencesError("Unsupported saved preferences were ignored.") from None


class PreferenceRepository:
    def __init__(self, path: Path) -> None:
        self.path = path

    def read(self) -> SavedPreferences | None:
        try:
            with connection(self.path, readonly=True) as con:
                con.execute("BEGIN")
                _check_schema(con)
                return _read_profile(con)
        except (sqlite3.Error, OSError, ValueError, CatalogStorageError):
            raise PreferenceStorageError("Preference storage is unavailable.") from None

    def _save_reviewed(self, preferences: SavedPreferences) -> None:
        """Internal persistence primitive; the trusted service consumes user authority first."""
        try:
            value = validate_preferences(preferences)
            with connection(self.path) as con:
                con.execute("PRAGMA secure_delete=ON")
                con.execute("BEGIN IMMEDIATE")
                _check_schema(con)
                con.execute(
                    "INSERT INTO local_preferences VALUES (1, ?, ?, ?) "
                    "ON CONFLICT(profile_id) DO UPDATE SET "
                    "preferred_currency=excluded.preferred_currency, "
                    "preferred_purchase_country=excluded.preferred_purchase_country, "
                    "preferred_product_finish=excluded.preferred_product_finish "
                    "WHERE preferred_currency != excluded.preferred_currency "
                    "OR preferred_purchase_country != excluded.preferred_purchase_country "
                    "OR preferred_product_finish != excluded.preferred_product_finish",
                    tuple(value.model_dump().values()),
                )
                if _read_profile(con) != value:
                    raise PreferenceStorageError("Preference write did not validate.")
                con.execute("COMMIT")
        except (sqlite3.Error, OSError, ValueError, CatalogStorageError):
            raise PreferenceStorageError(
                "Preferences were not saved; previous values remain."
            ) from None

    def _delete(self) -> None:
        try:
            with connection(self.path) as con:
                con.execute("PRAGMA secure_delete=ON")
                con.execute("BEGIN IMMEDIATE")
                _check_schema(con)
                con.execute("DELETE FROM local_preferences")
                if _read_profile(con) is not None:
                    raise PreferenceStorageError("Preference deletion did not validate.")
                con.execute("COMMIT")
        except (sqlite3.Error, OSError, ValueError, CatalogStorageError):
            raise PreferenceStorageError(
                "Preferences could not be deleted. Retry deletion."
            ) from None
