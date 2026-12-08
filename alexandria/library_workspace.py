"""Streamlit front end for Alexandria's existing standards library operations.

No new catalog, no automatic downloads. The CLI and this workspace share
the same on-disk library and use the existing writer lock.
"""
from pathlib import Path
import json
import hashlib

import streamlit as st

from .library import Library
from . import acquire, discover, index

PAGES = ("Directory workbench", "Library catalog", "Search standards",
         "Discover & acquire", "Library maintenance")

def download_json(label, value, name, key):
    st.download_button(label, json.dumps(value, indent=2, ensure_ascii=False),
                       file_name=name, mime="application/json", key=key)

def details(label, data, key):
    with st.expander(label, expanded=False):
        st.json(data, expanded=False)
        download_json("Download JSON", data, key+".json", key)

def execute(label, fn):
    progress = st.empty()
    try:
        with st.spinner(label):
            return fn(lambda message: progress.caption(message))
    except Exception as exc:
        st.error(f"{type(exc).__name__}: {exc}")
        return None
    finally:
        progress.empty()

def locked(lib, fn):
    with lib.writer():
        return fn()

def render(page):
    st.sidebar.divider()
    st.sidebar.caption("Local standards library")
    root = st.sidebar.text_input("Library folder", st.session_state.get("standards_saved_root",
                                 str(Path.home() / "Documents" / "Alexandria-Library")),
                                 key="standards-root")
    st.session_state.standards_saved_root = root
    st.sidebar.caption("Uses the same folder as the Alexandria CLI by default.")
    st.header(page)
    try:
        location = Path(root).expanduser().resolve()
        if not root.strip():
            st.warning("Choose a library folder.")
            return
        if not (location / "library.json").is_file():
            st.info("No initialized standards library at this location. Choose an existing library or create one in an empty folder.")
            if st.button("Initialize library", key="standards-init"):
                Library(location, create=True)
                st.rerun()
            return
        lib = Library(location)
        st.caption(str(lib.root))
        # Keep pending acquisition plans and search results tied to their own library.
        state = st.session_state.setdefault("standards_workspaces", {}).setdefault(str(lib.root), {})
        if page == "Library catalog":
            catalog(lib)
        elif page == "Search standards":
            search(lib, state)
        elif page == "Discover & acquire":
            collect(lib, state)
        elif page == "Library maintenance":
            maintenance(lib, state)
    except Exception as exc:
        st.error(f"{type(exc).__name__}: {exc}")

def catalog(lib):
    inv = lib.inventory()
    artifacts = inv["artifacts"]
    a,b,c = st.columns(3)
    a.metric("Preserved artifacts", len(artifacts))
    b.metric("Acquisition snapshots", len(inv["snapshots"]))
    c.metric("Stored bytes", f"{sum(m.get('size_bytes',0) for m in artifacts):,}")
    st.subheader("Configured collections")
    config = discover.collections()
    st.table([{"Collection": c["title"], "Priority": c["priority"],
               "Package prefixes": ", ".join(c["prefixes"])} for c in config.values()])
    st.subheader("Acquired artifacts")
    if artifacts:
        rows = []
        for m in artifacts:
            p = m.get("package") or {}
            observations = m.get("observations", [])
            o = observations[-1] if observations else {}
            rows.append({"Artifact": p.get("name") or o.get("original_filename","Unknown"),
                         "Version": p.get("version") or (o.get("release") or {}).get("version",""),
                         "Kind": o.get("artifact_type",""), "Extraction":m.get("extraction",""),
                         "Last observation":o.get("retrieved_at","")[:19],
                         "Bytes":m.get("size_bytes",0)})
        st.dataframe(rows, hide_index=True, use_container_width=True)
        selected = st.selectbox("Inspect artifact", range(len(rows)),
                                format_func=tuple(r["Artifact"]+" · "+r["Version"] for r in rows).__getitem__,
                                key="standards-artifact")
        details("Artifact manifest and provenance", artifacts[selected], "artifact-manifest")
    else:
        st.caption("No acquired artifacts yet. Use Discover & acquire.")
    details("Full inventory and snapshots", inv, "library-inventory")

