import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import contracts as contracts_api


class FakeContractsRepo:
    def __init__(self) -> None:
        self.items = {}

    def upsert_dataset_contract(self, contract):
        key = (contract.tenant_id, contract.domain_id, contract.data_product_id, contract.dataset_name)
        self.items[key] = contract.model_dump(mode="json")

    def get_dataset_contract(self, tenant_id: str, dataset_name: str, domain_id: str = "default", data_product_id: str = "default"):
        return self.items.get((tenant_id, domain_id, data_product_id, dataset_name))


class ContractsApiTests(unittest.TestCase):
    def test_upsert_and_get_contract(self) -> None:
        fake_repo = FakeContractsRepo()
        app = FastAPI()
        with patch.object(contracts_api, "repo", fake_repo):
            app.include_router(contracts_api.router)
            client = TestClient(app)

            dataset_name = "south_health_patient_records"
            payload = {
                "tenant_id": "default",
                "domain_id": "default",
                "data_product_id": "default",
                "dataset_name": dataset_name,
                "version": 2,
                "schema_contract": {"patient_id": "string", "dob": "date"},
                "required_columns": ["patient_id", "dob"],
                "freshness_sla_minutes": 30,
                "dq_policy": {"block_on": ["critical", "error"]},
                "active": True,
                "updated_by": "architect",
            }

            put_res = client.put(f"/api/v1/contracts/{dataset_name}", json=payload)
            self.assertEqual(put_res.status_code, 200)
            self.assertEqual(put_res.json()["data"]["contract"]["version"], 2)

            get_res = client.get(
                f"/api/v1/contracts/{dataset_name}",
                params={"tenant_id": "default", "domain_id": "default", "data_product_id": "default"},
            )
            self.assertEqual(get_res.status_code, 200)
            contract = get_res.json()["data"]["contract"]
            self.assertIsNotNone(contract)
            self.assertEqual(contract["dataset_name"], dataset_name)
            self.assertEqual(contract["required_columns"], ["patient_id", "dob"])


if __name__ == "__main__":
    unittest.main()
