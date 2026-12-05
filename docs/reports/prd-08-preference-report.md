# PRD 08 preference acceptance report

Executed 5 December 2026 on arm64 macOS 26.5.2, Python 3.12.15 and the locked
Streamlit 1.66.0 for
[US-095](https://github.com/shuklasaket/cosmetics-product-advisor/issues/95).
This covers the unchanged MEM-01–07 preference increment using synthetic inputs
and real temporary schema-v9 SQLite. It does not recertify earlier genuine product,
source, review or policy release evidence. No new model/source/ranking behavior,
dependency, setting, schema or permission was introduced.

## Restart and privacy evidence

`uv run --frozen python -m scripts.verify_preference_release` passes all nine stages,
each executed in a fresh application process:

| Stage | Observed result |
| --- | --- |
| Fresh save | Memory starts off; sensitive form inputs and enabling alone save nothing; explicit reviewed save stores only INR/India/matte. |
| Restart, override, clear | All 3/3 defaults reappear with origin; budget/exclusions are empty. Current dewy request leaves saved matte unchanged. Session clear removes request/results and retains saved profile. |
| Failed update | A real SQLite trigger aborts the write; previous matte remains and UI reports failure. |
| Corrupt value | An unsupported stored finish is ignored with explanation and no memory default. |
| Delete | Deletion succeeds even for the invalid row. |
| Restart after delete | Memory off, no saved row and no recovered finish. |
| Fresh save again | A new reviewed opt-in saves the allowlisted values. |
| Disable | Turning memory off deletes the profile. |
| Restart after disable | Memory off, no recovered values. |

The verifier rejects a model-style consent claim without an actual save action,
inspects all temporary database/backup/journal bytes for the private sentinel and
budget, and emits only fixed stage outcomes/platform metadata. Its temporary stores
are removed; it never reads or changes the operator's real profile. Every stage,
unauthorized-write rejection and private-byte scan passed on the target Mac.

`tests/test_preference_ui.py` additionally passes reviewed edits/idempotent saves,
form and real-controller conversation default/override, separate session clear,
tampered currency/country/finish values, failed save/delete/disable with real SQLite
triggers and retry, corrupt values, missing preference table, fully corrupt file,
in-flight model cancellation/late-result suppression and consumed save authority.
With a missing preference table, the existing controller still produces its
missing-budget question. With the entire database corrupt, the session interface
opens and explains memory unavailability; catalog/accounting recovery is still
required for recommendations, under the existing fail-closed controller contract.

Captured application logs/output and generated database/backup bytes contain no
synthetic sensitive input or budget. No URL parameters, profile caches, conversation
exports or raw graph checkpoints were introduced. Existing storage checks cover
all-five-role capability denial, forged/replayed/cross-session save actions,
backup/restore deletion privacy and rejected sensitive fields. Only ordinary current
request defaults enter intake; no role receives the preference service or save action.

## Native UI check

Native Chrome displayed the actual local Streamlit sidebar using a separate temporary
empty catalog. Observed: initially off control; three-field explanation; enabling
alone reports no save; explicit INR/India/matte save and truthful current storage
status. The browser connector was unavailable, so the computer-use skill supplied
the native Chrome check without changing permissions or installing software.
After stopping/restarting the actual server and reloading into a new session,
the Form fields contained India/INR/matte, and Conversation attributed the same
three saved defaults. The separate delete and session-clear actions were visible.
No model was configured for this visual-only check; actual controller default and
override behavior is exercised by the synthetic model-boundary integration tests.
Only the product area is retained in screenshots; unrelated browser chrome is excluded.

![Reviewed save and attributed saved defaults](assets/prd08-reviewed-save.png)

![Saved conversation defaults and separate clear controls after server restart](assets/prd08-restart-defaults.png)

The screenshots precede the wording-only addition of “Last preference action:”
to distinguish the most recent action's result from the current fresh storage read.

## Acceptance mapping and operation

| Criterion | Evidence |
| --- | --- |
| AC-1 / MEM-01/02/03/07 | AppTest explicit reviewed action, enable/edit no-write, saved status, tampered widget rejection; merged US-094 authorization and all-role denial checks. |
| AC-2 / MEM-04/07 | Fresh-process 3/3 reuse, form and real-controller conversation finish override with unchanged SQLite, bad value/table recovery and corrupt-file UI access. |
| AC-3 / MEM-05/06 | Fresh-process delete/disable, separate session reset, blocked-call cancellation, real write/deletion failures with retry, unauthorized writes, store/backup/log/output scans and native Mac UI. |

TDD: the initial reviewed save/reopen test failed with missing `remember_preferences`
before the panel was implemented, then passed. Conversation-default test failed on
missing saved-origin display before integration, then passed with unchanged stored
matte after current dewy override. Later error/privacy/restart cases and the release
verifier were added during implementation without independent recorded Red results.
The verifier-timeout regression failed with an uncaught `TimeoutExpired`, then
passed after returning a fixed failed-stage outcome without child output.
Refactored focused UI/conversation/app checks pass. Existing catalog journey checks
were adjusted to locate the Product details heading independently of the new sidebar;
their sourced product/evidence assertions remain unchanged.

Use the [preference operating guide](../preference-storage.md) and existing explicit
schema-v9 migration. Deletion failure is never called success; repair storage and
retry. Session clear keeps opted-in preferences; reset cannot immediately wipe a
transport's already-dispatched buffer, but prevents late publication while it
unwinds within its existing bounds. App-managed backups omit the profile; external
operator file copies remain outside that guarantee. Roll back this UI to the prior
revision using the same schema-v9 database, then restart to discard private state.
No downgrade migration is needed. Keep the story In review and PR open until the
maintainer's final review and merge; this report does not claim a tagged release.
