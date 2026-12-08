#!/usr/bin/env python3
"""Public FHIR and SMART discovery from a directory CSV. No clinical requests."""
import argparse
import csv
import hashlib
import ipaddress
import json
import socket
import ssl
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, HTTPSHandler, ProxyHandler, Request, build_opener

VERSION = "0.2"
MAX_BYTES = 2 * 1024 * 1024


def utc():
    return datetime.now(timezone.utc).isoformat()


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def normalize(url):
    p = urlsplit(url.strip())
    if (p.scheme.lower() != "https" or not p.hostname or p.username or p.password
            or p.query or p.fragment or p.port not in (None, 443)
            or ":" in p.hostname or "\\" in p.path):
        raise ValueError("Expected published HTTPS base URL without credentials, query or fragment")
    return urlunsplit(("https", p.hostname.lower(), p.path.rstrip("/"), "", ""))


def group_rows(rows):
    groups = {}
    for row in rows:
        try:
            base = normalize(row["fhir_base_url"])
        except (ValueError, TypeError, AttributeError, KeyError):
            continue
        groups.setdefault(base, []).append(row)
    return groups


def read_rows(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if "fhir_base_url" not in (reader.fieldnames or []):
            raise ValueError("CSV must contain fhir_base_url")
        return list(reader)


def select_rows(path, match, limit):
    return [(base, rows) for base, rows in group_rows(read_rows(path)).items()
            if not match or any(match.casefold() in " ".join(str(v or "") for v in row.values()).casefold()
                                for row in rows)][:limit]


def summarize_metadata(doc):
    resources = [r for rest in doc.get("rest", []) if rest.get("mode") == "server"
                 for r in rest.get("resource", [])]
    return {"software": doc.get("software"), "implementation": doc.get("implementation"),
            "fhir_version": doc.get("fhirVersion"), "kind": doc.get("kind"),
            "instantiates": doc.get("instantiates", []), "implementation_guides": doc.get("implementationGuide", []),
            "resource_type_count": len({r.get("type") for r in resources if r.get("type")}),
            "resources": [{"type": r.get("type"), "profile": r.get("profile"),
                           "supported_profiles": r.get("supportedProfile", []),
                           "interactions": [i.get("code") for i in r.get("interaction", [])],
                           "search_parameters": [s.get("name") for s in r.get("searchParam", [])],
                           "operations": r.get("operation", [])} for r in resources]}


def summarize_smart(doc):
    keys = ("capabilities", "grant_types_supported", "token_endpoint_auth_methods_supported",
            "scopes_supported", "code_challenge_methods_supported", "response_types_supported")
    return {k: doc.get(k, []) for k in keys}


def public_dns(base):
    """Reject non-public addresses before request. Not an SSRF isolation boundary."""
    host = urlsplit(base).hostname
    addresses = {item[4][0] for item in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)}
    if not addresses or any(not ipaddress.ip_address(addr).is_global for addr in addresses):
        raise ValueError("Endpoint resolves to non-public address")


