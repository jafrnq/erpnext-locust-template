"""Frappe API request serializer, login validator, and execution helpers."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

try:
    from locust.exception import StopUser
except ImportError:
    class StopUser(Exception):
        """Fallback exception when locust is not installed in the current environment."""

BASE_DIR = Path(__file__).resolve().parent
SCENARIO_FILES = (
    ("reports", Path("reports/scenarios.json")),
    ("doctypes", Path("doctypes/scenarios.json")),
)


class SuiteConfigError(ValueError):
    """Raised when suite or scenario JSON configuration is invalid."""


def load_suite_config(base_dir: Path = BASE_DIR) -> dict[str, Any]:
    """Load and validate config/suite.json."""
    suite_path = base_dir / "config/suite.json"
    if not suite_path.is_file():
        raise SuiteConfigError(f"Missing suite config: '{suite_path}'")
    with suite_path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)

    for key in ("host", "login_path", "credentials_file"):
        if not data.get(key):
            raise SuiteConfigError(f"Suite config missing required key '{key}'.")
    return data


def load_scenarios(base_dir: Path = BASE_DIR) -> list[dict[str, Any]]:
    """Load scenarios from reports/ and doctypes/, validating uniqueness."""
    scenarios: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    for expected_group, rel_path in SCENARIO_FILES:
        file_path = base_dir / rel_path
        if not file_path.is_file():
            raise SuiteConfigError(f"Missing scenario file: '{file_path}'")

        with file_path.open("r", encoding="utf-8") as handle:
            payload = json.load(handle)

        group = payload.get("group", expected_group)
        if group != expected_group:
            raise SuiteConfigError(
                f"Scenario file '{file_path}' group '{group}' does not match '{expected_group}'."
            )

        entries = payload.get("scenarios", [])
        if not isinstance(entries, list):
            raise SuiteConfigError(f"Scenario file '{file_path}' 'scenarios' must be a list.")

        for entry in entries:
            scenario_id = str(entry.get("id", "")).strip()
            name = str(entry.get("name", "")).strip()
            req = entry.get("request")
            if not scenario_id or not name or not isinstance(req, dict):
                raise SuiteConfigError(
                    f"Scenario in '{file_path}' must define 'id', 'name', and 'request'."
                )
            if not req.get("method") or not req.get("path"):
                raise SuiteConfigError(
                    f"Scenario '{scenario_id}' request must define 'method' and 'path'."
                )
            if scenario_id in seen_ids:
                raise SuiteConfigError(f"Duplicate scenario id '{scenario_id}' across groups.")
            seen_ids.add(scenario_id)

            normalized = dict(entry)
            normalized.setdefault("group", expected_group)
            scenarios.append(normalized)

    return scenarios


def scenario_class_name(scenario: dict[str, Any]) -> str:
    """Return the deterministic Locust HttpUser class name for a scenario."""
    raw = f"ErpNext_{scenario['id']}_{scenario['name']}"
    cleaned = re.sub(r"[^0-9A-Za-z_]+", "_", raw).strip("_")
    return re.sub(r"_+", "_", cleaned)


def serialize_frappe_value(value: Any) -> Any:
    """Serialize nested structures and booleans to Frappe form conventions."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (dict, list)):
        return json.dumps(value, separators=(",", ":"))
    if value is None:
        return ""
    return value


def build_request_kwargs(scenario: dict[str, Any]) -> dict[str, Any]:
    """Convert a captured scenario request block into Locust client kwargs."""
    req = scenario["request"]
    kwargs: dict[str, Any] = {}

    if isinstance(req.get("params"), dict):
        kwargs["params"] = {k: serialize_frappe_value(v) for k, v in req["params"].items()}
    if isinstance(req.get("data"), dict):
        kwargs["data"] = {k: serialize_frappe_value(v) for k, v in req["data"].items()}
    elif req.get("data") is not None:
        kwargs["data"] = req["data"]
    if req.get("json") is not None:
        kwargs["json"] = req["json"]
    if isinstance(req.get("headers"), dict):
        kwargs["headers"] = dict(req["headers"])

    return kwargs


def is_frappe_error_payload(payload: Any) -> str | None:
    """Return a short error tag if a parsed Frappe JSON payload carries an exception."""
    if not isinstance(payload, dict):
        return None
    if payload.get("exc_type"):
        return f"Frappe error: {payload['exc_type']}"
    if payload.get("exc"):
        return "Frappe exception in response payload"
    if payload.get("_error_message"):
        return "Frappe _error_message in response payload"
    return None


def login_frappe(client: Any, login_path: str, email: str, password: str) -> None:
    """Authenticate an ERPNext session and halt the virtual user on failure."""
    with client.post(
        login_path,
        data={"usr": email, "pwd": password},
        name="D00 Login",
        catch_response=True,
    ) as response:
        if response.status_code != 200:
            response.failure(f"Login failed with HTTP {response.status_code}")
            raise StopUser()

        try:
            payload = response.json()
        except ValueError:
            response.failure("Login response was not valid JSON")
            raise StopUser()

        err = is_frappe_error_payload(payload)
        if err or payload.get("message") != "Logged In":
            response.failure(err or "Login did not return 'Logged In'")
            raise StopUser()

        response.success()


def execute_scenario(client: Any, scenario: dict[str, Any]) -> None:
    """Replay one captured read-only ERPNext scenario and validate response."""
    req = scenario["request"]
    method = str(req["method"]).upper()
    path = str(req["path"])
    label = f"{scenario['id']} {scenario['name']}"
    kwargs = build_request_kwargs(scenario)

    with client.request(method, path, name=label, catch_response=True, **kwargs) as response:
        if response.status_code >= 400:
            response.failure(f"HTTP {response.status_code}")
            return

        content_type = response.headers.get("Content-Type", "")
        if "json" in content_type.lower():
            try:
                payload = response.json()
            except ValueError:
                response.failure("Invalid JSON response")
                return
            err = is_frappe_error_payload(payload)
            if err:
                response.failure(err)
                return

        response.success()
