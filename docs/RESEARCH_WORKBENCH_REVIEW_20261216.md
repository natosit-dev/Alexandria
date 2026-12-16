# Alexandria — Red Star review notes

Date: 2026-12-16
Provenance: faithful condensed record of Red Star's assessment supplied by the owner, not a verbatim transcript. The [revised build plan](RESEARCH_WORKBENCH_BUILD_PLAN.md) incorporates the recommendations. This record distinguishes the reviewer’s findings from the subsequent synthesis.

## Reviewer assessment

Red Star endorsed the four-function direction with simplifications. Alexandria already has local library storage, SHA-256 deduplication, artifact observations, snapshots, integrity verification, local imports, bounded downloads, SQLite document indexing, FHIR inspection and HTTP evidence capture. Persistent observation browsing, configurable data sources, cross-source comparison and exports are partial; structured querying, dataset profiling and general snapshot comparison are missing.

## Material findings

| Finding | Recommendation |
| --- | --- |
| Separate storage roots and session-scoped directory history | Share the existing library selection; copy and verify legacy observations, retain originals, reopen offline |
| Document-oriented index and 16 MiB text limit | Keep standards index; add one rebuildable structured SQLite research index |
| `acquire_file()` may return a cached artifact unless refreshed | Separate local retrieval, fresh collection and reindex; identical bytes can have multiple collection records |
| API workbench intentionally restricts bases, resources, parameters, GET and response limits | Individually approve configurable sources and operations; passive registration; retain destination, redirect and patient-data restrictions |
| Research artifacts may not meet package/extraction metadata assumptions | Ensure research artifacts coexist without accidentally entering standards extraction or breaking rebuild |
| Lantern is third-party observation, not Alexandria measurement | Preserve the distinction in storage, querying and export |
| 95,819 rows but 93,071 distinct URL strings | Use artifact hash and original record ordinal for identity; track collection membership separately |
| Duplicate or missing matching keys | Show unique, one-to-many, many-to-many, unmatched and missing-key outcomes; retain original values alongside explicit normalization |

Relevant code identified by Red Star: [library.py](../alexandria/library.py), [acquire.py](../alexandria/acquire.py), [index.py](../alexandria/index.py), [directory_workbench.py](../alexandria/directory_workbench.py), [directory_app.py](../directory_app.py).

## Suggested increments and acceptance

1. Preserve: shared root, legacy import, independent collection attempts, searchable persistent history, offline reopening. Import a legacy observation and Lantern CSV, restart and verify original hashes and provenance; reimport must be idempotent.
2. Acquire: passive local JSON source configuration, public downloads and imports, explicit repeat collection. Retain existing HL7 workflows; demonstrate two attempts with identical content stored once; test failed/interrupted downloads.
3. Observe: configured API sources, saved requests, bounded continuation, persistent results including empty responses, errors and transport failures. Reproduce CRISP and Kroger controls; test rejected destinations, excessive requests, unsupported resources, and Devoted regression.
4. Investigate: structured CSV/FHIR access in SQLite; search/filter/profile; explicit matching, snapshot differences and export. Reproduce Lantern analysis; compare snapshots and sources; demonstrate derived-index rebuild equivalence in a disposable library.

Suggested new modules: `collections.py`, `research_sources.py`, `datasets.py`, `compare.py`; names are proposals. Keep `discover.py` specialized for standards. Suggested additions: `manifests/collections/`, `research.sqlite`, `research_sources.json` within the existing library.

## Simplifications (cathedral inspection)

Skip general-purpose ingestion frameworks, plugins, universal healthcare schemas, graph databases, automatic entity resolution, background scheduling, separate API services, new frontend frameworks and full historical warehouses. Defer dedicated analytical databases until SQLite shows a limitation.

## Subsequent synthesis incorporated in the plan

The plan also clarifies that record ordinals must be parser-defined and versioned, missing keys must not match one another, many-to-one must be reported, unmatched records are not necessarily removed from an underlying population, and legacy JSON and embedded response-body digests are separate integrity claims. Original observation time and migration time must be preserved separately. These refinements are from the follow-up discussion, not attributed verbatim to Red Star.

## Review limitations

Red Star reported inspecting the default branch and documentation, but did not run tests, inspect the owner's local library, independently reproduce Lantern/CRISP experiments, or modify the repository. Verify the current code and test baseline before implementation. The condensed record preserves substantive findings and recommendations, not the review's conversational wording.