def probe(opener, base, kind, timeout):
    suffix, accept = {"metadata": ("/metadata", "application/fhir+json"),
                      "smart": ("/.well-known/smart-configuration", "application/json")}[kind]
    base = normalize(base)
    url = base + suffix
    result = {"url": url, "requested_at": utc(), "http_status": None, "outcome": "not_completed"}
    start = time.monotonic()
    try:
        public_dns(base)
        req = Request(url, headers={"Accept": accept, "User-Agent": "MediLacraFHIRDiscovery/0.2 (public discovery only)"}, method="GET")
        with opener.open(req, timeout=timeout) as response:
            result["http_status"] = response.status
            result["content_type"] = response.headers.get("Content-Type")
            result["server_date"] = response.headers.get("Date")
            if response.status != 200:
                result["outcome"] = "unexpected_status"
                return result
            body = response.read(MAX_BYTES + 1)
        if len(body) > MAX_BYTES:
            result["outcome"] = "body_limit_exceeded"
            return result
        result["body_bytes"] = len(body)
        result["body_sha256"] = hashlib.sha256(body).hexdigest()
        doc = json.loads(body)
        if not isinstance(doc, dict):
            result["outcome"] = "unexpected_document"
        elif kind == "metadata" and doc.get("resourceType") == "CapabilityStatement":
            result.update(outcome="capability_statement", document=doc, raw_body=body.decode("utf-8"), summary=summarize_metadata(doc))
        elif kind == "smart" and isinstance(doc.get("authorization_endpoint"), str) and isinstance(doc.get("token_endpoint"), str):
            result.update(outcome="smart_configuration", document=doc, raw_body=body.decode("utf-8"), summary=summarize_smart(doc))
        else:
            result["outcome"] = "unexpected_document"
    except HTTPError as exc:
        result.update(http_status=exc.code, outcome="http_error", retry_after=exc.headers.get("Retry-After"))
        exc.close()
    except (URLError, OSError, ValueError, TypeError, AttributeError) as exc:
        result.update(outcome="request_or_parse_error", error=f"{type(exc).__name__}: {exc}")
    finally:
        result["elapsed_seconds"] = round(time.monotonic() - start, 3)
        result["completed_at"] = utc()
    return result


def save(path, data):
    tmp = path.with_suffix(".json.part")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def collect(csv_path, out, selected, progress=print, match=None, limit=None):
    """Collect only explicit selections from the given CSV, max ten per run."""
    csv_path = Path(csv_path).resolve()
    out = Path(out).resolve()
    groups = group_rows(read_rows(csv_path))
    selected = list(dict.fromkeys(selected))
    if not 1 <= len(selected) <= 10 or any(base not in groups for base in selected):
        raise ValueError("Select 1–10 endpoints from the directory")
    out.mkdir(parents=True, exist_ok=True)
    path = out / (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ") + "-probe.json")
    report = {"script_version": VERSION, "started_at": utc(), "source_csv": str(csv_path),
              "source_csv_sha256": hashlib.sha256(csv_path.read_bytes()).hexdigest(),
              "scope": "Public discovery only; advertised capabilities, not conformance or clinical access",
              "settings": {"match": match, "limit": limit or len(selected), "delay_seconds": 2,
                           "socket_timeout_seconds": 15, "body_limit_bytes": MAX_BYTES,
                           "tls_verification": True, "redirects": False, "retries": False},
              "selected_count": len(selected), "status": "running", "results": []}
    opener = build_opener(ProxyHandler({}), HTTPSHandler(context=ssl.create_default_context()), NoRedirect())
    save(path, report)
    progress(f"Selected {len(selected)} endpoint(s). Saving to {path.name}")
    try:
        for base in selected:
            entry = {"fhir_base_url": base, "directory_rows": groups[base], "observations": {}}
            report["results"].append(entry)
            for kind in ("metadata", "smart"):
                progress(f"GET {base} [{kind}]")
                observation = probe(opener, base, kind, 15)
                entry["observations"][kind] = observation
                save(path, report)
                progress(f"{observation['http_status']} {observation['outcome']} ({observation['elapsed_seconds']}s)")
                if observation["http_status"] in (429, 503):
                    report["status"] = "stopped_service_backpressure"
                    return path
                time.sleep(2)
        report["status"] = "complete"
    except KeyboardInterrupt:
        report["status"] = "interrupted"
    except BaseException:
        report["status"] = "interrupted"
        raise
    finally:
        report["finished_at"] = utc()
        save(path, report)
        progress(f"{report['status']}: {path.name}")
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--match")
    parser.add_argument("--limit", type=int, choices=range(1, 11), default=3, metavar="1-10")
    parser.add_argument("--out", type=Path, default=Path("epic-probes"))
    args = parser.parse_args()
    selected = [base for base, _ in select_rows(args.csv, args.match, args.limit)]
    if not selected:
        parser.error("No matching HTTPS endpoints")
    collect(args.csv, args.out, selected, match=args.match, limit=args.limit)


if __name__ == "__main__":
    main()
