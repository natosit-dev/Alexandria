"""Alexandria public directory workbench — local Streamlit presentation."""
import base64
import json
import time
from collections import defaultdict
from urllib.parse import urlsplit

import streamlit as st

from alexandria import directory_workbench as w
from alexandria import directory_views as v
from alexandria import library_workspace

st.set_page_config(page_title="Alexandria | Directory Workbench", layout="wide")
st.title("Alexandria")
st.caption("A library on FHIR · Standards and directory workbench")
workspace = st.sidebar.radio("Alexandria workspace", library_workspace.PAGES, key="alexandria-workspace")
if workspace != library_workspace.PAGES[0]:
    library_workspace.render(workspace)
    st.stop()
st.caption("Read-only, local use. Published data and observed behavior, not conformance or coverage determinations.")
for key, default in (("observations", []), ("selected_search", None),
                     ("relationships", None), ("endpoint_results", {}),
                     ("comparisons", {}), ("resolved", {})):
    st.session_state.setdefault(key, default)

def fetch(base, path, params=()):
    try:
        with st.spinner("Retrieving " + path.split("/")[0] + "…"):
            obs = w.observe(base, path, params)
        st.session_state.observations.append(obs)
        return obs
    except (ValueError, OSError) as exc:
        st.error(str(exc))
        return None

def source(base):
    return v.SOURCE_NAMES.get(base, base)

def caption(obs):
    st.caption(source(obs["base"]) + " · observed " + obs.get("requested_at", "")[:19] + " UTC")

def evidence(obs, key):
    with st.expander("HTTP request, raw response & evidence — " + source(obs["base"]), expanded=False):
        st.code("GET " + obs["url"], language=None)
        st.json({k: obs.get(k) for k in ("requested_at", "http_status", "outcome",
                "elapsed_seconds", "body_bytes", "body_sha256", "error")})
        st.json(obs.get("headers", []))
        if "body_base64" in obs:
            st.code(base64.b64decode(obs["body_base64"]).decode("utf-8", errors="replace"),
                    language="json" if "document" in obs else "text")
        st.download_button("Download observation JSON", json.dumps(obs, indent=2),
                           file_name="observation.json", mime="application/json",
                           key=key+"-download")

def key_values(fields):
    for label, value in fields:
        left, right = st.columns([1, 2])
        left.caption(label)
        right.text(value)

def bars(rows, *, maximum=None):
    maximum = maximum or max((n for _, n in rows), default=1) or 1
    for label, n in rows:
        st.progress(min(1.0, max(0.0, n/maximum)), text=f"{label}   ·   {n:,.0f}")

def result_error(obs):
    doc = obs.get("document") or {}
    if obs.get("http_status") != 200 or obs.get("outcome") not in ("expected_resource", "discovery_json"):
        st.warning(f"Request result: HTTP {obs.get('http_status') or 'not received'} — "
                   + str(obs.get("outcome", "unknown")).replace("_", " "))
        if isinstance(doc, dict) and doc.get("resourceType") == "OperationOutcome":
            for issue in doc.get("issue", []):
                st.text(issue.get("diagnostics") or w.codings(issue.get("details")) or issue.get("code", ""))
        return True
    return False

def records_for(obs):
    return w.resources(obs.get("document"))

def resource_card(r, index, base):
    with st.container(border=True):
        st.caption(r.get("resourceType", "Resource") + " · " + source(base))
        st.subheader(v.readable(r, index))
        key_values(v.summary(r, index))
        if r.get("resourceType") == "MedicationKnowledge":
            st.caption("Published formulary attributes; not an individual coverage determination.")

def refs_table(r, index):
    refs = v.reference_rows(r, index)
    if refs:
        st.markdown("**Related entities**")
        st.table([{"Relationship": x["relation"], "Entity": x["label"],
                   "Evidence": x["resolution"]} for x in refs])
    return refs

def resolution_controls(refs, index, base, key, collected):
    choices = {x["reference"]: x["label"] for x in refs
               if "/" in x["reference"] and w.allowed_path(x["reference"])}
    if not choices:
        return
    target = st.selectbox("Related resource", list(choices),
                          format_func={ref: label + " · " + ref.split("/")[0] for ref, label in choices.items()}.__getitem__,
                          key=key+"-reference")
    state_key = (key, base, target)
    if st.button("Read related resource", key=key+"-resolve"):
        obs = fetch(base, target)
        if obs:
            st.session_state.resolved[state_key] = obs
    obs = st.session_state.resolved.get(state_key)
    if obs:
        if not result_error(obs):
            for _,r in records_for(obs):
                resource_card(r, index, base)
        collected.append(obs)

