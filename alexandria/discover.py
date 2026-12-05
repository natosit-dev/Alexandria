"""Read publisher evidence; produce explicit, reviewable acquisition plans."""
from collections import defaultdict
from importlib.resources import files
from pathlib import PurePosixPath
from urllib.parse import urljoin, urlsplit, unquote
import json
import re

import requests
from bs4 import BeautifulSoup

from .acquire import PACKAGE_ID, VERSION, package_url, check_cancel
from .library import now

REGISTRY = "https://raw.githubusercontent.com/FHIR/ig-registry/master/fhir-ig-list.json"
BASE_MANIFEST = "https://hl7.org/fhir/package-list.json"
TERMINOLOGY_MANIFEST = "https://terminology.hl7.org/package-list.json"
PUBLISHED = {"release", "trial-use", "normative", "normative+trial-use", "informative",
             "active", "publication", "final", "technical-correction"}
STABLE_VERSION = re.compile(r"\d+(?:\.\d+)*\Z")
MAX_METADATA = 32 * 1024 * 1024
BASE_LINES = {"R4", "R4B", "R5"}

def collections():
    return json.loads(files("alexandria").joinpath("collections.json").read_text(encoding="utf-8"))

def web_url(url):
    p = urlsplit(url)
    if p.scheme not in ("http", "https") or not p.hostname or p.username or p.password:
        raise ValueError("Not a public HTTP(S) publication URL: " + str(url))
    if p.hostname in ("hl7.org", "www.hl7.org", "terminology.hl7.org"):
        return p._replace(scheme="https").geturl()
    return url

def fetch_source(lib, url, cancel=lambda: False):
    url = web_url(url)
    check_cancel(cancel)
    with requests.get(url, stream=True, timeout=(10, 30), headers={"User-Agent": "Alexandria/0.1"}) as r:
        r.raise_for_status()
        final = web_url(r.url)
        if urlsplit(url).scheme == "https" and urlsplit(r.url).scheme != "https":
            raise ValueError("HTTPS downgrade")
        data = bytearray()
        for chunk in r.iter_content(65536):
            check_cancel(cancel)
            data.extend(chunk)
            if len(data) > MAX_METADATA:
                raise ValueError("Discovery metadata too large")
    digest = lib.source(url, bytes(data), final)
    return bytes(data), final, digest

def source_json(lib, url, cancel):
    raw, _, digest = fetch_source(lib, url, cancel)
    value = json.loads(raw.decode("utf-8-sig"))
    if not isinstance(value, dict):
        raise ValueError("Expected a JSON object")
    return value, digest

def match_collections(package, config):
    return [key for key, value in config.items()
            if any(package == p or package.startswith(p + ".") or package.startswith(p + "-")
                   for p in value["prefixes"])]

def registry_guides(raw, config):
    guides = []
    if not isinstance(raw.get("guides"), list):
        raise ValueError("Registry has no guides array")
    for g in raw["guides"]:
        if not isinstance(g, dict):
            continue
        packages = {g.get("npm-name") or ""}
        for e in g.get("editions") or []:
            packages.add(str(e.get("package") or "").split("#")[0])
        membership = sorted({c for p in packages for c in match_collections(p, config)})
        guides.append({"title": g.get("name") or g.get("canonical") or "Unnamed guide",
                       "canonical": g.get("canonical"), "history": g.get("history"),
                       "package_ids": sorted(p for p in packages if p),
                       "collections": membership, "editions": g.get("editions") or [],
                       "authority": g.get("authority")})
    return guides

def manifest_candidates(guide):
    candidates = []
    for raw in (guide.get("canonical"), guide.get("history")):
        if not raw:
            continue
        url = web_url(raw)
        p = urlsplit(url)
        path = p.path.rstrip("/")
        if path.endswith((".html", ".htm")):
            path = path.rsplit("/", 1)[0]
        candidate = p._replace(path=path + "/package-list.json", query="", fragment="").geturl()
        if candidate not in candidates:
            candidates.append(candidate)
    return candidates

