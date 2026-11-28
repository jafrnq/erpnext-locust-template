"""Unit test verification for the ERPNext Locust suite scaffold."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

# Workspace root in sys.path
_root_dir = Path(__file__).resolve().parent.parent
if str(_root_dir) not in sys.path:
    sys.path.insert(0, str(_root_dir))

# Auto-discover Locust when running under standard system Python (pipx venv)
_pipx_locust_site = Path.home() / ".local/pipx/venvs/locust/lib/python3.14/site-packages"
if _pipx_locust_site.is_dir() and str(_pipx_locust_site) not in sys.path:
    sys.path.insert(0, str(_pipx_locust_site))

try:
    from locust.exception import StopUser
except ImportError:
    from scenario_requests import StopUser

import locustfile
from credentials import CredentialError, CredentialPool, load_credentials
from scenario_requests import (
    BASE_DIR,
    SuiteConfigError,
    build_request_kwargs,
    execute_scenario,
    load_scenarios,
    load_suite_config,
    login_frappe,
)


class SuiteConfigTests(unittest.TestCase):
    def test_suite_config_has_required_keys(self) -> None:
        suite = load_suite_config(BASE_DIR)
        self.assertIn("host", suite)
        self.assertIn("login_path", suite)
        self.assertIn("credentials_file", suite)

    def test_default_scenarios_are_empty(self) -> None:
        scenarios = load_scenarios(BASE_DIR)
        self.assertEqual(scenarios, [])

    def test_duplicate_scenario_ids_fail(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "reports").mkdir()
            (root / "doctypes").mkdir()
            dup = {
                "id": "R01",
                "name": "Duplicate",
                "request": {"method": "GET", "path": "/api/method/test"},
            }
            (root / "reports/scenarios.json").write_text(
                json.dumps({"group": "reports", "scenarios": [dup]}), encoding="utf-8"
            )
            (root / "doctypes/scenarios.json").write_text(
                json.dumps({"group": "doctypes", "scenarios": [dup]}), encoding="utf-8"
            )
            with self.assertRaises(SuiteConfigError):
                load_scenarios(root)


class CredentialsTests(unittest.TestCase):
    def test_normalizes_headers(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            csv_path = Path(tmp) / "creds.csv"
            csv_path.write_text(" Email , PASSWORD \nqa@example.com,secret\n", encoding="utf-8")
            accounts = load_credentials(csv_path)
            self.assertEqual(accounts, [("qa@example.com", "secret")])

    def test_rejects_empty_credentials(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            csv_path = Path(tmp) / "creds.csv"
            csv_path.write_text("email,password\nqa@example.com,   \n", encoding="utf-8")
            with self.assertRaises(CredentialError):
                load_credentials(csv_path)


class RequestHelpersTests(unittest.TestCase):
    def test_build_request_kwargs_serializes_frappe_types(self) -> None:
        scenario = {
            "id": "R01",
            "name": "Report",
            "request": {
                "method": "POST",
                "path": "/api/method/frappe.desk.query_report.run",
                "data": {"filters": {"status": "Open"}, "flag": True},
            },
        }
        kwargs = build_request_kwargs(scenario)
        self.assertEqual(kwargs["data"]["filters"], '{"status":"Open"}')
        self.assertEqual(kwargs["data"]["flag"], "true")


class LocustfileScaffoldTests(unittest.TestCase):
    def test_dry_run_user_registered(self) -> None:
        self.assertTrue(hasattr(locustfile, "ErpNextDryRunUser"))


if __name__ == "__main__":
    unittest.main()