def bundle_info(obs, records):
    counts = v.bundle_counts(records)
    with st.container(border=True):
        st.subheader(f"{len(records):,} resources returned")
        caption(obs)
        if obs.get("document", {}).get("total") is not None:
            st.caption(f"Server-reported search total: {obs['document']['total']:,}")
        bars([(f"{kind} · {mode}", n) for (kind,mode),n in counts.items()])
        if any(x.get("relation") == "next" for x in obs.get("document", {}).get("link", [])):
            st.caption("Next page available; counts describe this response only.")

def role_query(base, org, page_size=5, include=True):
    params = [("organization", org), ("_count", str(page_size))]
    if include:
        params.extend(("_include", "PractitionerRole:" + x) for x in ("practitioner","organization","location"))
    return fetch(base, "PractitionerRole", params)

def graph(records, index):
    # Only actual resource references within the returned bundle. No invented links.
    edges = []
    for _,r in records:
        origin = r.get("resourceType","") + "/" + r.get("id","")
        for x in v.reference_rows(r,index):
            if x["reference"] in index and origin in index:
                edges.append((origin,x["reference"],x["relation"]))
    if not edges:
        st.caption("No references between returned resources were resolved within this response.")
        return
    nodes = sorted({n for a,b,_ in edges for n in (a,b)})
    ids = {n:f"n{i}" for i,n in enumerate(nodes)}
    quote = lambda val: json.dumps(str(val), ensure_ascii=False)
    lines = ["digraph {", "rankdir=LR;", "node [shape=box, style=rounded];"]
    for n in nodes:
        label = v.readable(index[n],index) + "\n" + index[n]["resourceType"]
        lines.append(ids[n]+" [label="+quote(label)+"];")
    for a,b,relation in dict.fromkeys(edges):
        lines.append(ids[a]+" -> "+ids[b]+" [label="+quote(relation)+"];")
    st.graphviz_chart("\n".join(lines+["}"]))

search_tab, relationship_tab, endpoint_tab, compare_tab, history_tab = st.tabs(
    ["Directory search", "Relationships", "Endpoint intelligence", "Compare sources", "History"])

with search_tab:
    st.header("Explore the directory")
    c1,c2 = st.columns([1,2])
    base = c1.selectbox("Source", [w.NPD,w.DEVOTED], format_func=source, key="search-source")
    preset = c2.selectbox("Search by", ["Organization name", "Practitioner family name",
                  "Location city / state", "InsurancePlan identifier", "Sample resource",
                  "Read resource by ID"], key="search-kind")
    with st.form("search"):
        params = []
        if preset == "Organization name":
            path = "Organization"
            params = [("name", st.text_input("Name", "Lowell", key="org-name"))]
        elif preset == "Practitioner family name":
            path = "Practitioner"
            params = [("family", st.text_input("Family name", "Smith", key="family"))]
        elif preset == "Location city / state":
            path = "Location"
            a,b = st.columns(2)
            params = [("address-city", a.text_input("City","Lowell",key="city")),
                      ("address-state", b.text_input("State","MA",key="state"))]
        elif preset == "InsurancePlan identifier":
            path = "InsurancePlan"
            params = [("identifier", st.text_input("Identifier (system|value)",
                       "http://cms.gov/medicare/ma-plan-id|H6852-026-000",key="identifier"))]
        else:
            path = st.selectbox("Resource type", w.TYPES, key="sample-type")
            if preset == "Read resource by ID":
                path += "/" + st.text_input("Logical ID",key="read-id")
        if preset != "Read resource by ID":
            params.append(("_count", str(st.slider("Page size",1,20,5,key="search-count"))))
        go = st.form_submit_button("Search", type="primary")
    if go:
        st.session_state.selected_search = fetch(base,path,params)
        st.session_state.pop("search-picked", None)
    obs = st.session_state.selected_search
    if obs:
        collected = [obs]
        if not result_error(obs):
            records = records_for(obs)
            if records:
                index = v.resource_index(records)
                caption(obs)
                st.markdown(f"**{len(records):,} returned records**")
                left,right = st.columns([2,3])
                # Snapshot labels: tab bodies share module scope, so delayed widget
                # formatters must not close over records/index that later tabs rebind.
                with left:
                    picked = st.radio("Search results", range(len(records)),
                                      format_func=tuple(v.readable(r, index) for _, r in records).__getitem__,
                                      key="search-picked")
                r = records[picked][1]
                with right:
                    resource_card(r,index,obs["base"])
                    refs = refs_table(r,index)
                    resolution_controls(refs,index,obs["base"],"search-"+str(picked),collected)
                    if r.get("resourceType") == "Organization" and r.get("id"):
                        if st.button("Explore practitioner relationships",key="search-related"):
                            st.session_state.relationships = role_query(obs["base"],"Organization/"+r["id"])
                            st.info("Relationship results are ready in the Relationships tab.")
                if any(x.get("relation")=="next" for x in obs.get("document",{}).get("link",[])):
                    st.caption("Additional results available; showing the returned page only.")
            else:
                st.info("No directory resources returned.")
        for i,item in enumerate(collected):
            evidence(item,"search-evidence-"+str(i))

