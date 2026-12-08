"""Offline presentation checks using synthetic, nonclinical directory records."""
import json
import unittest
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest
from alexandria import directory_workbench as w
from alexandria import directory_views as v

ORG = {"resourceType":"Organization","id":"o","name":"Example organization",
       "active":True,"identifier":[{"system":"http://hl7.org/fhir/sid/us-npi","value":"1234567890"}]}
PERSON = {"resourceType":"Practitioner","id":"p","name":[{"given":["Example"],"family":"Clinician"}]}
ROLE = {"resourceType":"PractitionerRole","id":"r","active":True,
        "practitioner":{"reference":"Practitioner/p"},
        "organization":{"reference":"Organization/o"},
        "code":[{"coding":[{"display":"Physician"}]}]}
BUNDLE = {"resourceType":"Bundle","type":"searchset","entry":[
    {"resource":ROLE,"search":{"mode":"match"}},
    {"resource":PERSON,"search":{"mode":"include"}},
    {"resource":ORG,"search":{"mode":"include"}}]}
META = {"resourceType":"CapabilityStatement","fhirVersion":"4.0.1",
        "software":{"name":"Example server","version":"1.0"},
        "rest":[{"mode":"server","resource":[{"type":"PractitionerRole",
                 "extension":[{"url":"http://hl7api.sourceforge.net/hapi-fhir/res/extdefs.html#resourceCount",
                               "valueDecimal":12}]}]}]}
PLAN_A = {"resourceType":"InsurancePlan","id":"a","name":"Example plan",
          "alias":["H6852-026-000"],"period":{"start":"2027-01-01","end":"2027-12-31"},
          "type":[{"text":"Medicare Advantage HMO Plan"}],
          "endpoint":[{"reference":"Endpoint/e"}]}
PLAN_B = {"resourceType":"InsurancePlan","id":"b","name":"Example plan",
          "identifier":[{"system":"http://cms.gov/medicare/ma-plan-id","value":"H6852-026-000"}],
          "period":{"start":"2027-01-01","end":"2027-12-31"},
          "type":[{"coding":[{"code":"hmo","display":"HMO"}]}]}

def obs(base,path,doc,status=200):
    return {"base":base,"url":base+"/"+path,"requested_at":"2026-12-08T00:00:00+00:00",
            "http_status":status,"outcome":"expected_resource" if status==200 else "http_error",
            "document":doc}

class ViewTests(unittest.TestCase):
    def test_fields(self):
        self.assertIn(("NPI","1234567890"),v.summary(ORG))
        drug = {"resourceType":"MedicationKnowledge","code":{"coding":[{"code":"402247","display":"Example drug"}]},
                "extension":[{"url":"http://example.org/usdf-PriorAuthorization-extension","valueBoolean":False}]}
        self.assertIn(("Prior authorization required","No"),v.summary(drug))
        self.assertEqual(v.status({"active":False}),"Inactive")

    def test_bundle(self):
        records = w.resources(BUNDLE)
        idx = v.resource_index(records)
        self.assertEqual(v.readable(ROLE,idx),"Example Clinician — Physician")
        self.assertEqual(v.bundle_counts(records)[("Practitioner","include")],1)
        self.assertEqual(v.reference_rows(ROLE,idx)[0]["resolution"],"Included in response")

    def test_inventory_and_comparison(self):
        self.assertEqual(v.inventory(META),[("PractitionerRole",12)])
        rows = {r["Field"]:r for r in v.comparison(PLAN_A,PLAN_B)}
        self.assertEqual(rows["Endpoints"]["CMS NPD"],"1")
        self.assertEqual(rows["Endpoints"]["Devoted"],v.MISSING)
        self.assertIn("text only",rows["Type"]["CMS NPD"])
        self.assertIn("coded",rows["Type"]["Devoted"])

class UITests(unittest.TestCase):
    def test_tabs_and_observed_views(self):
        def fake(base,path,params=()):
            if path=="PractitionerRole":
                return obs(base,path,BUNDLE)
            if path=="metadata":
                return obs(base,path,META)
            if path==w.NPD_PLAN:
                return obs(base,path,PLAN_A)
            if path==w.DEVOTED_PLAN:
                return obs(base,path,PLAN_B)
            return obs(base,path,{"resourceType":"Bundle","entry":[{"resource":ORG,"search":{"mode":"match"}}]})
        with patch.object(w,"observe",side_effect=fake) as network:
            app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "directory_app.py")).run(timeout=30)
            self.assertFalse(app.exception)
            self.assertEqual([t.label for t in app.tabs],
                ["Directory search","Relationships","Endpoint intelligence","Compare sources","History"])
            self.assertEqual(network.call_count,0)
            next(b for b in app.button if b.label=="Search").click().run(timeout=30)
            self.assertFalse(app.exception)
            self.assertEqual(network.call_count,1)
            next(b for b in app.button if b.label=="Explore relationships").click().run(timeout=30)
            self.assertFalse(app.exception)
            next(b for b in app.button if b.label=="Retrieve discovery document").click().run(timeout=30)
            self.assertFalse(app.exception)
            next(b for b in app.button if b.label=="Retrieve both representations").click().run(timeout=30)
            self.assertFalse(app.exception)
            self.assertEqual(network.call_count,5)
            self.assertTrue(any("Corroborated plan identity" in s.value for s in app.success))
            self.assertTrue(app.expander)
            for e in app.expander:
                self.assertFalse(e.proto.expanded)
                self.assertIn("raw response",e.label)
            # Streamlit renders collapsed expander children server-side; they remain inside the evidence panel.
            self.assertTrue(app.json)
