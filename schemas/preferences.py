"""Only these three reviewed values may enter the single local profile."""

from typing import Literal

from pydantic import Field, model_validator

from schemas.common import Contract

ProductFinish = Literal["matte", "natural", "dewy"]
PRODUCT_FINISHES: tuple[ProductFinish, ...] = ("matte", "natural", "dewy")


class SavedPreferences(Contract):
    preferred_currency: Literal["INR"]
    preferred_purchase_country: Literal["India"]
    preferred_product_finish: ProductFinish


def validate_preferences(payload: object) -> SavedPreferences:
    """Revalidate copied/constructed models as well as untrusted client dictionaries."""
    if isinstance(payload, SavedPreferences):
        # Serialization may silently omit undeclared attributes on model_copy or
        # model_construct. Validate the actual stored fields, including any extras.
        payload = {**vars(payload), **(payload.model_extra or {})}
    return SavedPreferences.model_validate(payload, strict=True)


PreferenceStatus = Literal[
    "absent", "saved", "reviewed", "enabled", "deleted", "rejected", "invalid", "unavailable"
]


class PreferenceResult(Contract):
    status: PreferenceStatus
    preferences: SavedPreferences | None = Field(default=None, repr=False)

    @model_validator(mode="after")
    def truthful_values(self) -> "PreferenceResult":
        if (self.status in {"saved", "reviewed"}) != (self.preferences is not None):
            raise ValueError("Only saved or reviewed outcomes contain preference values.")
        return self

    @property
    def message(self) -> str:
        return {
            "absent": "No preferences are saved on this device.",
            "saved": "Preferences are stored in local SQLite on this device.",
            "reviewed": "Preferences are ready for your explicit save action; nothing was saved.",
            "enabled": "Memory is enabled for review; enabling alone does not save preferences.",
            "deleted": "Saved preferences were deleted and memory is off.",
            "rejected": "Preferences were not saved. Enable memory and review only the three "
            "supported fields, then use a new save action.",
            "invalid": "Unsupported or corrupt saved preferences were ignored. "
            "Review and save supported values or delete saved preferences.",
            "unavailable": "Preference storage is unavailable; this action could not be completed. "
            "Continue without memory and check local SQLite setup before retrying.",
        }[self.status]
