"""Offline directory and evidence analysis. Never performs network requests."""
import hashlib
import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from .epic_probe import normalize, summarize_metadata, summarize_smart

DATA_ROOT = Path(__file__).resolve().parents[1] / "data" / "endpoint_discovery"
DIRECTORIES = DATA_ROOT / "directories"
OBSERVATIONS = DATA_ROOT / "observations"
SIGNATURE_VERSION = "rest-without-security-v1"


def export_json(payload, stem, now=None):
    """Timestamp the generated JSON snapshot and its filename in UTC."""
    now = datetime.now(timezone.utc) if now is None else now.astimezone(timezone.utc)
    stamp = now.strftime("%Y%m%dT%H%M%S%fZ")
    data = {**payload, "generated_at": now.isoformat()}
    return f"{stamp}-{stem}.json", json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def sha256(raw):
    return hashlib.sha256(raw).hexdigest()


def load_report(raw):
    report = json.loads(raw)
    if not isinstance(report, dict) or not isinstance(report.get("results"), list):
        raise ValueError("Expected a probe report with results")
    for result in report["results"]:
        if not isinstance(result, dict) or not isinstance(result.get("observations"), dict):
            raise ValueError("Invalid endpoint observation set")
        normalize(result["fhir_base_url"])
        for kind, obs in result["observations"].items():
            if kind not in ("metadata", "smart") or not isinstance(obs, dict):
                raise ValueError("Invalid discovery observation")
    return report


def import_bytes(raw, directory, suffix):
    """Content-addressed import; no filename supplied by uploader is trusted."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / (sha256(raw) + suffix)
    if not path.exists():
        tmp = path.with_name(path.name + ".part")
        tmp.write_bytes(raw)
        tmp.replace(path)
    return path


def load_reports(paths):
    reports, errors = [], []
    seen = set()
    for path in sorted(paths):
        try:
            raw = path.read_bytes()
            digest = sha256(raw)
            if digest in seen:
                continue
            reports.append((path, load_report(raw)))
            seen.add(digest)
        except (ValueError, KeyError, TypeError, AttributeError, OSError) as exc:
            errors.append(f"{path.name}: {exc}")
    return reports, errors


def verify(obs):
    raw = obs.get("raw_body")
    if not isinstance(raw, str):
        return "not_verifiable"
    body = raw.encode("utf-8")
    try:
        valid = (sha256(body) == obs.get("body_sha256")
                 and len(body) == obs.get("body_bytes")
                 and json.loads(body) == obs.get("document"))
    except (ValueError, TypeError):
        valid = False
    return "verified" if valid else "mismatch"


def signature(doc):
    """Ignore server security block only; retain array order and every other REST field."""
    rest = [{k: v for k, v in r.items() if k != "security"} for r in doc.get("rest", [])]
    raw = json.dumps(rest, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return sha256(raw)


def index_reports(reports, directory_hash):
    """Select reports for exact directory snapshot, keep all historical requests."""
    index = defaultdict(list)
    matching = [(path, r) for path, r in reports if r.get("source_csv_sha256") == directory_hash]
    collection_entries = {}
    for path, report in matching:
        for entry in report["results"]:
            base = normalize(entry["fhir_base_url"])
            collection_id = report.get("collection_id")
            if collection_id:
                key = (collection_id, base)
                if key not in collection_entries:
                    collection_entries[key] = {"file": collection_id, "collection_id": collection_id,
                                               "started_at": report.get("started_at", ""),
                                               "status": "collection", "observations": {}, "source_files": []}
                    index[base].append(collection_entries[key])
                item = collection_entries[key]
                item["started_at"] = min(item["started_at"], report.get("started_at", ""))
                item["source_files"].append(path.name)
                for kind, obs in entry["observations"].items():
                    previous = item["observations"].get(kind)
                    if previous is None or obs.get("requested_at", "") > previous.get("requested_at", ""):
                        item["observations"][kind] = obs
            else:
                index[base].append({"file": path.name, "started_at": report.get("started_at", ""),
                                    "status": report.get("status"), "observations": entry["observations"]})
    for entries in index.values():
        entries.sort(key=lambda x: (x["started_at"], x["file"]))
    return dict(index), matching


def latest(entries, kind):
    observations = [e["observations"][kind] for e in entries if kind in e["observations"]]
    return max(observations, key=lambda x: x.get("requested_at", "")) if observations else {}


def valid_document(obs, kind):
    expected = "capability_statement" if kind == "metadata" else "smart_configuration"
    doc = obs.get("document")
    if (obs.get("http_status") == 200 and obs.get("outcome") == expected
            and verify(obs) == "verified" and isinstance(doc, dict)):
        if kind == "metadata" and doc.get("resourceType") != "CapabilityStatement":
            return None
        return doc
    return None


def inventory_rows(groups, index):
    rows = []
    for base, records in groups.items():
        entries = index.get(base, [])
        metadata, smart = latest(entries, "metadata"), latest(entries, "smart")
        doc = valid_document(metadata, "metadata") or {}
        software = doc.get("software") or {}
        names = sorted({r.get("endpoint_name") or r.get("managing_organization") or base for r in records})
        rows.append({"organization": "; ".join(names), "url": base,
                     "release": software.get("version"), "software": software.get("name"),
                     "fhir_version": doc.get("fhirVersion"), "metadata": metadata.get("http_status"),
                     "metadata_outcome": metadata.get("outcome", "not_observed"),
                     "smart": smart.get("http_status"), "smart_outcome": smart.get("outcome", "not_observed"),
                     "observation_sets": len(entries),
                     "signature": signature(doc) if doc else None})
    return rows


def statistics(index):
    counts = Counter()
    for entries in index.values():
        for entry in entries:
            counts["observation_sets"] += 1
            for obs in entry["observations"].values():
                counts["requests"] += 1
                counts["http_200"] += obs.get("http_status") == 200
                counts[verify(obs)] += 1
    return dict(counts)


def resource_matrix(doc):
    summary = summarize_metadata(doc)
    return [{"resource": r["type"], "interactions": ", ".join(r["interactions"]),
             "profiles": "\n".join(([r["profile"]] if r["profile"] else []) + r["supported_profiles"]),
             "search_parameters": ", ".join(r["search_parameters"]),
             "operations": ", ".join(o.get("name", "") for o in r["operations"])}
            for r in summary["resources"]]


def compare(left, right):
    """Compare full resource declarations (not merely the summary)."""
    def resources(doc):
        return {r["type"]: r for rest in doc.get("rest", []) if rest.get("mode") == "server"
                for r in rest.get("resource", []) if r.get("type")}
    a, b = resources(left), resources(right)
    return {"signature_version": SIGNATURE_VERSION,
            "same_rest_signature": signature(left) == signature(right),
            "left_only": sorted(a.keys() - b.keys()), "right_only": sorted(b.keys() - a.keys()),
            "changed": sorted(k for k in a.keys() & b.keys() if a[k] != b[k]),
            "instantiates_left": left.get("instantiates", []), "instantiates_right": right.get("instantiates", [])}
