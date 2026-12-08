"""Alexandria public directory workbench — local Streamlit demo."""
import base64
import json
import time
from collections import Counter

import streamlit as st

from alexandria import directory_workbench as w

st.set_page_config(page_title="Alexandria | Directory Workbench", layout="wide")
st.title("Alexandria")
st.caption("A library on FHIR • public directory workbench • read-only")
st.info("Local operator only. No patient data, clinical transactions, credentials, or conformance claims.")
st.session_state.setdefault("observations", [])
st.session_state.setdefault("selected_search", None)
st.session_state.setdefault("selected_endpoint", None)
st.session_state.setdefault("comparisons", {})

def fetch(base, path, params=()):
    with st.spinner("GET " + path):
        obs = w.observe(base, path, params)
    st.session_state.observations.append(obs)
    return obs

def evidence(obs):
    with st.expander("HTTP request / original response / evidence"):
        st.code("GET " + obs["url"], language=None)
        st.write({k: obs.get(k) for k in ("requested_at", "http_status", "outcome",
                                         "elapsed_seconds", "body_bytes", "body_sha256", "error")})
        st.json(obs.get("headers", []))
        if "body_base64" in obs:
            st.code(base64.b64decode(obs["body_base64"]).decode("utf-8", errors="replace"),
                    language="json" if "document" in obs else "text")
        st.download_button("Download observation JSON", json.dumps(obs, indent=2),
                           file_name="observation.json", mime="application/json",
                           key="download-" + str(id(obs)))

def render(obs):
    st.caption(obs["url"])
    a,b,c = st.columns(3)
    a.metric("HTTP status", obs.get("http_status") or "Not received")
    b.metric("Elapsed seconds", obs.get("elapsed_seconds", 0))
    c.metric("Result", obs.get("outcome", "Unknown"))
    doc = obs.get("document")
    if not isinstance(doc, dict):
        evidence(obs)
        return
    if doc.get("resourceType") == "CapabilityStatement":
        st.subheader("Advertised capabilities")
        st.write("FHIR " + str(doc.get("fhirVersion", "?")) + " · " +
                 str(doc.get("software", {}).get("name", "Unknown software")) + " " +
                 str(doc.get("software", {}).get("version", "")))
        st.dataframe(w.resource_matrix(doc), hide_index=True, use_container_width=True)
        counts = [{"Resource": r.get("type"), "Reported count": ext["valueDecimal"]}
                  for rest in doc.get("rest", []) for r in rest.get("resource", [])
                  for ext in r.get("extension", [])
                  if ext.get("url", "").endswith("#resourceCount") and "valueDecimal" in ext]
        if counts:
            st.caption("Server-reported inventory; not independently counted.")
            st.dataframe(sorted(counts, key=lambda x: x["Reported count"], reverse=True), hide_index=True)
    records = w.resources(doc)
    if records:
        counts = Counter(r["resourceType"] for _,r in records)
        st.write("Returned: " + " · ".join(f"{n} {kind}" for kind,n in counts.items()))
        if "total" in doc:
            st.caption(f"Server-reported search total: {doc['total']}")
        by_ref = {r.get("resourceType", "") + "/" + r.get("id", ""): r for _,r in records}
        def readable(r):
            if r.get("resourceType") == "PractitionerRole":
                practitioner = by_ref.get(r.get("practitioner", {}).get("reference"))
                if practitioner:
                    return w.label(practitioner) + " — " + w.label(r)
            return w.label(r)
        rows = [{**w.row(r, mode), "Name": readable(r)} for mode,r in records]
        st.dataframe(rows, hide_index=True, use_container_width=True)
        index = st.selectbox("Inspect a returned resource", range(len(records)),
                             format_func=lambda i: f"{records[i][1]['resourceType']} — {readable(records[i][1])}",
                             key="record-" + str(id(obs)))
        r = records[index][1]
        st.subheader(readable(r))
        st.caption(f"{r.get('resourceType')}/{r.get('id')} · verification: {w.verification(r)}")
        st.write(w.row(r))
        if r.get("identifier"):
            st.dataframe([{"System": x.get("system"), "Value": x.get("value")} for x in r["identifier"]],
                         hide_index=True, use_container_width=True)
        if r.get("period"):
            st.write("Period", r["period"])
        if r.get("contact") or r.get("telecom"):
            st.write("Contact", r.get("contact", r.get("telecom")))
        if r.get("resourceType") == "MedicationKnowledge":
            st.write("Published formulary attributes (not coverage determination)")
            st.dataframe([{"Attribute": e.get("url", "").rsplit("/",1)[-1],
                           "Value": w.codings(e["valueCodeableConcept"]) if "valueCodeableConcept" in e
                           else str(e.get("valueBoolean", e.get("valueString", "")))}
                          for e in r.get("extension", [])], hide_index=True)
        refs = [(k,ref,d or (w.label(by_ref[ref]) if ref in by_ref else ""))
                for k,ref,d in w.references(r)]
        if refs:
            st.subheader("Relationships")
            st.dataframe([{"Relationship": k, "Reference": ref, "Display": d}
                          for k,ref,d in refs], hide_index=True, use_container_width=True)
            quote = lambda value: json.dumps(str(value), ensure_ascii=False)
            lines = ["digraph {", "rankdir=LR;", "node [shape=box];",
                     "origin [label=" + quote(readable(r)) + "];"]
            for i,(k,ref,d) in enumerate(refs):
                lines += [f"n{i} [label=" + quote(d or ref) + "];",
                          f"origin -> n{i} [label=" + quote(k) + "];"]
            st.graphviz_chart("\n".join(lines + ["}"]))
            choices = [ref for _,ref,_ in refs if "/" in ref and w.allowed_path(ref)]
            if choices and obs["base"] != w.CONTRACT and page == "Directory search":
                target = st.selectbox("Resolve a local reference", choices, key="ref-" + str(id(obs)))
                if st.button("Read referenced resource", key="resolve-" + str(id(obs))):
                    st.session_state.selected_search = fetch(obs["base"], target)
                    st.rerun()
        with st.expander("Selected resource JSON"):
            st.json(r)
    elif doc.get("resourceType") == "Bundle":
        st.warning("No resources returned in this Bundle.")
    elif doc.get("resourceType") == "OperationOutcome":
        st.write(doc.get("issue", []))
    if any(x.get("relation") == "next" for x in doc.get("link", [])):
        st.caption("Next page advertised. This bounded demo does not automatically paginate.")
    evidence(obs)

