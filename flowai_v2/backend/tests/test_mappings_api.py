import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import mappings as mappings_api


class FakeMappingsRepo:
    def __init__(self) -> None:
        self.items = {}

    def list_mapping_rules(self, tenant_id: str, source_dataset=None, run_id=None, domain_id="default", data_product_id="default"):
        out = [v for v in self.items.values() if v["tenant_id"] == tenant_id]
        out = [v for v in out if v.get("domain_id", "default") == domain_id and v.get("data_product_id", "default") == data_product_id]
        if source_dataset:
            out = [v for v in out if v.get("source_dataset") == source_dataset]
        if run_id:
            out = [v for v in out if v.get("run_id") == run_id]
        return out

    def save_mapping_rules(self, rules):
        for rule in rules:
            data = rule.model_dump(mode="json")
            data["status"] = rule.status.value
            self.items[data["mapping_id"]] = data

    def get_mapping_rule(self, mapping_id: str):
        return self.items.get(mapping_id)

    def decide_mapping_rule(self, mapping_id: str, approved: bool, decided_by: str, note=None):
        item = self.items.get(mapping_id)
        if not item:
            return None
        item["status"] = "approved" if approved else "rejected"
        item["approved_by"] = decided_by
        if note:
            item["reason"] = note
        return item


class MappingsApiTests(unittest.TestCase):
    def test_propose_list_and_approve_mapping(self) -> None:
        fake_repo = FakeMappingsRepo()
        app = FastAPI()
        with patch.object(mappings_api, "repo", fake_repo):
            app.include_router(mappings_api.router)
            client = TestClient(app)

            payload = {
                "tenant_id": "default",
                "domain_id": "default",
                "data_product_id": "default",
                "run_id": "run-1",
                "source_dataset": "south_health_patient_records",
                "source_column": "pat_id",
                "target_entity": "patient",
                "target_column": "patient_id",
                "confidence": 0.81,
                "reason": "candidate semantic mapping",
            }
            propose_res = client.post("/api/v1/mappings/propose", json=payload)
            self.assertEqual(propose_res.status_code, 200)
            mapping = propose_res.json()["data"]["mapping"]
            mapping_id = mapping["mapping_id"]

            list_res = client.get("/api/v1/mappings", params={"tenant_id": "default", "run_id": "run-1"})
            self.assertEqual(list_res.status_code, 200)
            self.assertEqual(list_res.json()["data"]["count"], 1)

            approve_res = client.post(
                f"/api/v1/mappings/{mapping_id}/approve",
                json={"approved": True, "decided_by": "reviewer", "note": "approved for silver"},
            )
            self.assertEqual(approve_res.status_code, 200)
            self.assertEqual(approve_res.json()["data"]["status"], "approved")


if __name__ == "__main__":
    unittest.main()