def release_records(manifest, source, digest, membership, base=False):
    spec = manifest.get("package-id")
    if not isinstance(spec, str) or not PACKAGE_ID.fullmatch(spec):
        raise ValueError("Missing or invalid publication package-id")
    records = []
    for e in manifest.get("list") or []:
        version = e.get("version")
        path = e.get("path")
        if not isinstance(version, str) or not VERSION.fullmatch(version) or not path:
            continue
        status = str(e.get("status") or "").lower()
        stable = bool(STABLE_VERSION.fullmatch(version) and status in PUBLISHED)
        packages = e.get("sub-packages") or [spec]
        if not isinstance(packages, list):
            packages = [spec]
        packages = [p for p in packages if isinstance(p, str) and PACKAGE_ID.fullmatch(p)]
        fv = e.get("fhirversion") or e.get("fhir-version") or []
        records.append({"specification_id": spec, "title": manifest.get("title") or spec,
                        "version": version, "status": status or None, "stable": stable,
                        "current": e.get("current") is True, "sequence": e.get("sequence"),
                        "publication_date": e.get("date"), "publication_url": web_url(path),
                        "fhir_versions": fv if isinstance(fv, list) else [fv],
                        "package_ids": packages, "collections": membership,
                        "source_url": source, "source_sha256": digest, "base": base})
    return records

def select_current(records):
    """Current marker wins within a guide; base specs retain R4/R4B/R5 lines."""
    groups = defaultdict(list)
    for r in records:
        if not r["stable"]:
            continue
        if r["base"] and r["sequence"] not in BASE_LINES:
            continue
        groups[(r["specification_id"], r["sequence"] if r["base"] else None)].append(r)
    selected = []
    for group in groups.values():
        explicit = [r for r in group if r["current"]]
        if len(explicit) == 1:
            selected.append(explicit[0])
            continue
        # Only rank releases by observed ISO publication date; never infer from 'latest'.
        dated = [r for r in group if re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(r["publication_date"]))]
        if not dated:
            continue
        newest = max(r["publication_date"] for r in dated)
        tied = [r for r in dated if r["publication_date"] == newest]
        if len(tied) == 1:
            selected.append(tied[0])
    return selected

def discover(lib, selected=None, cancel=lambda: False, progress=lambda x: None):
    config = collections()
    selected = list(config) if selected is None else list(selected)
    if set(selected) - config.keys():
        raise ValueError("Unknown collection(s): " + ", ".join(sorted(set(selected) - config.keys())))
    issues, records, guides = [], [], []
    try:
        progress("Reading FHIR IG registry")
        raw, _ = source_json(lib, REGISTRY, cancel)
        guides = registry_guides(raw, config)
    except Exception as exc:
        check_cancel(cancel)
        issues.append({"source": REGISTRY, "error": str(exc)})
    jobs = []
    if "base" in selected:
        jobs.append((["base"], [BASE_MANIFEST], True, "Base FHIR"))
    if "terminology" in selected:
        jobs.append((["terminology"], [TERMINOLOGY_MANIFEST], False, "HL7 Terminology"))
    seen = {url for _, urls, _, _ in jobs for url in urls}
    for g in guides:
        membership = sorted(set(g["collections"]) & set(selected))
        if not membership:
            continue
        try:
            urls = manifest_candidates(g)
        except ValueError as exc:
            issues.append({"source": g["title"], "error": str(exc)})
            continue
        if not urls:
            issues.append({"source": g["title"], "error": "No publication manifest URL"})
            continue
        if any(url in seen for url in urls):
            continue
        seen.update(urls)
        jobs.append((membership, urls, False, g["title"]))
    for membership, urls, base, title in jobs:
        check_cancel(cancel)
        progress("Discovering " + title)
        errors = []
        for url in urls:
            try:
                raw, digest = source_json(lib, url, cancel)
                found = release_records(raw, url, digest, membership, base)
                if not found:
                    raise ValueError("No identifiable versioned releases")
                records.extend(found)
                break
            except Exception as exc:
                check_cancel(cancel)
                errors.append(url + ": " + str(exc))
        else:
            issues.append({"source": title, "error": "; ".join(errors)})
    current = select_current(records)
    for membership, _, base, title in jobs:
        if not any(set(r["collections"]) & set(membership) for r in current):
            issues.append({"source": title, "error": "No eligible current release resolved"})
    for c in selected:
        if not any(c in r["collections"] for r in current):
            issues.append({"source": c, "error": "No current release resolved for collection"})
    return {"created_at": now(), "collections": selected, "guides": guides,
            "releases": records, "current": current, "issues": issues}

def artifact_item(url, filename, kind, release, archive=False, expected=None):
    return {"url": web_url(url), "filename": filename, "kind": kind, "release": release,
            "archive": archive, "expected": expected, "size_bytes": None}