def search(lib, state):
    st.caption("Search the local index of acquired specifications, profiles, terminology and documentation.")
    if not index.db_path(lib).exists():
        st.info("No index exists yet. Acquire artifacts or rebuild the index in Library maintenance.")
        return
    with st.form("standards-query"):
        query = st.text_input("Search phrase")
        a,b,c = st.columns(3)
        spec = a.text_input("Specification ID (optional)")
        version = b.text_input("Version (optional)")
        resource = c.text_input("Resource type (optional)")
        d,e,f = st.columns(3)
        kind = d.text_input("Artifact kind (optional)")
        collection = e.selectbox("Collection", ["All", *discover.collections()])
        fhir = f.text_input("FHIR version (optional)")
        go = st.form_submit_button("Search library", type="primary")
    if go:
        result = execute("Searching local index", lambda _: index.search(
            lib, query, specification=spec or None, version=version or None,
            kind=kind or None, resource_type=resource or None,
            collection=None if collection=="All" else collection, fhir_version=fhir or None))
        if result is not None:
            state["search"] = result
            state["query"] = query
            st.session_state.pop("standards-result", None)
    if "search" not in state:
        if st.button("Browse indexed documents (first 200)"):
            result = execute("Reading index", lambda _: index.rows(lib, limit=200))
            if result is not None:
                state["search"] = result
                state["query"] = "Browse"
    if "search" in state:
        rows = state["search"]
        st.markdown(f"**{len(rows)} results · {state['query']}**")
        if rows:
            st.dataframe([{"Title":r["title"],"Specification":r["specification"],
                           "Version":r["version"],"Resource":r["resource_type"],
                           "Kind":r["kind"]} for r in rows],hide_index=True,use_container_width=True)
            i = st.selectbox("Read document",range(len(rows)),
                             format_func=tuple(r["title"]+" · "+r["specification"] for r in rows).__getitem__,
                             key="standards-result")
            r = rows[i]
            with st.container(border=True):
                st.subheader(r["title"])
                st.caption(r["specification"]+" · "+r["version"])
                if r.get("snippet"):
                    st.text(r["snippet"])
                # Existing bounded text extractor strips scripts from HTML.
                # Never render downloaded HTML or execute embedded content.
                p = index.document_path(lib,r)
                _, body, _, _ = index.document_text(p)
                if body:
                    st.text(body[:24000])
                    if len(body)>24000:
                        st.caption("Preview limited to 24,000 characters.")
                else:
                    st.caption("No text preview available.")
            details("Document metadata and provenance",r,"document-metadata")
        else:
            st.caption("No matches.")

def plan_view(plan):
    items = plan.get("items", [])
    st.metric("Artifacts in plan", len(items))
    st.caption("Review the plan before downloading. Package and publication archives can be large.")
    if items:
        st.dataframe([{"Artifact":i["filename"],"Kind":i["kind"],
                       "Specification":(i.get("release") or {}).get("specification_id",""),
                       "Version":(i.get("release") or {}).get("version","")}
                      for i in items],hide_index=True,use_container_width=True)
    if plan.get("issues"):
        st.warning(f"{len(plan['issues'])} discovery/planning issues")
        st.table(plan["issues"])
    details("Acquisition plan JSON",plan,"acquisition-plan")

