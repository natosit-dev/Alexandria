# Alexandria — Research workbench build plan

Date: 2026-12-16
Status: revised proposal; documentation checkpoint, not blanket implementation authorization.
Review: incorporates Red Star's repository assessment ([review notes](RESEARCH_WORKBENCH_REVIEW_20261216.md)).
Supersedes the earlier exploratory architecture and December 16 draft for purposes of this build. Existing [directory workbench](NPD_WORKBENCH.md) functionality remains in scope for regression testing.

## Purpose

Extend Alexandria around four functions: acquire public artifacts, observe public APIs, preserve the evidence, and investigate across sources and time. Build around the research workflow already being performed with curl, jq, pandas, and Alexandria. Do not attempt to construct a universal healthcare model.

```mermaid
flowchart TD
    A[Public datasets and local files] --> B[Acquire]
    C[Public APIs] --> D[Observe]
    B --> E[Preserve: Alexandria Library]
    D --> E
    E --> F[Original artifacts and collection manifests]
    F --> G[Rebuildable indexes]
    G --> H[Investigate: search, profile, compare, export]
```

One Python application, existing CLI and Streamlit interfaces, one authoritative local library. Files and SQLite are sufficient. The functions are logical responsibilities, not separate services.

## Existing capabilities and gaps

| Function | Reuse | Extend |
| --- | --- | --- |
| Acquire | `acquire.py`, `discover.py`, `collections.json`: standards discovery, bounded downloads, local imports, acquisition plans | Configured dataset sources; explicit fresh collection; repeatable downloads |
| Observe | `directory_workbench.py`, `harvest/epic_probe.py`, `harvest/endpoint_analysis.py`: bounded read-only GET, FHIR metadata, SMART/UDAP, response capture | Approved configurable API sources, saved requests, bounded continuation, persistent history |
| Preserve | `library.py`, `index.py`, `library_workspace.py`: content-addressed artifacts, manifests, verification, writer locking, document search | Single selected library root, collection attempts, safe legacy import, structured index |
| Investigate | `directory_views.py`, `directory_app.py`, existing comparison and library views | Source-native structured search, profile, snapshot and cross-source comparisons, evidence export |

The current standards library defaults to `~/Documents/Alexandria-Library`; directory observations use repository-relative `Alexandria-Library/directory-observations`, and the UI history is session-scoped. Preserve existing standards workflows and evidence. The current document index is not a structured dataset engine (including its 16 MiB text limit). Do not increase that limit as a substitute for structured access.

The current acquisition cache is appropriate for versioned published specifications but cannot stand in for a fresh research observation. Explicitly distinguish local retrieval, new collection, and rebuilding derived data.

## Proposed storage and record model

Retain the existing library layout; add only the minimum required namespaces:

| Location | Purpose |
| --- | --- |
| `artifacts/sha256/` | Original immutable bytes (existing) |
| `manifests/artifacts/` | Artifact provenance (existing) |
| `manifests/snapshots/` | Standards acquisition snapshots (existing) |
| `sources/`, `extracted/` | Existing discovery evidence and extracted content |
| `index.sqlite` | Existing standards document index |
| `manifests/collections/` | Research collection attempts, including failures (proposed) |
| `research_sources.json` | Passive, locally configured research sources (proposed) |
| `research.sqlite` | Structured research index, disposable and rebuildable (proposed) |

Use existing preservation and locking mechanisms. Research artifacts must coexist with existing manifests and must not accidentally enter package extraction or break a standards index rebuild. Determine the minimal compatibility mechanism during Increment 1.

Logical records (not a mandate for four new tables):

- Source: stable ID, label, origin, method, format, approved operations and limits.
- Collection: unique attempt ID, source/configuration as used, request or import origin, start/end timestamps, outcome, scope/completeness and zero or more artifact references. Record failures even without a response body.
- Artifact: digest, byte count, format and storage reference. Deduplicate content, never collection events.
- Derived dataset: artifact and parser/version reference, source-native schema and records. Indexes are rebuildable; preserve any non-derived user decisions or comparison definitions independently if persisted.

