"""Locust test runner file for ERPNext performance suites."""

from __future__ import annotations

from locust import HttpUser, User, between, constant, task

from credentials import CredentialPool, load_api_token
from scenario_requests import (
    BASE_DIR,
    execute_scenario,
    load_scenarios,
    load_suite_config,
    login_frappe,
    scenario_class_name,
)

SUITE = load_suite_config(BASE_DIR)
SCENARIOS = load_scenarios(BASE_DIR)
CREDENTIAL_POOL = CredentialPool(BASE_DIR / SUITE["credentials_file"])
_class_name_for = scenario_class_name


def _make_scenario_user(scenario: dict) -> type[HttpUser]:
    profile = SUITE.get("load_profile", {})
    wait_min = float(profile.get("wait_time_min_s", 1))
    wait_max = float(profile.get("wait_time_max_s", 3))
    login_path = SUITE["login_path"]

    class _ScenarioUser(HttpUser):
        host = SUITE["host"]
        wait_time = between(wait_min, wait_max)
        _scenario = scenario

        def on_start(self) -> None:
            token = load_api_token(BASE_DIR / ".env")
            if token:
                self.client.headers["Authorization"] = f"token {token}"
                return
            email, password = CREDENTIAL_POOL.acquire()
            login_frappe(self.client, login_path, email, password)

        @task
        def run_scenario(self) -> None:
            execute_scenario(self.client, self._scenario)

    _ScenarioUser.__name__ = _class_name_for(scenario)
    _ScenarioUser.__qualname__ = _ScenarioUser.__name__
    return _ScenarioUser


if SCENARIOS:
    for _entry in SCENARIOS:
        _user_cls = _make_scenario_user(_entry)
        globals()[_user_cls.__name__] = _user_cls
    del _entry, _user_cls
else:

    class ErpNextDryRunUser(User):
        """Placeholder user that sends 0 requests when scenarios list is empty."""

        wait_time = constant(0)

        @task
        def noop(self) -> None:
            if self.environment.runner is not None:
                self.environment.runner.quit()
            self.stop(force=True)