with relationship_tab:
    st.header("Relationship explorer")
    st.caption("Practitioner roles connect people, organizations and locations.")
    a,b = st.columns([1,2])
    base = a.selectbox("Source",[w.NPD,w.DEVOTED],format_func=source,key="rel-source")
    org = b.text_input("Organization reference","Organization/1063938934",key="rel-org")
    c,d = st.columns(2)
    count = c.slider("Matching role page size",1,20,5,key="rel-count")
    include = d.checkbox("Include practitioners, organizations & locations",True,key="rel-includes")
    if st.button("Explore relationships",type="primary",key="rel-fetch"):
        st.session_state.relationships = role_query(base,org,count,include)
    obs = st.session_state.relationships
    if obs:
        collected = [obs]
        if not result_error(obs):
            records = records_for(obs)
            index = v.resource_index(records)
            bundle_info(obs,records)
            if records:
                st.subheader("Relationship overview")
                graph(records,index)
                groups = defaultdict(list)
                for mode,r in records:
                    groups[r["resourceType"]].append((mode,r))
                for kind,group in groups.items():
                    with st.container(border=True):
                        st.markdown(f"**{kind} · {len(group)}**")
                        rows = []
                        for mode,r in group:
                            row = w.row(r,mode)
                            refs = v.reference_rows(r,index)
                            rows.append({"Name":v.readable(r,index), "Type / specialty":row["Type / specialty"],
                                         "Address":row["Address"],"Match":mode,
                                         "Related entities":"; ".join(x["label"] for x in refs)})
                        st.dataframe(rows,hide_index=True,use_container_width=True)
                selected = st.selectbox("Inspect a resource",range(len(records)),
                    format_func=tuple(v.readable(r, index)+" · "+r["resourceType"] for _, r in records).__getitem__,
                    key="rel-selected-"+str(id(obs)))
                r = records[selected][1]
                resource_card(r,index,obs["base"])
                resolution_controls(refs_table(r,index),index,obs["base"],"rel-"+str(selected),collected)
        for i,item in enumerate(collected):
            evidence(item,"rel-evidence-"+str(i))

with endpoint_tab:
    st.header("Endpoint intelligence")
    a,b = st.columns(2)
    base = a.selectbox("Published endpoint",w.BASES,format_func=source,key="endpoint-base")
    path = b.selectbox("Discovery document",w.DISCOVERY,
                       format_func=lambda x: {"metadata":"CapabilityStatement",".well-known/smart-configuration":"SMART configuration",
                                              ".well-known/udap":"UDAP configuration"}[x],key="endpoint-path")
    if st.button("Retrieve discovery document",type="primary",key="endpoint-fetch"):
        obs = fetch(base,path)
        if obs:
            st.session_state.endpoint_results[(base,path)] = obs
    results = st.session_state.endpoint_results
    for (b,p),obs in results.items():
        if (b,p) != (base,path):
            continue
        with st.container(border=True):
            st.subheader(source(b))
            st.text(b)
            caption(obs)
            st.metric("Observed HTTP status",obs.get("http_status") or "Not received")
            if not result_error(obs):
                doc = obs.get("document",{})
                if doc.get("resourceType") == "CapabilityStatement":
                    software = doc.get("software",{})
                    key_values([("Implementation"," ".join(filter(None,[software.get("name"),software.get("version")])) or v.MISSING),
                                ("FHIR version",doc.get("fhirVersion",v.MISSING))])
                    counts = v.inventory(doc)
                    if counts:
                        st.subheader("Advertised resource inventory")
                        st.metric("Sum of reported counts",f"{sum(n for _,n in counts):,.0f}")
                        st.caption("Server-reported counts; not independently enumerated.")
                        bars(counts)
                    else:
                        st.caption("No resource counts supplied in this CapabilityStatement.")
                    matrix = w.resource_matrix(doc)
                    if matrix:
                        st.subheader("Advertised resource capabilities")
                        st.dataframe([{"Resource":r["resource"],"Profiles":", ".join(v.short_profile(x) for x in r["profiles"].splitlines()),
                                       "Interactions":r["interactions"],"Search parameters":r["search_parameters"],
                                       "Operations":r["operations"]} for r in matrix],hide_index=True,use_container_width=True)
                else:
                    st.caption("Discovery JSON returned; configuration not validated.")
                    keys = ("authorization_endpoint","token_endpoint","capabilities","grant_types_supported",
                            "udap_versions_supported","udap_profiles_supported")
                    key_values([(k.replace("_"," ").capitalize(),", ".join(map(str,doc[k])) if isinstance(doc[k],list) else str(doc[k]))
                                for k in keys if k in doc])
    if results:
        st.subheader("Observed discovery results")
        st.table([{"Endpoint":source(b),"Document":p.rsplit("/",1)[-1],
                   "HTTP":str(o.get("http_status") or "Not received"),
                   "Result":str(o.get("outcome","")).replace("_"," ")} for (b,p),o in results.items()])
        st.caption("A 404 describes the particular request; it does not establish endpoint-wide failure.")
        for i,((b,p),obs) in enumerate(results.items()):
            evidence(obs,"endpoint-evidence-"+str(i))

