# Alexandria — directory workbench (v0.2, 2026-12-08)

## Purpose

A local read-only visual layer for the CMS National Provider Directory tutorial: cURL shows transport, Postman shows requests, Alexandria shows the information and preserves the evidence. The existing standards library and CLI remain unchanged.

## Run locally

From the repository root, in Python 3.12 or newer:

```bash
python -m pip install -e .
python -m pip install -r requirements-directory.txt
python -m streamlit run directory_app.py --server.address 127.0.0.1
```

For offline unit checks:

```bash
python -m unittest discover -s tests -p 'test_directory_*.py' -v
```

## Tutorial walkthrough

1. Directory search: CMS NPD; Organization by name, Lowell. Select Lowell Anesthesia Associates and use Explore practitioner relationships, then switch to Relationships. Alternatively query Organization/1063938934 in that tab directly. Read returned resource counts, the graph of actual included references and grouped resource tables; resolve an explicit local reference.
2. Sample InsurancePlan or read 002f5723-ac3b-4ddd-9cd4-467cfa09a1aa. Inspect endpoint references. Resolve each Endpoint to see its published address and verification status.
3. Endpoint intelligence: request metadata for the two published Devoted bases; optionally SMART or UDAP discovery. View the advertised resource inventory and differences in HTTP behavior.
4. Compare sources: retrieve both representations of the 2027 H6852-026-000 plan, then payer and network. Plan corroboration requires alias-to-identifier, name and dates. Other associations remain contextual.
5. Sample MedicationKnowledge at Devoted. Display its published formulary flags, not a clinical or coverage determination.
6. Observation history: inspect raw response, headers, timestamp, status, digest and export JSON.

## Harvest manifest

Source: natosit-dev/medilacra_fhir_engine at commit 8a372eb4e6d896c270d158bc80d199bd97257ef8. At the initial harvest, the following were byte-preserving text copies, not a reimplementation:

| Original path | Destination under alexandria/harvest | Original blob |
|---|---|---|
| apps/workbench/toolbench/epic_probe.py | epic_probe.py | 9ef7d67d6c60656f5c61caefc0f369edbe6973b6 |
| apps/workbench/toolbench/endpoint_analysis.py | endpoint_analysis.py | ba5711d3574d8ada515f9efff4639811ef430488 |
| apps/workbench/LICENSE | LICENSE (historical; superseded in Alexandria) | d159169d1050894d3ea3b98e1c965c4058208fe1 |

Use existing URL normalization, public DNS check, no-redirect transport policy, limits, timestamp utility and capability resource matrix. New code generalizes bounded GET observation to directory resources and retains error responses. It uses Alexandria's existing atomic_json helper. No synthetic data, bulk collectors, employer-specific configurations, credentials or collected data copied. The original GPLv2 text was retained at harvest. On December 8, 2026, the project owner directed an Apache 2.0 release of Alexandria, including the owner's rights in the two harvested modules. The current root LICENSE applies; the historical license remains available in the original harvest commit and the source repository. See NOTICE. No other repository or prior grant is altered.

## Scope / limitations

Single operator, loopback only. Three fixed public bases, allowlisted directory resource types, explicit GET only, no auth, no retries or redirects, 2 MiB response cap, 15-second socket timeout. Page size capped at 20; server continuation shown but no automatic crawling. Public DNS precheck is not SSRF isolation. No mutation, no patient records, no conformance or endpoint authorization assertions. Use only public directory/formulary information; review observations before sharing. No live evidence committed. Files under ignored Alexandria-Library/directory-observations are separate from the existing package artifact index. History UI is session-scoped; durable JSON survives restart and may be reviewed manually.

The comparison is a known case study, not an identity resolution engine. A resource's declared profile is not a validation result. A server declaration is not proof of runtime capability. A 404 is an observation of a particular request, not proof an endpoint does not exist.

## Acceptance

Unit tests use fake responses, not production traffic. Owner should exercise all four functional tabs and History with real public data, confirm raw evidence is written and retained, and review the actual display before the tutorial. Local runtime and live requests are not claimed until observed.

## Presentation revision (v0.2)

Owner direction: retain Streamlit, use tabs for screen types, present human-readable cards/tables, and collapse JSON/HTTP details at the bottom of each tab. Directory search uses a result picker plus resource card; Relationships has returned-resource counts, grouped lists and a graph using actual references; Endpoint intelligence presents reported counts and accumulated discovery results; Compare sources uses a concise semantic field table. History contains the session observation list. Source labels and publication timestamps remain visible; raw payloads, full request URLs, headers and evidence exports are collapsed. Published endpoint addresses and observed HTTP status remain visible in endpoint intelligence because they are the substantive information being examined. No network calls run just by opening tabs. New view-model functions live in alexandria/directory_views.py; the previously qualified GET/evidence layer and harvested modules are unchanged. Dark teal Streamlit theme is a presentation default. No new dependencies. Offline fixtures are illustrative and never presented as live observations; CI exercises the tabs and mocked requests. Fresh live acceptance and visual review remain owner tasks.

## Unified workspace navigation (2026-12-08)

The sidebar selects Directory workbench (default, all five existing tabs), Library catalog, Search standards, Discover & acquire, or Library maintenance. The original directory graph, query, evidence and projection code is unchanged. Library screens call the existing Library, discover, acquire and index modules directly; there is no duplicate catalog or new acquisition engine. The default standards-library root is `~/Documents/Alexandria-Library`, matching the CLI; use the sidebar to select an existing root or explicitly initialize an empty folder. On WSL this path belongs to the Linux home directory. Directory observations retain their separate existing storage under the repository. Selecting a workspace does not initiate discovery or download. Discovery and plan construction contact the configured publication sources only on explicit actions. Acquisition is a separate action requiring review of the exact plan; downloads and index rebuild run synchronously with the original writer lock. Local import uses trusted operator-specified paths. Document previews are bounded plain text, never executable HTML. No new dependencies. The offline workspace test creates and indexes a temporary local library, checks catalog/search/verification and returns to directory tabs without external requests. Live acquisition and visual review are not yet qualified.