page = st.sidebar.radio("Workspace", ["Directory search", "Endpoint intelligence", "Compare sources", "Observation history"])
if page == "Directory search":
    base = st.selectbox("Source", [w.NPD, w.DEVOTED])
    preset = st.selectbox("Query", ["Organization by name", "Practitioner by family name",
                                   "Location by city / state", "PractitionerRole by organization",
                                   "InsurancePlan by identifier", "Sample resource", "Read resource by ID"])
    with st.form("search"):
        params = []
        if preset == "Organization by name":
            path = "Organization"
            params = [("name", st.text_input("Name", "Lowell"))]
        elif preset == "Practitioner by family name":
            path = "Practitioner"
            params = [("family", st.text_input("Family name", "Smith"))]
        elif preset == "Location by city / state":
            path = "Location"
            params = [("address-city", st.text_input("City", "Lowell")),
                      ("address-state", st.text_input("State", "MA"))]
        elif preset == "PractitionerRole by organization":
            path = "PractitionerRole"
            params = [("organization", st.text_input("Organization reference", "Organization/1063938934"))]
            if st.checkbox("Include practitioner, organization and location", True):
                params.extend(("_include", "PractitionerRole:" + x) for x in ("practitioner", "organization", "location"))
        elif preset == "InsurancePlan by identifier":
            path = "InsurancePlan"
            params = [("identifier", st.text_input("Identifier (system|value)",
                      "http://cms.gov/medicare/ma-plan-id|H6852-026-000"))]
        else:
            path = st.selectbox("Resource", w.TYPES)
            if preset == "Read resource by ID":
                path += "/" + st.text_input("Logical ID")
        if preset != "Read resource by ID":
            params.append(("_count", str(st.slider("Page size", 1, 20, 5))))
        go = st.form_submit_button("GET")
    if go:
        try:
            st.session_state.selected_search = fetch(base, path, params)
        except (ValueError, OSError) as exc:
            st.error(str(exc))
    if st.session_state.selected_search:
        render(st.session_state.selected_search)
elif page == "Endpoint intelligence":
    base = st.selectbox("Published base", w.BASES)
    path = st.selectbox("Discovery document", w.DISCOVERY)
    if st.button("Retrieve discovery document"):
        st.session_state.selected_endpoint = fetch(base, path)
    if st.session_state.selected_endpoint:
        render(st.session_state.selected_endpoint)
elif page == "Compare sources":
    st.subheader("H6852-026-000 · 2027")
    st.caption("Bounded case study from the December 7 discovery session; no general identity matching.")
    pairs = {
        "Plan": (w.NPD_PLAN, w.DEVOTED_PLAN),
        "Payer": ("Organization/1a33c798-a7df-56d7-a4c4-b1e6ee93e751",
                  "Organization/organization-db342f75-b4a4-4c42-bdbe-01eb64ac5545"),
        "Network": ("Organization/63b7f68a-0919-44a7-8799-c7f856f8f261",
                    "Organization/organization-8ee96498-f86e-45f6-9fc9-a0f06c1636f9")}
    kind = st.radio("Entity", list(pairs), horizontal=True)
    if st.button("Retrieve both representations"):
        left,right = pairs[kind]
        a = fetch(w.NPD, left)
        if a["http_status"] in (429,503):
            st.warning("Service backpressure; second request not sent.")
        else:
            time.sleep(2)
            b = fetch(w.DEVOTED, right)
            st.session_state.comparisons[kind] = (a,b)
    if kind in st.session_state.comparisons:
        a,b = st.session_state.comparisons[kind]
        ar,br = a.get("document", {}), b.get("document", {})
        if a["outcome"] == b["outcome"] == "expected_resource":
            if kind == "Plan":
                st.write("Identifier, name and period corroborated" if w.plan_match(ar,br)
                         else "Expected plan association not corroborated by this response")
            else:
                st.caption("Proposed contextual association from the previously matched plan. No shared identifier established.")
            st.dataframe(w.compare_rows(ar,br), hide_index=True, use_container_width=True)
        else:
            st.warning("Both expected resources are required for comparison.")
        evidence(a)
        evidence(b)
else:
    st.subheader("Session observations")
    st.caption(f"Durable JSON evidence is written under {w.OBS_ROOT}; the standards catalog is unchanged.")
    if st.session_state.observations:
        st.dataframe([{k:o.get(k) for k in ("requested_at","url","http_status","outcome","body_sha256")}
                      for o in st.session_state.observations], hide_index=True)
        idx = st.selectbox("Inspect observation", range(len(st.session_state.observations)),
                           format_func=lambda i: st.session_state.observations[i]["url"])
        render(st.session_state.observations[idx])
