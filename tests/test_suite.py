"""Unit test verification for the ERPNext Locust suite scaffold."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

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
import run_suite
from credentials import CredentialError, CredentialPool, load_api_token, load_credentials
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

    def test_pool_round_robin_lazily_loads(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            csv_path = Path(tmp) / "creds.csv"
            pool = CredentialPool(csv_path)
            csv_path.write_text(
                "email,password\na@example.com,p1\nb@example.com,p2\n", encoding="utf-8"
            )
            self.assertEqual(pool.acquire()[0], "a@example.com")
            self.assertEqual(pool.acquire()[0], "b@example.com")
            self.assertEqual(pool.acquire()[0], "a@example.com")

    def test_load_api_token_from_env_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env_path = Path(tmp) / ".env"
            with patch.dict(os.environ, {}, clear=True):
                self.assertIsNone(load_api_token(env_path))

                env_path.write_text(
                    "# comment\nexport FRAPPE_API_KEY='k123'\nFRAPPE_API_SECRET=\"s456\"\n",
                    encoding="utf-8",
                )
                self.assertEqual(load_api_token(env_path), "k123:s456")

                env_path.write_text("FRAPPE_API_KEY=onlykey\n", encoding="utf-8")
                with self.assertRaises(CredentialError):
                    load_api_token(env_path)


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

    def test_login_frappe_rejects_http_200_without_logged_in_message(self) -> None:
        response = MagicMock()
        response.status_code = 200
        response.json.return_value = {"message": "Invalid login"}
        ctx = MagicMock()
        ctx.__enter__.return_value = response
        ctx.__exit__.return_value = False
        client = MagicMock()
        client.post.return_value = ctx

        with self.assertRaises(StopUser):
            login_frappe(client, "/api/method/login", "u@example.com", "pw")
        response.failure.assert_called_once()

    def test_execute_scenario_marks_frappe_exc_as_failure(self) -> None:
        response = MagicMock()
        response.status_code = 200
        response.headers = {"Content-Type": "application/json"}
        response.json.return_value = {"exc_type": "PermissionError"}
        ctx = MagicMock()
        ctx.__enter__.return_value = response
        ctx.__exit__.return_value = False
        client = MagicMock()
        client.request.return_value = ctx

        execute_scenario(
            client,
            {
                "id": "D01",
                "name": "Item List",
                "request": {"method": "POST", "path": "/api/method/frappe.desk.reportview.get"},
            },
        )
        response.failure.assert_called_once_with("Frappe error: PermissionError")


class LocustfileScaffoldTests(unittest.TestCase):
    def test_scenario_users_or_dry_run_registered(self) -> None:
        if locustfile.SCENARIOS:
            for s in locustfile.SCENARIOS:
                cls_name = locustfile._class_name_for(s)
                self.assertTrue(hasattr(locustfile, cls_name), f"Missing class {cls_name}")
        else:
            self.assertTrue(hasattr(locustfile, "ErpNextDryRunUser"))

    def test_on_start_sets_api_token_header_without_login(self) -> None:
        user_cls = locustfile._make_scenario_user(
            {
                "id": "R01",
                "name": "Sample Report",
                "request": {"method": "GET", "path": "/api/method/frappe.desk.query_report.run"},
            }
        )
        user = user_cls.__new__(user_cls)
        user.client = MagicMock()
        user.client.headers = {}

        with patch.object(locustfile, "load_api_token", return_value="abc:xyz"), patch.object(
            locustfile, "login_frappe"
        ) as mock_login:
            user.on_start()

        self.assertEqual(user.client.headers["Authorization"], "token abc:xyz")
        mock_login.assert_not_called()


class RunSuiteTests(unittest.TestCase):
    def _write_temp_suite(self, root: Path, scenarios: list[dict]) -> None:
        (root / "config").mkdir()
        (root / "reports").mkdir()
        (root / "doctypes").mkdir()
        (root / "config/suite.json").write_text(
            json.dumps(
                {
                    "host": "https://erp.example.com",
                    "login_path": "/api/method/login",
                    "credentials_file": "config/credentials.csv",
                    "load_profile": {"users": 20, "spawn_rate": 1, "duration": "10m"},
                }
            ),
            encoding="utf-8",
        )
        (root / "reports/scenarios.json").write_text(
            json.dumps({"group": "reports", "scenarios": scenarios}), encoding="utf-8"
        )
        (root / "doctypes/scenarios.json").write_text(
            json.dumps({"group": "doctypes", "scenarios": []}), encoding="utf-8"
        )

    def test_run_suite_uses_load_profile_and_filters_only(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._write_temp_suite(
                root,
                [
                    {
                        "id": "R01",
                        "name": "Trial Balance",
                        "request": {"method": "GET", "path": "/api/method/frappe.desk.query_report.run"},
                    },
                    {
                        "id": "R02",
                        "name": "General Ledger",
                        "request": {"method": "GET", "path": "/api/method/frappe.desk.query_report.run"},
                    },
                ],
            )
            out_dir = root / "run"
            mock_proc = MagicMock(returncode=0)
            with patch.object(run_suite.subprocess, "run", return_value=mock_proc) as mock_run:
                rc = run_suite.run_suite(base_dir=root, only=["R01"], out_dir=out_dir)

            self.assertEqual(rc, 0)
            mock_run.assert_called_once()
            cmd = mock_run.call_args.args[0]
            self.assertIn("ErpNext_R01_Trial_Balance", cmd)
            self.assertEqual(cmd[cmd.index("-u") + 1], "20")
            self.assertEqual(cmd[cmd.index("-r") + 1], "1")
            self.assertEqual(cmd[cmd.index("-t") + 1], "10m")

    def test_run_suite_continues_and_returns_nonzero_on_failure(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._write_temp_suite(
                root,
                [
                    {
                        "id": "R01",
                        "name": "Trial Balance",
                        "request": {"method": "GET", "path": "/api/method/frappe.desk.query_report.run"},
                    },
                    {
                        "id": "R02",
                        "name": "General Ledger",
                        "request": {"method": "GET", "path": "/api/method/frappe.desk.query_report.run"},
                    },
                ],
            )
            out_dir = root / "run"
            with patch.object(
                run_suite.subprocess,
                "run",
                side_effect=[MagicMock(returncode=1), MagicMock(returncode=0)],
            ) as mock_run:
                rc = run_suite.run_suite(base_dir=root, out_dir=out_dir)

            self.assertEqual(rc, 1)
            self.assertEqual(mock_run.call_count, 2)


if __name__ == "__main__":
    unittest.main()