def collect(lib,state):
    config = discover.collections()
    selected = st.multiselect("Collections", list(config),
                              default=[k for k,c in config.items() if c["priority"]=="P0"],
                              format_func={k:c["title"] for k,c in config.items()}.__getitem__)
    a,b = st.columns(2)
    docs = a.checkbox("Include publication documentation",value=True)
    supplements = b.checkbox("Include supplementary artifacts",value=True)
    a,b = st.columns(2)
    if a.button("Discover published releases",type="primary",disabled=not selected):
        result = execute("Discovering releases",lambda p: locked(lib,lambda:
                         discover.discover(lib, selected, progress=p)))
        if result is not None:
            state["discovery"] = result
            state.pop("plan",None)
            state.pop("acquisition",None)
            state.pop("updates",None)
    inv = state.get("discovery")
    if b.button("Plan missing dependencies"):
        result = execute("Inspecting dependencies",lambda _: discover.dependency_plan(lib))
        if result is not None:
            state["plan"] = result
            state.pop("acquisition",None)
    if inv:
        st.subheader("Discovered current releases")
        st.caption("Collections in this result: "+", ".join(inv["collections"]))
        st.table([{"Specification":r["title"],"Version":r["version"],
                   "Published":r.get("publication_date"),"Status":r.get("status")}
                  for r in inv["current"]])
        if inv["issues"]:
            st.warning(f"{len(inv['issues'])} discovery issues")
            st.table(inv["issues"])
        a,b = st.columns(2)
        if a.button("Build acquisition plan"):
            result = execute("Building plan",lambda p: locked(lib,lambda:
                discover.build_plan(lib,inv,documentation=docs,supplementary=supplements,progress=p)))
            if result is not None:
                state["plan"] = result
                state.pop("acquisition",None)
        if b.button("Compare published and local versions"):
            state["updates"] = discover.update_report(lib,inv)
        if "updates" in state:
            st.subheader("Update report")
            st.dataframe([{**r,"local_versions":", ".join(r["local_versions"])}
                          for r in state["updates"]],hide_index=True,use_container_width=True)
    plan = state.get("plan")
    if plan:
        st.subheader("Review acquisition plan")
        plan_view(plan)
        refresh = st.checkbox("Refresh artifacts already acquired",False)
        plan_key = hashlib.sha256(json.dumps(plan, sort_keys=True).encode("utf-8")).hexdigest()
        approved = st.checkbox("I have reviewed this plan and want to download its artifacts",False,
                               key="approve-"+plan_key)
        if st.button("Execute acquisition and rebuild index",type="primary",
                     disabled=not approved or not plan.get("items")):
            def run(p):
                with lib.writer():
                    result = acquire.execute_plan(lib,plan,progress=p,refresh=refresh)
                    result["index"] = index.rebuild(lib,progress=p)
                    return result
            result = execute("Acquiring artifacts",run)
            if result is not None:
                state["acquisition"] = result
        if "acquisition" in state:
            result = state["acquisition"]
            st.subheader("Acquisition results")
            st.dataframe([{"Artifact":o.get("original_filename") or o.get("url",""),
                           "Status":o.get("status"),"Error":o.get("error","")}
                          for o in result["outcomes"]],hide_index=True,use_container_width=True)
            st.caption(f"Index documents: {result['index']['documents']:,}")
            details("Acquisition snapshot and index report",result,"acquisition-results")
    if inv:
        details("Discovery source records",inv,"discovery-records")

def maintenance(lib,state):
    st.caption("Explicit local operations. No background downloads or automatic rebuilds.")
    a,b = st.columns(2)
    if a.button("Verify stored artifact hashes"):
        result = execute("Verifying artifact integrity",lambda _: lib.verify())
        if result is not None:
            state["verification"] = result
    repair = b.checkbox("Repair extracted content when rebuilding",False)
    if b.button("Rebuild search index"):
        result = execute("Rebuilding index",lambda p: locked(lib,lambda:
                         index.rebuild(lib,progress=p,repair=repair)))
        if result is not None:
            state["index_report"] = result
            state.pop("search",None)
    if "verification" in state:
        rows = state["verification"]
        st.markdown(f"**{sum(r['ok'] for r in rows)} / {len(rows)} artifacts verified**")
        if rows:
            st.table([{"SHA-256":r["sha256"],"Integrity":"Match" if r["ok"] else "Failed"} for r in rows])
    if "index_report" in state:
        st.metric("Indexed documents",state["index_report"]["documents"])
        details("Index rebuild report",state["index_report"],"index-report")
    st.subheader("Import local standards files")
    st.caption("Local operator only. Enter absolute paths to trusted standards artifacts, one per line.")
    paths = st.text_area("Paths",key="standards-import-paths")
    if st.button("Import and rebuild index",disabled=not paths.strip()):
        def run(p):
            with lib.writer():
                results = [acquire.import_local(lib, Path(path.strip()).expanduser())
                           for path in paths.splitlines() if path.strip()]
                return {"imports":results,"index":index.rebuild(lib,progress=p)}
        result = execute("Importing local artifacts",run)
        if result is not None:
            state["imports"] = result
            state.pop("search",None)
    if "imports" in state:
        details("Import report",state["imports"],"import-report")
    st.subheader("Activity")
    events = lib.events()
    if events:
        st.dataframe([{"Time":e["time"],"Action":e["action"]} for e in reversed(events[-200:])],
                     hide_index=True,use_container_width=True)
    details("Full activity records",events,"activity-records")
    download_json("Export library inventory",lib.inventory(),"alexandria-inventory.json","export-library")
