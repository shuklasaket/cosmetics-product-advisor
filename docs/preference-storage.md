# Reviewed local preference storage

[US-094](https://github.com/shuklasaket/cosmetics-product-advisor/issues/94)
implements the storage and trusted save boundary for
[PRD 08](requirements/08-preference-memory.md).
[US-095](https://github.com/shuklasaket/cosmetics-product-advisor/issues/95) integrates
the sidebar, visible form/conversation defaults, and restart/privacy verification.
This increment requires no
model call, source permission, account, new setting or new dependency.

## Using the controls

On a fresh installation **Remember preferences on this device** starts off. Enable
it to inspect the three fields and click **Save reviewed preferences** to save.
Enable/edit alone performs no write. All three widget values are revalidated even
though currency/country controls are disabled and finish offers a closed list.
The panel distinguishes currently saved values, unsaved edits and actual storage
outcomes. Every new session reads SQLite; a stored profile represents prior opt-in
and sets the control on. There is no separate consent flag or preference cache.

A later Form opens with India/INR and the saved finish, attributed to this device.
Current request finish remains editable, including request-only free text. A new
Conversation seeds its first submitted draft with the saved finish; a validated
explicit current-turn finish overrides it. Subsequent turns preserve that current
draft. The five roles receive ordinary request fields and no preference service,
save action, storage access or hidden profile. Saving an edited profile never
rewrites an already active request; start a new session/conversation to reuse it.

**Clear current session** cancels/reset workers, drops turns/drafts/results, budget,
exclusions, texture, finish and detail/review/explanation state, and revokes pending
save authority. Saved preferences remain for later requests. The existing Form
Clear and Reset conversation controls retain their session-only reset behavior.
**Delete saved preferences** or turning the toggle off revokes authority and deletes
the row; new sessions cannot recover it. Already entered current-request values
remain session-only until cleared. These actions are separate and clearly labeled.

On storage failure the panel explains that the action could not complete and shows
any still-stored values from a fresh read. Failed deletion must be retried after
storage is repaired; it never claims deletion succeeded. Corrupt preference values
are ignored. A missing preference table does not block the separate conversation;
if the entire catalog/accounting database is corrupt, the existing recommendation
recovery rules still apply. The session interface stays usable without saving.

## Allowed profile

One installation has at most one local SQLite profile. All three fields are required:

| Field | Accepted values |
| --- | --- |
| `preferred_currency` | `INR` |
| `preferred_purchase_country` | `India` |
| `preferred_product_finish` | `matte`, `natural`, `dewy` |

These finish labels express a shopper preference, not a verified product claim or
new ranking rule. Other request finish/texture text remains session-only. Budget,
skin type, exclusions, allergies, medical information, conversations, role artifacts,
and arbitrary keys never enter this profile. Missing/unknown/unsupported fields,
booleans, and forged Pydantic copies/constructed instances are rejected. The
[contract](../schemas/preferences.py) revalidates actual fields rather than relying
on serialization that may omit undeclared attributes.

Schema v9 adds `local_preferences` with one constrained primary key and three
non-null, constrained text columns. There is no arbitrary JSON payload or history
of previous preferences. Existing public catalog, source, review, extraction,
model-usage, score and controller-event tables are preserved.

## Trusted session actions

Create one [`PreferenceMemory`](../services/preferences.py) per UI session, using
[`PreferenceRepository`](../repositories/preferences.py) and the existing
`Settings().database_path`. Keep the service and action in session memory; never
cache or serialize them, put them in graph state, or give them to a role/model.
All five role capability sets continue to reject save, get and delete operations.

1. A new service starts disabled. `set_enabled(True)` alone performs no write.
2. The trusted UI/controller calls `review_preferences` on field edits with exactly
   the three allowed values. Even invalid edits revoke the previous action.
3. Only the explicit reviewed save-click handler calls `record_user_save()`, then
   `save_preferences(payload, action=action)`. The action is an opaque object
   identity bound to this service's currently reviewed values, not a serialized
   consent flag, model claim or bearer string. Each attempt consumes it, including
   altered values, wrong-session identities and storage failures. Retry requires a
   new save click. Recording another action revokes the previous one.
4. `clear_session()` revokes the pending action and reviewed values without deleting
   the saved profile or changing the enabled control. The UI must separately clear
   private request/conversation/worker state through its existing reset path.
5. `delete_preferences()` and `set_enabled(False)` revoke session authority, turn
   off this service's control and delete the profile. Repeat deletion is safe.

Only `PreferenceMemory` exposes the validated `save_preferences` and
`get_preferences` tool boundary. Repository write/delete primitives are internal to
that trusted service; their payload validation and SQLite constraints provide an
additional persistence check. Application Python is trusted code, not a sandbox
against arbitrary code execution. The security boundary excludes untrusted data
from invoking save-click handlers or receiving the service/action at all.

`get_preferences()` always reads current SQLite; it does not enable memory, mutate
the current request, create a file, migrate storage, or retain a result cache.
A new session uses its `saved` values as visible defaults. Explicit request
overrides never call save implicitly.

## Results and failures

The typed result has a fixed `status`, a fixed public `message` and optional
validated `preferences`. `saved` means a successful write or a fresh stored read;
`reviewed` is explicitly unsaved. `absent`, `enabled`, `deleted`, `rejected`,
`invalid` and `unavailable` contain no preference payload. Display the message
without raw exception context or attempted inputs.

Missing/unmigrated/inaccessible/corrupt SQLite returns `unavailable`. Invalid
stored values return `invalid`, no defaults, and an explanation that they were
ignored. A reviewed valid save can replace invalid values; deletion does not need
to parse the invalid profile first. SQL writes use `BEGIN IMMEDIATE`, parameterized
values, read-back validation and commit. Failures roll back to the previous values;
identical saves are idempotent. Preference failures must not prevent the separate
conversation/form path from running.

Failed deletion returns `unavailable`, never `deleted`. The current session's
save authority is still revoked, but the old profile can remain stored. Display
that failure and retry deletion after repairing storage; never claim that a future
session cannot restore values until deletion has succeeded. No failed value, SQL,
local path or exception payload is logged or exported by this service.

## Migration, backup and recovery

Stop the app and all writers, then follow
[explicit storage migration](catalog-storage.md#initialize-and-inspect). `migrate`
creates v9 on a new empty database or backs up a recognized older database before
an atomic upgrade. A v8 upgrade adds only the empty preferences table. Failed DDL
rolls back schema/version and preserves the validated pre-upgrade catalog backup;
fix the cause and retry. Reads and writes do not initialize or upgrade implicitly.

App-managed catalog backups deliberately omit saved preferences. The backup helper
copies into a temporary in-memory SQLite snapshot, deletes preference rows with
`secure_delete` enabled, then writes the sanitized snapshot to disk. It closes the
snapshot on every path. Catalog, evidence and audit history remain intact; creating
a backup does not change the active profile. The same rule applies to manual and
pre-migration backups, including a failed later migration. Restoring one cannot
resurrect deleted preferences. Preferences require a fresh reviewed save after
recovery. Operator-created external file copies are outside the app's backup path.

Preference updates/deletion also enable `secure_delete`; no preference-specific
cache, event log or export is created. Generated databases/journals/backups remain
ignored by Git. Roll back application code with a matching pre-upgrade catalog
backup at a new destination using the documented recovery procedure; v8 code
cannot read v9 directly. Retain the original until catalog recovery is verified.

## Verification

```sh
uv run --frozen pytest tests/test_preferences.py tests/test_catalog_repository.py tests/test_controller_storage.py tests/test_ranking_audit.py
uv run --frozen pytest tests/test_preference_ui.py
uv run --frozen python -m scripts.verify_preference_release
make check
```

Tests use synthetic allowed preferences, rejected sensitive sentinels and temporary
real SQLite only. They exercise reopen/idempotency, SQL constraints, copied-model
validation, session/replay/edit/reset authority, all-role capability denial,
corrupt/missing/unavailable storage, failed writes/deletion/upgrade, preservation of
all existing evidence/audit tables and preference-free backup/restore. Sentinel
scans inspect generated database/backup bytes and captured logs; no exports or
preference caches are created. The release verifier creates a temporary real
schema-v9 database and starts a fresh app process for each of nine UI stages.
It exports only fixed stage outcomes and platform/Python metadata, and removes
temporary stores afterward. It never opens the operator's profile or exports
widget values, child output, sensitive sentinels or raw exceptions. See the
[executed acceptance report](reports/prd-08-preference-report.md); prior
genuine-data/policy release certification remains separate.

API references: [Python 3.12 SQLite transaction control](https://docs.python.org/3.12/library/sqlite3.html#transaction-control),
[Pydantic model validation](https://docs.pydantic.dev/latest/concepts/models/),
and [SQLite secure deletion](https://www.sqlite.org/pragma.html#pragma_secure_delete).