def package_item(package, version, release=None):
    return artifact_item(package_url(package, version), f"{package}-{version}.tgz",
                         "fhir-package", release, True, {"package_id": package, "version": version})

def download_links(html, final, release, supplementary):
    soup = BeautifulSoup(html, "html.parser")
    items = {}
    base = urlsplit(final)
    for a in soup.find_all("a", href=True):
        url = urljoin(final, a["href"])
        p = urlsplit(url)
        # Publication page links only; don't chase third-party tools or unrelated sites.
        if p.scheme not in ("https", "http") or p.hostname != base.hostname:
            continue
        name = unquote(PurePosixPath(p.path).name)
        low = name.lower()
        label = a.get_text(" ", strip=True).lower()
        if low in {"full-ig.zip", "fhir-spec.zip", "fullspec.zip"} or (
                low.endswith(".zip") and any(x in label for x in
                ("whole specification", "downloadable copy", "complete specification"))):
            kind = "publication-html"
        elif low == "ai.zip" or low == "llms.txt":
            kind = "publisher-markdown"
        elif low.endswith((".zip", ".xlsx", ".csv", ".sch", ".xsd", ".ttl", ".owl")):
            if low == "package.zip":
                continue
            kind = "supplement"
        else:
            continue
        if kind != "publication-html" and not supplementary:
            continue
        url = p._replace(fragment="").geturl()
        items[url] = artifact_item(url, name, kind, release, low.endswith(".zip"))
    return list(items.values())

def build_plan(lib, inventory, packages=True, documentation=True, supplementary=True,
               cancel=lambda: False, progress=lambda x: None):
    items, issues = [], list(inventory.get("issues", []))
    for release in inventory["current"]:
        check_cancel(cancel)
        if packages:
            for package in release["package_ids"]:
                # Core + examples/expansions/search are separate representations.
                # Optional supplements are omitted when user requests packages only.
                if release["base"] and not supplementary and not package.endswith(".core"):
                    continue
                items.append(package_item(package, release["version"], release))
        if documentation:
            progress("Finding downloads for " + release["title"] + " " + release["version"])
            url = urljoin(release["publication_url"].rstrip("/") + "/", "downloads.html")
            try:
                raw, final, _ = fetch_source(lib, url, cancel)
                found = download_links(raw, final, release, supplementary)
                items.extend(found)
                if not any(x["kind"] == "publication-html" for x in found):
                    issues.append({"source": url, "error": "Complete HTML archive not discovered"})
            except Exception as exc:
                check_cancel(cancel)
                issues.append({"source": url, "error": str(exc)})
    unique = {}
    for item in items:
        r = item.get("release") or {}
        key = (item["url"], r.get("specification_id"), r.get("version"))
        unique[key] = item
    return {"created_at": now(), "policy": "current-published", "collections": inventory["collections"],
            "releases": inventory["current"], "items": list(unique.values()), "issues": issues}

def dependency_plan(lib):
    have = {(m["package"]["name"], m["package"]["version"]) for m in lib.manifests()
            if m.get("package") and m.get("extraction") == "ok"
            and any(o.get("status") == "ok" for o in m["observations"])}
    missing, issues = {}, []
    for m in lib.manifests():
        if not m.get("package") or m.get("extraction") != "ok":
            continue
        if not any(o.get("status") == "ok" for o in m["observations"]):
            continue
        for package, version in (m["package"].get("dependencies") or {}).items():
            if not isinstance(version, str) or not STABLE_VERSION.fullmatch(version):
                issues.append({"source": m["package"]["name"], "error": f"Unresolved dependency {package}#{version}"})
            elif (package, version) not in have:
                try:
                    missing[(package, version)] = package_item(package, version)
                except ValueError as exc:
                    issues.append({"source": package, "error": str(exc)})
    return {"created_at": now(), "policy": "declared-dependencies", "collections": [],
            "releases": [], "items": list(missing.values()), "issues": issues}

def update_report(lib, inventory):
    acquired = defaultdict(set)
    for m in lib.manifests():
        for o in m["observations"]:
            r = o.get("release")
            if r and o.get("status") == "ok":
                acquired[r["specification_id"]].add(r["version"])
    return [{"specification_id": r["specification_id"], "published": r["version"],
             "local_versions": sorted(acquired[r["specification_id"]]),
             "status": "present" if r["version"] in acquired[r["specification_id"]] else "not acquired"}
            for r in inventory["current"]]
