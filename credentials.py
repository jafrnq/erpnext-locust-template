"""Local CSV and .env credential loader for Frappe/ERPNext Locust suites."""

from __future__ import annotations

import csv
import os
import threading
from pathlib import Path


class CredentialError(ValueError):
    """Raised when the local credentials CSV or API token configuration is invalid."""


def load_credentials(path: Path) -> list[tuple[str, str]]:
    """Load and validate (email, password) pairs from a local CSV file."""
    if not path.is_file():
        raise CredentialError(
            f"Credentials file not found at '{path}'. "
            "Create it from config/credentials.example.csv."
        )

    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle)
        try:
            raw_headers = next(reader)
        except StopIteration as exc:
            raise CredentialError(f"Credentials file '{path}' is empty.") from exc

        headers = [col.strip().lower() for col in raw_headers]
        if "email" not in headers or "password" not in headers:
            raise CredentialError(
                f"Credentials file '{path}' must contain 'email' and 'password' columns."
            )

        email_idx = headers.index("email")
        password_idx = headers.index("password")
        accounts: list[tuple[str, str]] = []

        for row_num, row in enumerate(reader, start=2):
            if not row or all(not cell.strip() for cell in row):
                continue
            if len(row) <= max(email_idx, password_idx):
                raise CredentialError(
                    f"Credentials row {row_num} in '{path}' has missing columns."
                )
            email = row[email_idx].strip()
            password = row[password_idx]
            if not email or not password or not password.strip():
                raise CredentialError(
                    f"Credentials row {row_num} in '{path}' has a blank email or password."
                )
            accounts.append((email, password))

    if not accounts:
        raise CredentialError(f"Credentials file '{path}' contains zero account rows.")
    return accounts


class CredentialPool:
    """Thread-safe lazy round-robin pool so credentials load only on user start."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._lock = threading.Lock()
        self._accounts: list[tuple[str, str]] | None = None
        self._index = 0

    def acquire(self) -> tuple[str, str]:
        """Return the next (email, password) pair, loading from disk on first use."""
        with self._lock:
            if self._accounts is None:
                self._accounts = load_credentials(self._path)
            account = self._accounts[self._index % len(self._accounts)]
            self._index += 1
            return account


def _parse_env_file(path: Path) -> dict[str, str]:
    """Read key=value pairs from a local .env file without extra dependencies."""
    values: dict[str, str] = {}
    if not path.is_file():
        return values

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if key:
            values[key] = value
    return values


def load_api_token(env_path: Path) -> str | None:
    """Return '<api_key>:<api_secret>' from process env or local .env, or None if unset."""
    file_env = _parse_env_file(env_path)

    def _get(name: str) -> str:
        return (os.environ.get(name) or file_env.get(name) or "").strip()

    raw_token = _get("FRAPPE_API_TOKEN")
    if raw_token:
        if raw_token.lower().startswith("token "):
            raw_token = raw_token[6:].strip()
        if ":" not in raw_token or not all(part.strip() for part in raw_token.split(":", 1)):
            raise CredentialError("FRAPPE_API_TOKEN must be formatted as '<api_key>:<api_secret>'.")
        return raw_token

    api_key = _get("FRAPPE_API_KEY")
    api_secret = _get("FRAPPE_API_SECRET")
    if not api_key and not api_secret:
        return None
    if not api_key or not api_secret:
        raise CredentialError("Both FRAPPE_API_KEY and FRAPPE_API_SECRET must be set together.")
    return f"{api_key}:{api_secret}"
