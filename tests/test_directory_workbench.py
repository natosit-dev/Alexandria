import base64
import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from alexandria import directory_workbench as w

class Response(io.BytesIO):
    code = 200
    headers = {"Content-Type": "application/fhir+json"}

class DirectoryTests(unittest.TestCase):
    def test_bounded_url(self):
        self.assertEqual(w.request_url(w.NPD, "Organization", [("name", "Lowell")]),
                         w.NPD + "/Organization?name=Lowell&_count=5")
        for base, path in [(w.NPD, "Patient"), (w.NPD, "Organization/.."),
                           ("https://example.org", "metadata"), (w.CONTRACT, "InsurancePlan")]:
            with self.assertRaises(ValueError):
                w.request_url(base, path)
        with self.assertRaises(ValueError):
            w.request_url(w.NPD, "Practitioner", [("_count","21")])

    def test_preservation(self):
        body = b'{"resourceType":"Bundle","type":"searchset","entry":[]}'
        with tempfile.TemporaryDirectory() as root:
            with patch.object(w, "public_dns"), patch.object(w, "build_opener") as opener:
                opener.return_value.open.return_value = Response(body)
                obs = w.observe(w.NPD, "Organization", root=root)
            saved = json.loads(next(Path(root).glob("*.json")).read_text())
            self.assertEqual(obs, saved)
            self.assertEqual(base64.b64decode(saved["body_base64"]), body)
            self.assertEqual(saved["body_sha256"], hashlib.sha256(body).hexdigest())
            self.assertEqual(saved["outcome"], "expected_resource")

    def test_projection(self):
        loc = {"resourceType":"Location", "id":"a", "name":"Clinic",
               "address":{"city":"Lowell","state":"MA"}, "status":"active"}
        role = {"resourceType":"PractitionerRole","id":"b","active":True,
                "code":[{"coding":[{"display":"Physician"}]}],
                "location":[{"reference":"Location/a"}]}
        self.assertEqual(w.row(loc)["Address"], "Lowell, MA")
        self.assertEqual(w.label(role), "Physician")
        self.assertEqual(w.references(role), [("location","Location/a","")])
        self.assertEqual(w.resources({"resourceType":"Bundle","entry":[
            {"resource":loc,"search":{"mode":"include"}}]}), [("include",loc)])

    def test_plan_match(self):
        common = {"resourceType":"InsurancePlan","name":"Example",
                  "period":{"start":"2027-01-01","end":"2027-12-31"}}
        a = {**common, "alias":["H6852-026-000"]}
        b = {**common, "identifier":[{"system":"http://cms.gov/medicare/ma-plan-id",
                                      "value":"H6852-026-000"}]}
        self.assertTrue(w.plan_match(a,b))
        self.assertFalse(w.plan_match(a,{**b,"name":"Other"}))
        self.assertTrue(any(r["Field"]=="Identifiers" for r in w.compare_rows(a,b)))

if __name__ == "__main__":
    unittest.main()
