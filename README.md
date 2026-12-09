# Alexandria

**A library on FHIR.**

Alexandria is a local-first reference and research workstation for healthcare interoperability. It brings together two kinds of information:

- **The library of specifications:** published FHIR standards, implementation guides, terminology, packages and documentation.
- **The library of observations:** what publicly accessible FHIR directories and endpoints actually return when interrogated.

The same application can be used to find a specification, explore a public provider directory, understand relationships between healthcare entities, inspect a server's advertised capabilities, compare representations of an insurance plan, and return to the original evidence.

Alexandria is not a clinical data generator, transaction router, FHIR server, conformance authority or replacement for a public directory. It is a tool for collecting, organizing, retrieving and examining interoperability knowledge.

> "Yes, harvest. We don't need synthetic patient data. This is a library on FHIR 😜"
>
> — Project owner, December 2026

## Contents

- [Why Alexandria exists](#why-alexandria-exists)
- [What it does](#what-it-does)
- [Quick start](#quick-start)
- [The standards library](#the-standards-library)
- [The directory workbench](#the-directory-workbench)
- [A reproducible NPD exploration](#a-reproducible-npd-exploration)
- [Architecture and storage](#architecture-and-storage)
- [Evidence and interpretation](#evidence-and-interpretation)
- [Development history and owner prompts](#development-history-and-owner-prompts)
- [Testing and qualification](#testing-and-qualification)
- [Scope and limitations](#scope-and-limitations)
- [Future directions](#future-directions)
- [Provenance and licensing](#provenance-and-licensing)

## Why Alexandria exists

FHIR documentation is distributed across releases, publication sites, package registries, repositories and implementation guides. Operational FHIR information is distributed across directories and independently operated endpoints.

A standard may specify an interaction; a directory may publish an endpoint; the destination may advertise a capability; an actual request may reveal something different. These statements are related, but they are not interchangeable.

Alexandria makes these materials available in a local research environment while keeping their sources and evidentiary status distinct. The goal is not to hide FHIR. It is to make FHIR understandable without requiring every person to read raw JSON or reconstruct resource relationships by hand.

Three design principles:

1. **Preserve before interpreting.** Keep the source material and observations rather than replacing them with a summary.
2. **Associate rather than overwrite.** Different representations of the same entity can contribute complementary information; preserve each source.
3. **Reuse before building.** Ordinary HTTP, existing standards, published directories and existing software already provide much of the required infrastructure.

## What it does

The Streamlit application has a sidebar for the major workspaces. The directory workbench has its own tabs.

| Workspace | Functionality |
|---|---|
| Directory workbench | Search public directories, explore references, inspect endpoints, compare sources, review observations |
| Library catalog | Browse configured collections, acquired artifacts, versions, manifests and acquisition snapshots |
| Search standards | Search the local full-text index; filter by specification, version, artifact kind, resource type, collection and FHIR version |
| Discover & acquire | Discover published releases, prepare acquisition plans, inspect missing dependencies, compare versions and execute approved downloads |
| Library maintenance | Import trusted local files/directories, rebuild or repair the index, verify preserved artifact hashes, inspect activity and export inventory |

The directory screens prioritize human-readable cards, tables, counts and relationship graphs. Original request URLs, headers, payloads and evidence downloads are retained in collapsed panels.

Opening the application or selecting a workspace does not initiate remote discovery or acquisition.

## Quick start

### Requirements

- Python 3.12 or newer.
- Git and a shell.
- A local browser for the Streamlit interface.
- Internet access for public endpoint queries and standards discovery/acquisition. Previously collected standards can be searched locally without Internet access.

### Install

```bash
mkdir -p ~/code
cd ~/code
git clone https://github.com/natosit-dev/Alexandria.git
cd Alexandria

python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -e . -r requirements-directory.txt
```

If using an existing compatible Conda environment, activate it instead of creating the virtual environment. The initial directory-workbench qualification used the owner's Python 3.13 `diet` environment.

### Launch

```bash
python -m streamlit run directory_app.py \
  --server.address 127.0.0.1 \
  --server.port 8505
```

Open [http://localhost:8505](http://localhost:8505).

The directory workbench can be used immediately. The standards library has a separate initialization step; choose an existing library directory or initialize an empty directory through a standards workspace in the sidebar.

The application is intended for a trusted local operator, not as a publicly exposed multi-user service.

## The standards library

Alexandria's original purpose was to assemble a local reference collection. It discovers published releases, prepares a reviewable acquisition plan, preserves acquired bytes and their provenance, extracts supported artifacts, and builds a searchable SQLite index.

The CLI and the Streamlit standards workspaces use the same library implementation. There is no second catalog maintained by the UI.

### Collections

Collection configuration is defined in [alexandria/collections.json](alexandria/collections.json). It describes discovery scope and priorities, not a claim that every guide has been downloaded.

| Priority | Collections |
|---|---|
| P0 | Base FHIR (R4, R4B, R5), US Core, HL7 terminology, extensions, Da Vinci prior authorization (CRD, DTR, PAS) |
| P1 | Other Da Vinci, SMART App Launch, CDS Hooks, Structured Data Capture, Bulk Data, FAST, HL7 v2 to FHIR, cross-version packages, PIQI |

Discovery uses publication information to identify current stable releases and reports unresolved sources or release selection problems. Base FHIR retains its R4, R4B and R5 release lines. It does not simply assume that an artifact named "latest" is the desired release.

Supported acquisition targets include FHIR packages, discovered publication HTML archives, publisher-provided Markdown and supplementary artifacts, subject to availability and the plan settings. Dependency planning is based on declared package dependencies.

### CLI walkthrough

The default library folder is `~/Documents/Alexandria-Library`. On WSL this refers to the Linux home directory. Set `--library` before the command to use a different folder.

```bash
alexandria --help
alexandria collections
alexandria init

# Discover current published releases for a limited collection.
alexandria discover --collections us-core --output discovery.json

# Prepare a package-only acquisition plan.
alexandria plan --collections us-core \
  --packages-only --no-supplements --output plan.json
```

Inspect `plan.json` before executing it. Full publication archives, examples and supplementary packages can be large.

```bash
# Explicitly acquire the reviewed artifacts and rebuild the index.
alexandria pull plan.json

# Plan missing declared dependencies without acquiring them.
alexandria dependencies --output dependencies.json

# Search locally.
alexandria search "Patient" --specification hl7.fhir.us.core

# Check for published versions not yet acquired.
alexandria updates --collections us-core

# Verify the preserved bytes and export inventory.
alexandria verify
alexandria export --output inventory.json
alexandria activity
```

Other local operations:

```bash
alexandria import /path/to/trusted/standards-artifact
alexandria index
alexandria index --repair
```

The Streamlit application exposes these operations through its standards workspaces. Acquisition is an explicit action requiring review of the exact plan. Index rebuilds and acquisitions use the existing library writer lock. Progress is synchronous; no background collection is implied.

## The directory workbench

The second part of Alexandria began with a practical question: how can someone explore the CMS National Provider Directory and make sense of the returned information?

Rather than build a new HTTP client from scratch, Alexandria harvested existing Medilacra endpoint discovery and capability analysis modules, then added directory-specific projections and a visual interface.

The workbench currently supports these three fixed public bases:

| Source | Base |
|---|---|
| CMS National Provider Directory | `https://directory.cms.gov/fhir` |
| Devoted Health | `https://fhir.devoted.com/fhir` |
| Devoted contract-specific published address | `https://fhir.devoted.com/H6852/2027` (discovery requests only) |

Their availability and responses are not guaranteed. The third address was retained specifically because it produced an informative negative observation during the initial experiment.

### Directory search

Search by organization name, practitioner family name, location city/state or plan identifier. Sample a supported resource type or read a resource by its logical ID.

The workbench presents a result list and a selected-resource card with recognizable names, identifiers, addresses, contacts, plan periods, profiles and related entities where supplied. References can be explicitly resolved against the same permitted base.

### Relationships

Retrieve PractitionerRole records for an organization and request included practitioners, organizations and locations.

Results are grouped by resource type, with counts and a graph derived from actual references between returned resources. Included resources are used to resolve names where possible.

The graph is deliberately allowed to be complex. A provider directory is not a flat list; the complexity of roles and relationships is part of the information being demonstrated.

Counts describe the returned response, not the complete population of an organization.

### Endpoint intelligence

Retrieve a CapabilityStatement, SMART configuration or UDAP discovery document. Inspect observed HTTP status, server implementation, FHIR version, declared profiles, interactions, search parameters and server-reported resource inventory when available.

The application records positive and negative discovery outcomes. A failed discovery request does not establish that the whole endpoint is unavailable or that it lacks authentication controls.

### Compare sources

The initial case study compares the 2027 Medicare Advantage plan `H6852-026-000`, its payer and its provider network, as represented by CMS NPD and Devoted.

Alexandria presents corresponding fields without merging or rewriting the source FHIR resources. The plan association is corroborated using the observed alias-to-identifier correspondence, name and coverage dates. Payer and network associations are contextual, not independently established shared identifiers.

This is a bounded case study, not a general entity-resolution engine.

### History

Review session observations and inspect or download their underlying evidence. A session history is not the same as the durable observation store: saved JSON persists after the application restarts, while the History tab displays the current session.

## A reproducible NPD exploration

The original discovery experiment was performed with cURL and jq before any directory-workbench code was written. The following reproduces the essential method. Use a small page size, make requests deliberately and inspect the returned results before following references.

### 1. Discover the public API

```bash
export NPD="https://directory.cms.gov/fhir"

curl -sS "$NPD/metadata" | jq '{
  fhirVersion,
  resources: [.rest[].resource[].type]
}'
```

### 2. Search for organizations

```bash
curl -sS -G "$NPD/Organization" \
  --data-urlencode "name=Lowell" \
  --data-urlencode "_count=5" | jq .
```

Choose a returned organization and use its logical ID, not an assumed identifier transformation.

### 3. Retrieve roles and related resources

```bash
ORG_ID="REPLACE_WITH_RETURNED_ID"

curl -sS -G "$NPD/PractitionerRole" \
  --data-urlencode "organization=Organization/$ORG_ID" \
  --data-urlencode "_include=PractitionerRole:practitioner" \
  --data-urlencode "_include=PractitionerRole:organization" \
  --data-urlencode "_include=PractitionerRole:location" \
  --data-urlencode "_count=5" | jq .
```

The initial Lowell Anesthesia Associates example returned 5 matching roles and 8 included resources (5 practitioners, 2 locations and 1 organization). The actual response may change.

### 4. Discover a payer endpoint from a directory record

```bash
curl -sS "$NPD/InsurancePlan/002f5723-ac3b-4ddd-9cd4-467cfa09a1aa" | jq .
curl -sS "$NPD/Endpoint/c39bff0c-2bee-40ec-b12b-d86ad7620f2a" | jq .
curl -sS "$NPD/Endpoint/81064798-d16d-4f05-853c-62ca44704bc3" | jq .
```

The sampled plan listed two FHIR REST endpoints. Both were published as active with incomplete verification status.

### 5. Interrogate the published destinations

```bash
export DEVOTED="https://fhir.devoted.com/fhir"

curl -i --max-time 30 "$DEVOTED/metadata"
curl -i --max-time 30 "https://fhir.devoted.com/H6852/2027/metadata"
```

In the December 7–8, 2026 discovery session, the first request returned a FHIR R4 CapabilityStatement identifying HAPI FHIR 6.6.0. The second returned HTTP 404 with an HTML response. These are historical observations of specific requests, not promises about current availability.

The sampled payer server advertised approximately 8.36 million resources across eight major resource types, dominated by PractitionerRole. These were server-reported counts, not independently enumerated records.

### 6. Reconcile the plan across publishers

```bash
curl -sS -G "$DEVOTED/InsurancePlan" \
  --data-urlencode "identifier=http://cms.gov/medicare/ma-plan-id|H6852-026-000" \
  | jq .

curl -sS "$DEVOTED/MedicationKnowledge?_count=1" | jq .
```

The initial experiment retrieved public Plan-Net insurance plan and practitioner-role records, plus a Drug Formulary medication record. The same insurance plan was represented using NDH in NPD and Plan-Net at the payer. The national directory supplied endpoint references; the payer supplied administrative contacts and a coded plan type.

The formulary record contained plan-specific administrative information, including prior authorization, step therapy and quantity limit flags. This was published information, not an individual coverage decision or an authenticated prior authorization transaction.

### 7. Show the same information in Alexandria

Use the Directory search, Relationships, Endpoint intelligence and Compare sources tabs to repeat the exploration. The pedagogical progression is:

| Tool | Purpose |
|---|---|
| cURL | Show the underlying HTTP interaction |
| Postman | Construct requests and inspect structured responses |
| Alexandria | Interpret returned information, traverse relationships, compare sources and preserve evidence |

No proprietary routing network or new clinical transaction infrastructure was needed for this public, read-only experiment.

See [the NPD workbench notes](docs/NPD_WORKBENCH.md) for the UI walkthrough, exact case-study IDs, harvest manifest and operational boundaries. The comparison is not a claim of NDH or Plan-Net conformance.

## Architecture and storage

```mermaid
flowchart LR
    S["Standards publishers and package registries"] --> D["Release discovery and acquisition planning"]
    D --> A["Explicit acquisition / local import"]
    A --> L["Standards library: preserved artifacts and manifests"]
    L --> I["SQLite search index"]
    P["Public directory and payer endpoints"] --> O["Bounded GET observations"]
    O --> E["Raw evidence and response digest"]
    O --> V["Resource and relationship projections"]
    I --> U["Alexandria Streamlit workspaces"]
    L --> U
    V --> U
    E --> U
```

The standards and observation stores are currently separate. The UI integrates their access, not their underlying storage schemas.

| Module | Responsibility |
|---|---|
| `alexandria/library.py` | Local library, preserved artifacts, manifests, source records, snapshots, events and integrity verification |
| `alexandria/discover.py` | Publication discovery, release selection, acquisition/dependency plans and update reports |
| `alexandria/acquire.py` | Acquisition, bounded extraction and local import |
| `alexandria/index.py` | Search index, metadata extraction, local search and document lookup |
| `alexandria/cli.py` | CLI access to the standards-library operations |
| `alexandria/directory_workbench.py` | Bounded directory requests, observation capture, reference extraction and case-study comparison |
| `alexandria/directory_views.py` | Human-readable projections of directory resources and capabilities |
| `alexandria/harvest/` | Reused Medilacra endpoint probe and capability analysis code |
| `alexandria/library_workspace.py` | Streamlit interface over existing standards-library operations |
| `directory_app.py` | Unified Streamlit entry point and directory presentation |
| `tests/` | Offline tests and UI interaction checks |

### Local storage

```text
~/Documents/Alexandria-Library/
  library.json
  artifacts/sha256/       preserved original bytes
  manifests/artifacts/    artifact provenance
  manifests/snapshots/    acquisition plans and outcomes
  sources/                discovery source bytes
  extracted/              materialized files
  logs/                   activity records
  tmp/                    temporary working files
  index.sqlite            rebuildable search index

<repository>/Alexandria-Library/
  directory-observations/  durable public-directory request/response records
```

The standards library path is configurable. Directory observations retain the current repository-relative location. The SQLite index is a derived view, not the authoritative source of the preserved standards artifacts.

## Evidence and interpretation

Alexandria distinguishes several kinds of claims:

| Information class | Example |
|---|---|
| Normative specification | An implementation guide defines a profile or interaction |
| Published directory assertion | A directory labels an endpoint active |
| Server declaration | A CapabilityStatement lists a supported resource or profile |
| Direct observation | A particular GET returns HTTP 200 and a particular payload |
| Derived interpretation | Two plan representations appear to describe the same plan |
| Independent assessment | A separately executed conformance test with documented results |

The first five can be represented in Alexandria's current workflows to varying degrees. Independent assessment is a distinct evidence class, not an implemented certification service.

An observation preserves request URL and method, timestamps, HTTP status, headers, response bytes (when within the capture limit), SHA-256 digest, parsed JSON when available, elapsed time and outcome. Error responses are valuable observations too.

A profile declaration is not a validation result. A published endpoint status is not proof of reachability. An HTTP 200 is not proof of correct semantics. A 404 does not establish that a server has no useful functionality.

Preserve the raw response, then derive the presentation. Do not replace the evidence with the presentation.

## Development history and owner prompts

Selected verbatim owner prompts are reproduced here to explain the decisions that shaped the project. They are not an exhaustive chat transcript.

### 1. Establish a local reference library — December 2, 2026

> "I want to create a collection of FHIR documentation. Does it all exist in github somewhere already?"

The original standards-library work focused on acquiring, preserving and indexing published FHIR reference materials, rather than republishing the standards themselves.

### 2. Begin with existing infrastructure — December 7–8, 2026

> "So my first assumption is- I don't necessarily need to build anything at all? I could start by hitting the endpoints with curl, move to postman to send a request and receive the payload. THEN I could use Alexandria to show something fancy"

The initial NPD exploration used primitive tools to establish what was actually available. The resulting observations informed the workbench instead of the workbench dictating the experiment.

> "I should take the functionality out of the FHIR workbench and stick it in Alexandria 🔥🤯"
>
> "Yes, harvest. We don't need synthetic patient data. This is a library on FHIR 😜"

The existing Medilacra endpoint modules were copied with provenance and their original license. The Medilacra repository was left intact. Alexandria added the directory-specific observation and presentation logic without bringing over the synthetic clinical data machinery.

### 3. Make returned data intelligible

> "Ok, so I want to add more Alexandria to the presentation to make the data that's returned easier to see. CLI will show the basics of how to hit the endpoints, postman will show how to do the same with a simple application, Alexandria will show human readable data in a way that makes sense"

> "Yeah, Streamlit is fine for this. We can use tabs for screen types. Add human readable cards/tables. Put JSON and https stuff collapsed at the very bottom. Rest looks good- go build it"

The presentation was refactored into the current tabbed interface. Human-readable projections became the primary view, with raw data and evidence retained below. Published endpoint addresses and HTTP outcomes remain visible where they are the substantive information under examination.

### 4. Preserve meaningful complexity and restore the original library

> "I actually like the sprawling graph for now, shows the complexity. 
>
> Can we add the sidebar back with the other Alexandria functionality we had before?"

The relationship graph was retained. The existing standards-library functions were exposed alongside the directory workbench instead of replacing one application with another.

### 5. Qualify the implementation before merging

[Pull request #1](https://github.com/natosit-dev/Alexandria/pull/1) integrated the directory workbench and unified navigation. Development used an AI-assisted implementation workflow with owner review, local execution, live public API exploration, screenshots and repeated offline tests. The owner retained control of the merge.

## Testing and qualification

Run the directory and integrated-library tests without sending live endpoint requests:

```bash
python -m compileall -q alexandria directory_app.py

python -m unittest discover \
  -s tests \
  -p 'test_directory_*.py' \
  -v
```

### Recorded owner qualification — December 8, 2026

Tested PR head:

```text
0e5bbac66d221484eb179146b2edb197c1f52aeee1fb321a9d1d11ba705a4883
```

Owner terminal result:

```text
Ran 9 tests in 3.937s

OK
```

| Test | Result |
|---|---|
| Local library, import/index/search/integrity and return to directory workspace | PASS |
| Directory tab interactions using mocked responses | PASS |
| Bundle projection | PASS |
| Human-readable fields | PASS |
| Inventory and comparison | PASS |
| Bounded request URLs | PASS |
| Bounded plan identity corroboration | PASS |
| Response preservation and digest | PASS |
| Resource projection | PASS |

This is a recorded local result for the nine-test directory suite at the identified revision, not a claim that all repository tests or all production scenarios have passed. Owner screenshots also established live directory exploration and visual operation before the restored sidebar was integrated.

The corresponding GitHub Actions [branch run](https://github.com/natosit-dev/Alexandria/actions/runs/48077968712) and [PR run](https://github.com/natosit-dev/Alexandria/actions/runs/48077982798) failed during Git checkout with missing remote refs. The jobs did not reach Python setup or test execution. Repeating them produced the same checkout failure. The local test run was used to qualify the identified revision separately.

Streamlit emitted nonfatal `ScriptRunContext` and `use_container_width` deprecation warnings. These remain known maintenance items.

PR #1 was merged after owner review. Broad live standards acquisition, independent conformance and production deployment are not qualified by the recorded offline tests.

## Scope and limitations

- The directory workbench is a single-operator, local, read-only application. No authentication, patient resources, clinical workflow simulation, write transactions or prior authorization execution.
- Public directory requests use three permitted bases, allowlisted resource paths, explicit GET, no automatic redirects or retries, a 2 MiB response limit and a 15-second socket timeout. Public DNS checks are not complete SSRF isolation.
- Search page size is capped at 20 requested matches; included resources may increase response size. Pagination is indicated but not automatically traversed.
- The comparison screen is a fixed case study. It does not implement general-purpose identity resolution or certify data equivalence.
- Local standards acquisition and import write to the configured library folder. Review plans and local paths before executing them. Publication archives can be large.
- Document previews are bounded plain text, not an executable HTML browser.
- Library and observation stores are separate. Durable observation browsing across sessions and a unified cross-store index are not implemented.
- Publicly accessible data can still include sensitive or personal information. Review captured evidence before sharing; do not use this application to collect patient data.

## Future directions

Possible extensions, not current deliverables:

- Navigate from an observed profile or capability to its corresponding locally preserved specification.
- Expand directory sources and empirical characterization with explicit scope and provenance.
- Build persistent observation browsing and reusable research queries.
- Improve cross-source association methods without losing source identity.
- Incorporate independently produced conformance evidence without collapsing it into connectivity or capability observations.

The immediate goal is to make the existing information useful, not to create another mandatory intermediary in healthcare exchange.

## Provenance and licensing

The directory workbench harvests two modules and their original license from [Medilacra FHIR Engine](https://github.com/natosit-dev/medilacra_fhir_engine), source commit `8a372eb4e6d896c270d158bc80d199bd97257ef8`:

- `apps/workbench/toolbench/epic_probe.py`
- `apps/workbench/toolbench/endpoint_analysis.py`

The modules were originally harvested with the source project's GPLv2 license. On December 8, 2026, the project owner directed that Alexandria, including the owner's rights in these modules, be released under Apache 2.0. The original harvest and its license remain documented in Git history. See [NOTICE](NOTICE) and the [harvest manifest](docs/NPD_WORKBENCH.md).

The harvested module contents were checked against the source after copying. No synthetic patient generator, employer-specific configuration, credentials or live observation dataset was copied into the repository.

Alexandria source code and project documentation are licensed under the [Apache License, Version 2.0](LICENSE), to the extent the project owner holds the applicable rights. This grant does not change the licenses of other repositories, earlier distributions, dependencies, or acquired standards and other third-party artifacts. Those retain their respective terms.

### Project references

- [CMS National Provider Directory](https://directory.cms.gov/)
- [HL7 FHIR](https://hl7.org/fhir/)
- [HL7 National Directory of Healthcare Providers and Services IG](https://build.fhir.org/ig/HL7/fhir-us-ndh/)
- [HL7 Da Vinci PDex Plan-Net](https://hl7.org/fhir/us/davinci-pdex-plan-net/)
- [HL7 Da Vinci Drug Formulary](https://hl7.org/fhir/us/davinci-drug-formulary/)
- [NPD workbench development and operational notes](docs/NPD_WORKBENCH.md)

---

Alexandria: the library of specifications and the library of observations.

**This time, we put it on FHIR ourselves.**
