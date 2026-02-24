import json
import shutil
import tempfile
import unittest
from pathlib import Path

from app.services.quality import QualityService, settings as quality_settings


class QualityServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.mkdtemp(prefix="flowai_quality_")
        quality_settings.lakehouse_root = self.tmpdir
        self.tenant_id = "default"
        self.run_id = "run_test_1"

    def tearDown(self) -> None:
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def _write_rows(self, dataset_name: str, rows: list[dict]) -> None:
        ds_dir = Path(self.tmpdir) / self.tenant_id / "bronze" / dataset_name
        ds_dir.mkdir(parents=True, exist_ok=True)
        path = ds_dir / "part-0001.jsonl"
        with path.open("w", encoding="utf-8") as f:
            for row in rows:
                f.write(json.dumps(row) + "\n")

    def test_identity_consistency_within_dataset_flags_conflicts(self) -> None:
        self._write_rows(
            "south_health_patient_records",
            [
                {"patient_id": "100", "first_name": "Ana", "last_name": "Khan", "dob": "1980-01-01"},
                {"patient_id": "100", "first_name": "Ana", "last_name": "Khan", "dob": "1981-01-01"},
            ],
        )

        service = QualityService()
        results = service.run_checks(
            tenant_id=self.tenant_id,
            domain_id="default",
            data_product_id="default",
            run_id=self.run_id,
            dataset_name="south_health_patient_records",
            checks=["identity_consistency"],
        )

        self.assertEqual(len(results), 1)
        result = results[0]
        self.assertEqual(result.check_name, "identity_consistency")
        self.assertFalse(result.passed)
        self.assertGreater(result.metric_value["conflicts"], 0)

    def test_cross_dataset_identity_consistency_flags_conflicts(self) -> None:
        self._write_rows(
            "south_health_patient_records",
            [
                {"patient_id": "100", "first_name": "Ana", "last_name": "Khan", "dob": "1980-01-01"},
                {"patient_id": "200", "first_name": "Bob", "last_name": "Lee", "dob": "1979-05-05"},
            ],
        )
        self._write_rows(
            "north_health_clients",
            [
                {"client_id": "100", "first_name": "Ana", "last_name": "Khan", "dob": "1981-01-01"},
                {"client_id": "200", "first_name": "Bob", "last_name": "Lee", "dob": "1979-05-05"},
            ],
        )

        service = QualityService()
        results = service.run_cross_dataset_identity_checks(
            tenant_id=self.tenant_id,
            domain_id="default",
            data_product_id="default",
            run_id=self.run_id,
            dataset_names=["south_health_patient_records", "north_health_clients"],
        )

        self.assertEqual(len(results), 1)
        result = results[0]
        self.assertEqual(result.dataset_name, "__cross_dataset__")
        self.assertEqual(result.check_name, "identity_consistency")
        self.assertFalse(result.passed)
        self.assertGreater(result.metric_value["conflicts"], 0)


if __name__ == "__main__":
    unittest.main()
