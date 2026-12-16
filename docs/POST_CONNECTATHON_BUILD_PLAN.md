# Alexandria — Post-Connectathon build plan

Date: 2026-12-11
Status: scoped roadmap; implementation not started.

## Purpose

Improve acquisition of public directory data, reconciliation of independently published representations, and portability of the supporting evidence. Alexandria should make information easier to retrieve and export for independent research, rather than become a new testing platform.

The existing December 10 tutorial demonstrated a useful case: an NPD Endpoint record published as active FHIR REST with incomplete verification, whose contract-specific /metadata request returned HTTP 404. This establishes a discrepancy in observed discovery behavior, not an endpoint-wide failure or regulatory conclusion.

## Scope and sequence

| ID | Deliverable | Acceptance |
| --- | --- | --- |
| A-06 | Move download controls above raw HTTP/JSON details | Single observation is exportable without scrolling through payload. |
| A-07 | Descriptive filenames | Source, resource type or discovery document, UTC timestamp and unique suffix; safe filenames with no secrets. |
| A-01 | Dynamic endpoint discovery | Select an institution or plan, inspect explicit Endpoint references in NPD and resolve them; show provenance and allow manual selection. |
| A-02 | Endpoint interrogation | Explicitly approve a published public HTTPS base before bounded GET requests for metadata, SMART/UDAP discovery or directory resources; retain success and failure observations. |
| A-03 | Published vs observed comparison | Display declared address, status, connection type and verification status alongside exact observed request, timestamp, HTTP status and document type; no automatic defect classification. |
| A-04 | Generalize Compare Sources | Compare selected NPD and payer records using resource type, identifier namespace and value, with plan year or other scope where applicable; distinguish candidate, corroborated, ambiguous and unresolved identity. |
| A-05 | Field-level reconciliation | Show matches, different values, missing values and contextual relationships; retain raw representations, source and time. Do not silently equate server-local IDs or different code systems. |
| A-08 | Combined comparison export | Proposed: package both source observations and derived comparison, including matching basis and limitations. |
| A-09 | Session export | Proposed: export all observations from the current exploration session in one operation, preserving each original record and its identity. |

A-08 and A-09 are proposed export enhancements, subject to owner review. Use existing tabs and presentation conventions. Preserve the known Devoted case as a regression/example.

## Existing storage: verified source inspection

- Standards library: configurable root, default `~/Documents/Alexandria-Library` in the Streamlit workspace. The existing Library class uses content-addressed artifacts, acquisition manifests, source bytes, extracted documents, logs and a rebuildable SQLite search index. Its index is not authoritative.
- Directory observations: `Alexandria-Library/directory-observations/` relative to the process working directory. Each request that reaches observation execution writes a UUID-named JSON file through atomic_json, including timestamps, URL, method, status, headers, duration, and (within the response cap) body bytes in base64, SHA-256 and parsed JSON where available. Invalid requests rejected before observation are not captured. History is session-scoped; the files persist. Comparison results are currently session state, not durable comparison artifacts.
- These roots are independent; the directory history is not indexed by the standards library. CLI/Postman traffic outside Alexandria is not automatically captured. Local observations are excluded from Git by .gitignore.
- Source references: alexandria/library.py, alexandria/index.py, alexandria/directory_workbench.py, alexandria/library_workspace.py, directory_app.py, .gitignore.

## Open storage decision (not approved implementation scope)

Consider consolidating to one configurable local Alexandria library root, with separate namespaces for standards and directory observations. Preserve raw existing files, UUID identity and hashes; make the observation path explicit, enable inspection across restarts, and retain export compatibility. A migration should be opt-in, non-destructive, duplicate-safe and verified before any old copies are removed. The existing standards SQLite index is a derived index for extracted standards documents; do not repurpose it implicitly for directory resources. No new database or central server is authorized by this plan. Discuss whether central means one local research library or a shared cross-project data service before choosing further infrastructure.

## Constraints

- No new workspace, database, automated crawler, testing framework or geographic visualization.
- Reuse observation transport, storage, graph rendering and comparison functions where suitable. Keep existing defaults and workbench behavior.
- Existing fixed-base restrictions must not simply be removed: explicit approved sources, public HTTPS and destination validation, bounded response size/time/page count, no silent redirects or cross-origin traversal, and no automatic requests on opening a tab. Treat published URLs and responses as untrusted; enforce transport destination restrictions at connection time when generalizing endpoints.
- Public directory data only; no patient records or credentials. Review exports before sharing. Keep generated evidence out of Git.
- Differences are not automatically errors. Neither source is automatically authoritative; absent information, unsupported behavior, differing publication scope and unresolved identity must remain distinct. SMART/UDAP absence on a public API is not inherently a defect.
- No broad conformance, coverage, completeness or network adequacy claims from bounded observations.

## Qualification

Use the existing offline unittest and mocked Streamlit test pattern, including positive and negative identifier matches, absent/ambiguous identifiers, missing versus differing fields, untrusted endpoint rejection, HTTP errors and non-FHIR responses, export filename uniqueness and preserved raw-byte hashes. Owner runs bounded live NPD/Devoted checks and reviews export contents and display before release. Record implementation and acceptance outcomes separately; this document makes no live execution claim.

## Deferred / removed

- Longitudinal comparison: deferred.
- CMS feedback integration: deferred pending discussion and feedback contract.
- ML analytics: exploratory, pending understanding of existing CMS backend.
- Geographic visualization: removed entirely by owner direction.
- Directory Observatory: rejected; no separate subsystem or aggregate payer scoring.
