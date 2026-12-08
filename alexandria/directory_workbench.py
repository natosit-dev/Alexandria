"""Local, public, read-only directory observations. No patient or clinical access."""
import base64
import hashlib
import json
import re
import ssl
import time
import uuid
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, build_opener, HTTPSHandler, ProxyHandler

from .harvest.epic_probe import NoRedirect, normalize, public_dns, utc, MAX_BYTES
from .harvest.endpoint_analysis import resource_matrix
from .library import atomic_json

NPD = "https://directory.cms.gov/fhir"
DEVOTED = "https://fhir.devoted.com/fhir"
CONTRACT = "https://fhir.devoted.com/H6852/2027"
BASES = (NPD, DEVOTED, CONTRACT)
TYPES = ("Practitioner", "PractitionerRole", "Organization", "Location",
         "Endpoint", "InsurancePlan", "HealthcareService", "OrganizationAffiliation",
         "MedicationKnowledge")
ID = re.compile(r"[A-Za-z0-9.-]{1,64}\Z")
DISCOVERY = ("metadata", ".well-known/smart-configuration", ".well-known/udap")
NPD_PLAN = "InsurancePlan/002f5723-ac3b-4ddd-9cd4-467cfa09a1aa"
DEVOTED_PLAN = "InsurancePlan/insuranceplan-H6852-026-000"
OBS_ROOT = Path("Alexandria-Library") / "directory-observations"

def allowed_path(path):
    parts = path.split("/")
    return (path in DISCOVERY or
            (parts[0] in TYPES and (len(parts) == 1 or
             (len(parts) == 2 and ID.fullmatch(parts[1]) is not None
              and parts[1] not in (".", "..")))))

def request_url(base, path, params=()):
    base = normalize(base)
    if base not in BASES or not allowed_path(path):
        raise ValueError("Only the three published demo bases and allowed public directory paths are supported")
    if base == CONTRACT and path not in DISCOVERY:
        raise ValueError("Contract-specific base: discovery only")
    if params:
        if path not in TYPES:
            raise ValueError("Search parameters require a resource collection")
        if any(k not in {"name", "family", "given", "identifier", "address-city",
                         "address-state", "address-postalcode", "organization",
                         "practitioner", "location", "specialty", "drug-name",
                         "_include", "_count"} for k, v in params):
            raise ValueError("Unsupported search parameter")
        if any(k == "_count" and (not v.isdigit() or not 1 <= int(v) <= 20)
               for k, v in params):
            raise ValueError("Page size must be 1–20")
        if not any(k == "_count" for k, v in params):
            params = [*params, ("_count", "5")]
    elif path in TYPES:
        params = [("_count", "5")]
    return base + "/" + path + ("?" + urlencode(params) if params else "")

def observe(base, path, params=(), *, root=OBS_ROOT, timeout=15):
    """Capture success and failure bytes separately from derived views."""
    url = request_url(base, path, params)
    out = {"method": "GET", "url": url, "base": base, "requested_at": utc(),
           "http_status": None, "outcome": "not_completed"}
    start = time.monotonic()
    try:
        public_dns(base)
        opener = build_opener(ProxyHandler({}), HTTPSHandler(context=ssl.create_default_context()), NoRedirect())
        req = Request(url, headers={"Accept": "application/json" if path.startswith(".well-known") else "application/fhir+json",
                                     "User-Agent": "AlexandriaDirectoryWorkbench/0.1 (public read-only)"}, method="GET")
        try:
            response = opener.open(req, timeout=timeout)
        except HTTPError as exc:
            response = exc
        with response:
            out["http_status"] = response.code
            out["headers"] = [[name, value] for name, value in response.headers.items()]
            body = response.read(MAX_BYTES + 1)
        if len(body) > MAX_BYTES:
            out["outcome"] = "body_limit_exceeded"
        else:
            out.update(body_bytes=len(body), body_sha256=hashlib.sha256(body).hexdigest(),
                       body_base64=base64.b64encode(body).decode("ascii"))
            try:
                doc = json.loads(body)
                out["document"] = doc
            except (ValueError, UnicodeError):
                doc = None
            if out["http_status"] != 200:
                out["outcome"] = "http_error"
            elif isinstance(doc, dict):
                expected = "CapabilityStatement" if path == "metadata" else (
                    "Bundle" if path in TYPES else path.split("/")[0])
                if path.startswith(".well-known"):
                    out["outcome"] = "discovery_json"  # not validated configuration
                else:
                    out["outcome"] = ("expected_resource" if doc.get("resourceType") == expected
                                      else "unexpected_document")
            else:
                out["outcome"] = "unexpected_document"
    except (URLError, OSError, ValueError) as exc:
        out.update(outcome="request_error", error=f"{type(exc).__name__}: {exc}")
    finally:
        out.update(elapsed_seconds=round(time.monotonic()-start, 3), completed_at=utc())
        # Separate observation namespace; do not mutate existing artifact catalog.
        filename = Path(root) / (uuid.uuid4().hex + ".json")
        atomic_json(filename, out)
    return out

