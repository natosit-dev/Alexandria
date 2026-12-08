"""Human-readable projections of public FHIR observations; no network or persistence."""
from collections import Counter
from . import directory_workbench as w

SOURCE_NAMES = {w.NPD: "CMS NPD", w.DEVOTED: "Devoted Health",
                w.CONTRACT: "Devoted — H6852 / 2027"}
MISSING = "Not supplied"
RELATIONS = {"ownedBy": "Plan owner", "administeredBy": "Administrator",
             "partOf": "Part of", "managingOrganization": "Managing organization",
             "participatingOrganization": "Participating organization",
             "healthcareService": "Healthcare service", "network-reference": "Network",
             "practitioner": "Practitioner", "organization": "Organization",
             "location": "Location", "endpoint": "Endpoint", "network": "Network"}
FORMULARY = {"usdf-DrugTierID-extension": "Drug tier",
             "usdf-PriorAuthorization-extension": "Prior authorization required",
             "usdf-StepTherapyLimit-extension": "Step therapy limit",
             "usdf-QuantityLimit-extension": "Quantity limit",
             "usdf-PlanID-extension": "Plan ID"}

def short_profile(url):
    return url.rsplit("/", 1)[-1]

def profiles(r):
    return ", ".join(short_profile(p) for p in r.get("meta", {}).get("profile", []))

def period(r):
    p = r.get("period", {})
    return " – ".join(p.get(k, "")[:10] or "Not supplied" for k in ("start", "end")) if p else ""

def status(r):
    if "status" in r:
        return str(r["status"]).replace("-", " ").capitalize()
    if "active" in r:
        return "Active" if r["active"] else "Inactive"
    return ""

def identifier_label(i):
    s = i.get("system", "")
    if s == "http://hl7.org/fhir/sid/us-npi":
        return "NPI"
    if s == "http://cms.gov/medicare/ma-plan-id":
        return "CMS MA plan ID"
    if s.endswith("/cms_contract_id/plan/plan_id"):
        return "CMS contract / plan ID"
    if s.endswith("/cms_contract_id"):
        return "CMS contract ID"
    if "federated_plan_id" in s:
        return "Federated plan ID"
    if s.endswith("/fpi"):
        return "Federated payer ID"
    if s.endswith("/us-pseudo-ein"):
        return "Pseudonymous EIN"
    return w.codings(i.get("type")) or "Identifier"

def contacts(r):
    points = list(r.get("telecom", []))
    for c in r.get("contact", []):
        points.extend(c.get("telecom", []))
    return "; ".join(f"{p.get('system', 'Contact').capitalize()}: {p['value']}"
                     for p in points if p.get("value"))

def resource_index(records):
    return {r["resourceType"] + "/" + r["id"]: r for _, r in records
            if r.get("resourceType") and r.get("id")}

def readable(r, index=None):
    index = index or {}
    if r.get("resourceType") == "PractitionerRole":
        ref = r.get("practitioner", {})
        p = index.get(ref.get("reference"))
        name = w.label(p) if p else ref.get("display")
        if name:
            role = w.concepts(r.get("code"))
            return name + (" — " + role if role else "")
    return w.label(r)

def reference_rows(r, index=None):
    index = index or {}
    result = []
    for field, ref, display in w.references(r):
        target = index.get(ref)
        result.append({"field": field, "relation": RELATIONS.get(field, field),
                       "reference": ref, "label": readable(target, index) if target else (display or ref),
                       "resolution": "Included in response" if target else (
                           "Published display" if display else "Reference only")})
    return result

def summary(r, index=None):
    kind = r.get("resourceType", "")
    type_text = w.concepts(r.get("type"))
    if kind == "Endpoint":
        ct = r.get("connectionType", {})
        type_text = ct.get("display") or ct.get("code", "")
    fields = [("Status", status(r)), ("Type", type_text),
              ("Specialty", w.concepts(r.get("specialty")))]
    fields.extend((identifier_label(i), i.get("value")) for i in r.get("identifier", []))
    fields.extend([("Address" if kind != "Endpoint" else "Published address", w.address_text(r.get("address"))),
                   ("Coverage period" if kind == "InsurancePlan" else "Effective period", period(r)),
                   ("Contact", contacts(r))])
    if kind == "InsurancePlan":
        for field, caption in (("ownedBy", "Plan owner"), ("administeredBy", "Administrator"), ("network", "Network")):
            labels = [x["label"] for x in reference_rows(r,index) if x["field"] == field]
            fields.append((caption, "; ".join(labels)))
    if kind == "Endpoint":
        fields.append(("Payload type", w.concepts(r.get("payloadType"))))
    if kind == "MedicationKnowledge":
        fields.extend(("Drug code", c.get("code")) for c in r.get("code", {}).get("coding", []))
        for ext in r.get("extension", []):
            key = ext.get("url", "").rsplit("/", 1)[-1]
            if key not in FORMULARY:
                continue
            value = (w.codings(ext["valueCodeableConcept"]) if "valueCodeableConcept" in ext
                     else ("Yes" if ext["valueBoolean"] else "No") if "valueBoolean" in ext
                     else ext.get("valueString"))
            fields.append((FORMULARY[key], value))
    fields.extend([("Declared profile", profiles(r)), ("Directory verification", w.verification(r)),
                   ("Resource updated", r.get("meta", {}).get("lastUpdated", "")[:10])])
    return [(k, str(v)) for k,v in fields if v is not None and v != ""]

def bundle_counts(records):
    return Counter((r.get("resourceType", "Unknown"), mode) for mode,r in records)

def inventory(doc):
    rows = []
    for rest in doc.get("rest", []):
        if rest.get("mode") != "server":
            continue
        for r in rest.get("resource", []):
            for ext in r.get("extension", []):
                n = ext.get("valueDecimal")
                if (ext.get("url", "").endswith("#resourceCount") and
                        isinstance(n, (int, float)) and not isinstance(n, bool) and n >= 0):
                    rows.append((r.get("type", "Unknown"), n))
                    break
    return sorted(rows, key=lambda x: (-x[1], x[0]))

def comparison(a,b):
    def project(r):
        refs = reference_rows(r)
        def ref(field):
            found = [x for x in refs if x["field"] == field]
            return "; ".join(x["label"] if x["label"] != x["reference"] else "Referenced" for x in found)
        coding = any(t.get("coding") for t in r.get("type", []) if isinstance(t, dict))
        type_text = w.concepts(r.get("type"))
        return {"Name": w.label(r), "Profile": profiles(r),
                "Type": type_text + (" (coded)" if coding else " (text only)") if type_text else "",
                "Status": status(r), "Period": period(r), "Payer / owner": ref("ownedBy"),
                "Administrator": ref("administeredBy"), "Network": ref("network"),
                "Part of": ref("partOf"), "Endpoints": str(len([x for x in refs if x["field"]=="endpoint"])) if "endpoint" in r else "",
                "Member services / contact": contacts(r), "Address": w.address_text(r.get("address")),
                "Directory verification": w.verification(r),
                "Updated": r.get("meta", {}).get("lastUpdated", "")[:10]}
    left,right = project(a),project(b)
    return [{"Field": k, "CMS NPD": left[k] or MISSING, "Devoted": right[k] or MISSING}
            for k in left if left[k] or right[k]]
