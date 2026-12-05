"""Session-owned preference tools; never register or hand these to a specialist role."""

from repositories.preferences import (
    InvalidPreferencesError,
    PreferenceRepository,
    PreferenceStorageError,
)
from schemas.preferences import PreferenceResult, SavedPreferences, validate_preferences


class PreferenceMemory:
    """One instance per UI session, retained in session memory only.

    The trusted UI/controller calls review_preferences on edits, then record_user_save
    only from the explicit save handler. The opaque identity never enters a model/role
    artifact. Python callers are trusted application code, not an isolation sandbox.
    """

    def __init__(self, repository: PreferenceRepository) -> None:
        self._repository = repository
        self._enabled = False
        self._reviewed: SavedPreferences | None = None
        self._pending: object | None = None

    @property
    def enabled(self) -> bool:
        return self._enabled

    def set_enabled(self, enabled: bool) -> PreferenceResult:
        if type(enabled) is not bool:
            return PreferenceResult(status="rejected")
        self.clear_session()
        if not enabled:
            return self.delete_preferences()
        self._enabled = True
        return PreferenceResult(status="enabled")

    def clear_session(self) -> None:
        """Revoke session save authority without deleting the persistent profile."""
        self._pending = None
        self._reviewed = None

    def review_preferences(self, payload: object) -> PreferenceResult:
        self.clear_session()
        try:
            self._reviewed = validate_preferences(payload)
        except ValueError:
            return PreferenceResult(status="rejected")
        return PreferenceResult(status="reviewed", preferences=self._reviewed)

    def record_user_save(self) -> object | None:
        """Trusted save-click handler only; no serialized caller can manufacture this identity."""
        self._pending = object() if self._enabled and self._reviewed is not None else None
        return self._pending

    def save_preferences(self, payload: object, *, action: object = None) -> PreferenceResult:
        pending, self._pending = self._pending, None  # Every attempt consumes authority.
        if not self._enabled or pending is None or action is not pending:
            return PreferenceResult(status="rejected")
        try:
            value = validate_preferences(payload)
        except ValueError:
            return PreferenceResult(status="rejected")
        if value != self._reviewed:
            return PreferenceResult(status="rejected")
        try:
            self._repository._save_reviewed(value)
        except PreferenceStorageError:
            return PreferenceResult(status="unavailable")
        return PreferenceResult(status="saved", preferences=value)

    def get_preferences(self) -> PreferenceResult:
        """Read fresh storage every time; there is no long-lived profile/result cache."""
        try:
            value = self._repository.read()
        except InvalidPreferencesError:
            return PreferenceResult(status="invalid")
        except PreferenceStorageError:
            return PreferenceResult(status="unavailable")
        return PreferenceResult(status="absent" if value is None else "saved", preferences=value)

    def delete_preferences(self) -> PreferenceResult:
        self.clear_session()
        self._enabled = False
        try:
            self._repository._delete()
        except PreferenceStorageError:
            return PreferenceResult(status="unavailable")
        return PreferenceResult(status="deleted")