For legacy observations, preserve original JSON bytes and original timestamps; verify the JSON file digest separately from the digest of the embedded HTTP body. Preserve the body bytes and both integrity claims, recording migration time separately. Do not reserialize the only copy of the original. Missing or invalid hashes must be reported, not silently repaired. Reimporting an identical legacy observation must be idempotent; a new real request is a new collection even if the response is identical. Copy, verify, retain originals; no destructive migration.

A source listing an endpoint is not permission to contact it. Keep third-party reports (e.g., Lantern's observations) distinct from Alexandria's direct measurements, including reported observation time versus collection time.

## Implementation sequence

Implement in four independently reviewable increments. Preserve comes first because both collection paths need a common destination. Each increment should have a small diff, offline tests, documented acceptance evidence, regression checks, and owner review before proceeding to the next. Exact module names below are suggestions, not mandatory boundaries.

### 1. Preserve

Reuse `Library.preserve()`, snapshots, existing artifact manifests, atomic writes and writer locking. Extend the library and introduce a minimal collection record mechanism (possibly `collections.py`).

- Resolve one library selection consistently across CLI and workspaces; maintain the existing default and support explicit selection.
- Provide a non-destructive, idempotent import of legacy directory observations.
- Record collection attempts independently of content and provide persistent browsing/reopening without network access.
- Preserve local import provenance; do not invent historical HTTP metadata for a local file.
- Protect existing package acquisition, extraction, catalog, verification, and standards index behavior.

Acceptance: in a disposable library, import a legacy NPD observation and a Lantern CSV (fixture for automated tests; actual snapshot for owner qualification). Restart and reopen both offline. Verify original bytes, hashes, metadata, timestamps and embedded response body. Reimport the legacy observation and verify no duplicate migration record. Record a genuine repeated collection separately. Exercise failed/incomplete input handling and existing standards regressions. No real library migration until owner approval; retain originals.

### 2. Acquire

Reuse `acquire.py` and the existing local import workflow; leave `discover.py` specialized for standards releases.

- Add passive JSON source configuration (possibly `research_sources.py`).
- Support direct, bounded downloads of public CSV/JSON/documents and generic local imports.
- Explicit fresh collection must contact the source; cached/local retrieval and reindex are distinct actions.
- Preserve source URL, request/outcome, collection timestamps and content provenance. Record failed and interrupted attempts; distinguish incomplete content from successful artifacts.
- Retain existing standards package caching behavior.

Acceptance: register Lantern's publication URL, `https://lantern.healthit.gov/api/daily/download`, and collect twice. Use deterministic fixtures to demonstrate identical content deduplication with two collection events and changed content with distinct artifacts; exercise failure and interruption. Owner can qualify against live public download. Existing package acquisition still works.

### 3. Observe

Generalize existing read-only observation code; retain FHIR resource views and SMART/UDAP discovery.

- Individually approve sources, permitted operations and limits; registration is passive.
- Save and repeat explicit GET requests with parameters; support bounded continuation, with collection scope and completion recorded.
- Preserve empty bundles, HTTP errors and transport failures as distinct outcomes. Reopen prior observations offline.
- Retain public-destination safeguards, TLS verification, bounded response and request limits, no automatic redirects or crawling, and no clinical/patient record access. Validate continuation destinations and supported operations; do not relax protections simply to support more URLs.

Acceptance: reproduce CRISP organization lookup, affiliation queries and Kroger Vision Plan positive control in NPD; preserve negative results and reopen after restart. Test known reference filters, rejected destinations, excessive requests, unsupported operations and continuation boundaries. Retain existing Devoted comparison behavior. Live results may change; fixtures should verify expected behavior without network dependencies.

### 4. Investigate

Keep the standards document index. Add one rebuildable structured SQLite research index and small source-native CSV/FHIR projections (possibly `datasets.py` and `compare.py`).

- Preserve CSV source values as text, including original keys, blanks and duplicate records; derive types explicitly.
- Preserve original FHIR JSON and project selected searchable fields. Retain parser/version and source locator.
- Search, filter, profile (row count, distinct values, missing values, distributions).
- Compare equivalent snapshots and selected fields across sources with explicit matching criteria and scope.
- Export filtered CSV/JSON, comparison rules, scope, source/collection references, artifact digests and record locators.
- Expose shared operations through the existing CLI and Streamlit workspaces.

Acceptance: reproduce the Lantern pandas profiling and CRISP candidate search, compare two snapshots and two sources with explicit keys, export traceable results. Delete and rebuild the derived index in a disposable library and demonstrate equivalent queries/results. Test duplicates, missing keys, partial snapshots, parser errors and differing field semantics.

## Comparison rules

The December 15 Lantern snapshot contained 95,819 rows, 93,071 distinct URL strings, 213 distinct developer names and 214 distinct upstream source values. There are 2,748 rows beyond one per distinct URL; this does not establish erroneous duplicates. Preserve every source record.

Use artifact hash plus deterministic record ordinal (or stable format-specific locator) as source-record identity, with parser/version tracked. If a parser changes record boundaries, qualify the locator by the representation/version. A CSV record is not necessarily a physical line. Track collection membership separately from artifact identity.

A comparison key is selected explicitly and is not a primary key or proof of institutional identity. Keep original values alongside any requested normalization. Report unique, one-to-many, many-to-one, many-to-many, unmatched and missing-key records. Missing keys must not match each other. Do not silently collapse duplicates. Do not label unmatched records removed/added from the underlying population unless collection scope and completeness justify that interpretation. Distinguish membership changes from attribute changes. Preserve comparison parameters with exports.

## Initial sources and qualification

| Source | Function |
| --- | --- |
| Existing HL7 packages and documentation | Acquire; regression control |
| Generic local imports | Acquire |
| Lantern daily CSV | Acquire; structured analysis and time comparison |
| CMS NPD | Observe; directory query and positive controls |
| Devoted public FHIR | Observe; existing comparison regression |

HIE documentation and documented public interfaces are future source configurations, not separate architecture. A source's availability, permissions and semantics must be checked before use. No live patient data.

## Out of scope

No universal healthcare schema, automated identity resolution, knowledge graph or geographic visualization, ingestion/plugin framework, endpoint crawler, background scheduler, separate API service, new frontend, external database or cloud infrastructure, AI integration, or employer-specific implementation. Let collections accumulate naturally; defer warehouse or analytical engine changes until SQLite demonstrates a real limitation.

## Proposed owner decisions

| ID | Proposal |
| --- | --- |
| D-01 | One authoritative existing Alexandria Library |
| D-02 | Reuse existing content-addressed storage |
| D-03 | First-class collection attempts independent of artifacts |
| D-04 | Copy/verify/retain legacy originals; idempotent migration |
| D-05 | Separate rebuildable research SQLite index within library |
| D-06 | Passive local JSON source configuration |
| D-07 | Source-native values; explicit typing; original JSON retained |
| D-08 | Deterministic record locators and explicit comparison cardinality |
| D-09 | Existing Python, CLI and Streamlit |
| D-10 | Lantern, NPD, Devoted, generic local imports; preserve standards workflows |

The owner requested this revised plan be recorded in the repository. Individual proposals and implementation details remain subject to review; recording the plan does not approve destructive changes or all subsequent increments.

## Handoff and release gates

Start with Increment 1 only. Establish the branch/commit and test baseline, inspect actual preservation and indexing behavior, report gaps or contradictions with this plan, and propose the smallest implementation and tests. Obtain owner approval for material decisions before implementation and any use of the actual library. Use a feature branch, disposable test data, and offline tests by default. Record commands, outcomes, changed files and limitations in the implementation PR. Do not claim live qualification from fixtures or from a source listing. Never commit local collected evidence, credentials or library contents.

Release acceptance: original standards/directory workflows remain functional; collection history and raw evidence survive restarts; deduplication preserves repeated attempts; legacy migration is non-destructive and idempotent; source registration is passive; structured data is searchable and rebuildable; comparisons expose cardinality and scope; exports trace to evidence.

## Evidence and limitations

The original plan was based on a repository inspection and owner-supplied NPD/Lantern results. Red Star independently reported a default-branch source review, not an executed test suite or local-library audit. The revised plan incorporates those findings without claiming independent reproduction. Before coding, check current repository state, test baseline and actual library layout. No implementation or migration is performed by committing this document.