def resources(doc):
    if not isinstance(doc, dict):
        return []
    if doc.get("resourceType") == "Bundle":
        return [(e.get("search", {}).get("mode", "unspecified"), e["resource"])
                for e in doc.get("entry", []) if isinstance(e.get("resource"), dict)]
    return [("read", doc)] if doc.get("resourceType") in TYPES else []

def codings(concept):
    if not isinstance(concept, dict):
        return ""
    return concept.get("text") or "; ".join(c.get("display") or c.get("code", "")
                                              for c in concept.get("coding", []))

def label(r):
    name = r.get("name")
    if isinstance(name, str):
        return name
    if isinstance(name, list):
        return "; ".join(n.get("text") or " ".join([*n.get("given", []), n.get("family", "")]).strip()
                         for n in name)
    code = r.get("code")
    title = "; ".join(filter(None, (codings(x) for x in code))) if isinstance(code, list) else codings(code)
    return title or r.get("resourceType", "Resource") + "/" + r.get("id", "")

def references(r):
    """Only explicit local references; never infer or auto-follow remote URLs."""
    fields = ("practitioner", "organization", "location", "endpoint", "ownedBy",
              "administeredBy", "network", "partOf", "healthcareService",
              "managingOrganization", "participatingOrganization")
    rows = []
    for field in fields:
        value = r.get(field, [])
        for item in value if isinstance(value, list) else [value]:
            if isinstance(item, dict) and isinstance(item.get("reference"), str):
                rows.append((field, item["reference"], item.get("display", "")))
    for ext in r.get("extension", []):
        ref = ext.get("valueReference", {})
        if isinstance(ref, dict) and ref.get("reference"):
            rows.append((ext.get("url", "").rsplit("/", 1)[-1], ref["reference"], ref.get("display", "")))
    return rows

def verification(r):
    for e in r.get("extension", []):
        if e.get("url", "").endswith("/base-ext-verification-status"):
            return codings(e.get("valueCodeableConcept"))
    return "Not supplied"

def address_text(value):
    if isinstance(value, str):
        return value
    return "; ".join(a.get("text") or ", ".join(filter(None, [*a.get("line", []),
                     a.get("city"), a.get("state"), a.get("postalCode")]))
                     for a in (value if isinstance(value, list) else [value]) if isinstance(a, dict))

def concepts(value):
    return "; ".join(filter(None, (codings(x) for x in
                      (value if isinstance(value, list) else [value]))))

def row(r, mode=""):
    return {"Resource": r.get("resourceType", ""), "Name": label(r), "ID": r.get("id", ""),
            "Status": str(r.get("status", r.get("active", ""))), "Match": mode,
            "Type / specialty": "; ".join(filter(None, (concepts(r.get("type")),
                              concepts(r.get("specialty"))))),
            "Address": address_text(r.get("address"))}

def compare_rows(a, b):
    def view(r):
        period = r.get("period", {})
        return {"Name": label(r), "Resource ID": r.get("id"),
                "Identifiers": "\n".join(f"{i.get('value', '')} ({i.get('system', '')})" for i in r.get("identifier", [])),
                "Aliases": "; ".join(r.get("alias", [])),
                "Profiles": "\n".join(r.get("meta", {}).get("profile", [])),
                "Status": r.get("status", r.get("active")),
                "Period": " – ".join(period.get(k, "") for k in ("start", "end")) if period else "",
                "Type": concepts(r.get("type")),
                "References": "\n".join(f"{field}: {display or ref} ({ref})" if display else f"{field}: {ref}"
                                         for field, ref, display in references(r)),
                "Contact": "; ".join(t.get("value", "") for c in r.get("contact", []) for t in c.get("telecom", [])),
                "Address": address_text(r.get("address")),
                "Verification": verification(r), "Updated": r.get("meta", {}).get("lastUpdated")}
    av, bv = view(a), view(b)
    def display(v):
        return "Not supplied" if v is None or v == "" else str(v)
    return [{"Field": k, "CMS NPD": display(av[k]), "Devoted": display(bv[k])} for k in av]

def plan_match(a, b):
    """Bounded corroboration, not general identity resolution."""
    if not (a.get("resourceType") == b.get("resourceType") == "InsurancePlan"):
        return False
    expected = "H6852-026-000"
    return (expected in a.get("alias", []) and
            any(i.get("system") == "http://cms.gov/medicare/ma-plan-id" and i.get("value") == expected
                for i in b.get("identifier", [])) and a.get("name") == b.get("name") and
            all(a.get("period", {}).get(k, "")[:10] == b.get("period", {}).get(k, "")[:10]
                == v for k, v in (("start", "2027-01-01"), ("end", "2027-12-31"))))
