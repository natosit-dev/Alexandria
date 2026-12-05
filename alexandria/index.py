"""Disposable local catalog and literal full-text search."""
from pathlib import Path
import json
import os
import re
import sqlite3
import tempfile
from bs4 import BeautifulSoup
from .acquire import check_cancel, materialize
from .library import sha256

MAX_TEXT = 16 * 1024 * 1024
INDEX_VERSION = 1
TEXT_TYPES = {".html", ".htm", ".md", ".txt", ".json", ".xml", ".csv", ".ttl", ".xsd", ".sch"}

SCHEMA = """
CREATE TABLE artifacts(sha256 TEXT PRIMARY KEY, size_bytes INTEGER, manifest TEXT);
CREATE TABLE documents(id INTEGER PRIMARY KEY, sha256 TEXT, relative_path TEXT,
    specification TEXT, version TEXT, collections TEXT, fhir_versions TEXT,
    kind TEXT, resource_type TEXT, canonical TEXT, title TEXT);
CREATE VIRTUAL TABLE search_fts USING fts5(title, body, canonical, tokenize='unicode61');
CREATE INDEX documents_spec ON documents(specification, version);
CREATE INDEX documents_artifact ON documents(sha256);
PRAGMA user_version=1;
"""

def db_path(lib):
    return lib.root / "index.sqlite"