with compare_tab:
    st.header("Cross-source comparison")
    st.caption("Known case study: H6852-026-000 · 2027. Not a general identity resolution engine.")
    pairs = {"Plan":(w.NPD_PLAN,w.DEVOTED_PLAN),
             "Payer":("Organization/1a33c798-a7df-56d7-a4c4-b1e6ee93e751",
                      "Organization/organization-db342f75-b4a4-4c42-bdbe-01eb64ac5545"),
             "Network":("Organization/63b7f68a-0919-44a7-8799-c7f856f8f261",
                        "Organization/organization-8ee96498-f86e-45f6-9fc9-a0f06c1636f9")}
    kind = st.radio("Entity",list(pairs),horizontal=True,key="compare-kind")
    if st.button("Retrieve both representations",type="primary",key="compare-fetch"):
        st.session_state.comparisons.pop(kind,None)
        left,right = pairs[kind]
        a = fetch(w.NPD,left)
        if a and a.get("http_status") in (429,503):
            st.warning("Service backpressure; second request not sent.")
            st.session_state.comparisons[kind] = (a,None)
        elif a:
            time.sleep(2)
            st.session_state.comparisons[kind] = (a,fetch(w.DEVOTED,right))
    if kind in st.session_state.comparisons:
        a,b = st.session_state.comparisons[kind]
        if b and a["outcome"] == b["outcome"] == "expected_resource":
            ar,br = a["document"],b["document"]
            with st.container(border=True):
                st.subheader(v.readable(br))
                if kind == "Plan":
                    if w.plan_match(ar,br):
                        st.success("Corroborated plan identity · identifier, name and coverage period")
                    else:
                        st.warning("Expected plan association not corroborated by these responses.")
                else:
                    st.caption("Contextual association from the previously matched plan; no shared identifier established.")
                st.table(v.comparison(ar,br))
            if kind == "Plan":
                st.subheader("Associated entities")
                for field,title in (("ownedBy","Payer"),("network","Network")):
                    with st.container(border=True):
                        st.markdown("**"+title+"**")
                        for r,base in ((ar,w.NPD),(br,w.DEVOTED)):
                            names = [x["label"] for x in v.reference_rows(r) if x["field"]==field]
                            st.text(source(base)+": "+("; ".join(names) or v.MISSING))
                        st.caption("Select the corresponding entity above to retrieve and compare its records.")
        else:
            st.warning("Both expected resources are required for comparison.")
        for i,item in enumerate(x for x in (a,b) if x):
            evidence(item,"compare-evidence-"+str(i))

with history_tab:
    st.header("Observation history")
    st.caption("This session · evidence also saved locally in Alexandria-Library/directory-observations.")
    observations = st.session_state.observations
    if observations:
        st.dataframe([{"Source":source(o["base"]),"Request":urlsplit(o["url"]).path,
                       "Observed":o.get("requested_at"),"HTTP":str(o.get("http_status") or "Not received"),
                       "Result":str(o.get("outcome","")).replace("_"," ")} for o in observations],
                     hide_index=True,use_container_width=True)
        idx = st.selectbox("Inspect observation",range(len(observations)),
                           format_func=tuple(source(o["base"])+" · "+urlsplit(o["url"]).path for o in observations).__getitem__,
                           key="history-pick")
        evidence(observations[idx],"history-evidence")
    else:
        st.caption("No observations yet. Run a query to begin.")