def connect(lib):
    if not db_path(lib).exists():
        raise ValueError("Index has not been built")
    con = sqlite3.connect(db_path(lib).as_uri() + "?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con

def metadata(m):
    observations = [o for o in m["observations"] if o.get("status") == "ok"]
    if not observations:
        return []
    result = {}
    meta = m.get("package") or {}
    for o in observations:
        r = o.get("release") or {}
        spec = r.get("specification_id") or meta.get("name") or o["original_filename"]
        version = r.get("version") or meta.get("version") or ""
        key = (spec, version, o.get("artifact_type") or "")
        c = set(r.get("collections") or [])
        fhir = r.get("fhir_versions") or meta.get("fhirVersions") or []
        if isinstance(fhir, str):
            fhir = [fhir]
        if key in result:
            result[key][0].update(c)
        else:
            result[key] = [c, fhir]
    return [(spec, version, kind, sorted(c), fhir) for (spec, version, kind), (c, fhir) in result.items()]

def document_text(path):
    title, body, resource_type, canonical = path.name, "", "", ""
    if path.suffix.lower() not in TEXT_TYPES or path.stat().st_size > MAX_TEXT:
        return title, body, resource_type, canonical
    raw = path.read_text(encoding="utf-8-sig", errors="replace")
    suffix = path.suffix.lower()
    if suffix in (".html", ".htm"):
        soup = BeautifulSoup(raw, "html.parser")
        title = soup.title.get_text(" ", strip=True) if soup.title else path.name
        for tag in soup(["script", "style", "noscript"]):
            tag.decompose()
        body = soup.get_text(" ", strip=True)
    elif suffix == ".json":
        body = raw
        try:
            data = json.loads(raw)
            if isinstance(data, dict):
                resource_type = str(data.get("resourceType") or "")
                canonical = str(data.get("url") or "")
                title = str(data.get("title") or data.get("name") or path.name)
        except (ValueError, RecursionError):
            pass
    elif suffix == ".xml":
        # No XML entity expansion or external resolution.
        body = raw
        match = re.search(r"<(?:\w+:)?([A-Z]\w+)\b[^>]*xmlns=[\"']http://hl7.org/fhir[\"']", raw)
        resource_type = match.group(1) if match else ""
    else:
        body = raw
    return title, body, resource_type, canonical

def rebuild(lib, cancel=lambda: False, progress=lambda x: None, repair=False):
    """Caller holds writer lock. Publish only a completed index."""
    fd, temp = tempfile.mkstemp(dir=lib.root, suffix=".sqlite")
    os.close(fd)
    issues = []
    count = 0
    try:
        with sqlite3.connect(temp) as con:
            con.executescript(SCHEMA)
            for m in lib.manifests():
                check_cancel(cancel)
                digest = m["sha256"]
                con.execute("INSERT INTO artifacts VALUES (?,?,?)",
                            (digest, m["size_bytes"], json.dumps(m, ensure_ascii=False)))
                contexts = metadata(m)
                if not contexts:
                    continue
                try:
                    if repair or not lib.extracted(digest).is_dir():
                        materialize(lib, m, cancel, repair=repair)
                except Exception as exc:
                    check_cancel(cancel)
                    issues.append({"sha256": digest, "error": str(exc)})
                    continue
                root = lib.extracted(digest)
                if not root.is_dir() or m.get("extraction") != "ok":
                    issues.append({"sha256": digest, "error": "Extracted content unavailable"})
                    continue
                progress("Indexing " + contexts[0][0] + " " + contexts[0][1])
                for path in sorted(root.rglob("*")):
                    check_cancel(cancel)
                    if not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(root.resolve()):
                        continue
                    if path.suffix.lower() not in TEXT_TYPES:
                        continue
                    try:
                        title, body, resource_type, canonical = document_text(path)
                    except (OSError, ValueError, RecursionError) as exc:
                        issues.append({"path": str(path.relative_to(root)), "error": str(exc)})
                        continue
                    for spec, version, kind, groups, fhir in contexts:
                        cur = con.execute(
                            "INSERT INTO documents(sha256,relative_path,specification,version,collections,fhir_versions,kind,resource_type,canonical,title) VALUES (?,?,?,?,?,?,?,?,?,?)",
                            (digest, path.relative_to(root).as_posix(), spec, version, json.dumps(groups),
                             json.dumps(fhir), kind, resource_type, canonical, title))
                        con.execute("INSERT INTO search_fts(rowid,title,body,canonical) VALUES (?,?,?,?)",
                                    (cur.lastrowid, title, body, canonical))
                        count += 1
            check_cancel(cancel)
        con.close()
        os.replace(temp, db_path(lib))
        lib.event("index", documents=count, issues=issues)
        return {"documents": count, "issues": issues}
    finally:
        Path(temp).unlink(missing_ok=True)

def rows(lib, specification=None, version=None, digest=None, limit=100000):
    clauses, args = [], []
    for col, val in (("specification", specification), ("version", version), ("sha256", digest)):
        if val is not None:
            clauses.append(col + "=?")
            args.append(val)
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    with connect(lib) as con:
        result = [dict(r) for r in con.execute("SELECT * FROM documents" + where +
                    " ORDER BY specification,version,title,relative_path LIMIT ?", (*args, limit))]
    con.close()
    return result

def search(lib, query, specification=None, version=None, kind=None, resource_type=None,
           collection=None, fhir_version=None, limit=200):
    query = query.strip()
    if not query:
        return []
    # Treat input as a phrase, not arbitrary FTS syntax.
    match = '"' + query.replace('"', '""') + '"'
    clauses, args = ["search_fts MATCH ?"], [match]
    for col, value in (("specification", specification), ("version", version),
                       ("kind", kind), ("resource_type", resource_type)):
        if value:
            clauses.append("d." + col + "=?")
            args.append(value)
    for col, value in (("collections", collection), ("fhir_versions", fhir_version)):
        if value:
            clauses.append("EXISTS (SELECT 1 FROM json_each(d." + col + ") WHERE value=?)")
            args.append(value)
    sql = ("SELECT d.*, snippet(search_fts,1,'[',']',' ... ',24) AS snippet "
           "FROM search_fts JOIN documents d ON d.id=search_fts.rowid WHERE " +
           " AND ".join(clauses) + " ORDER BY bm25(search_fts) LIMIT ?")
    with connect(lib) as con:
        result = [dict(r) for r in con.execute(sql, (*args, min(max(limit, 1), 1000)))]
    con.close()
    return result

def document_path(lib, record):
    root = lib.extracted(record["sha256"]).resolve()
    path = (root / record["relative_path"]).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError("Document is not available inside the library")
    return path
