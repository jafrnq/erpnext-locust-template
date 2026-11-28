"""Local CSV credential loader for Frappe/ERPNext Locust suites."""

from __future__ import annotations

import csv
import threading
from pathlib import Path


class CredentialError(ValueError):
    """Raised when the local credentials CSV is missing or invalid."""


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
        """Return the next (email, password) pair."""
        with self._lock:
            if self._accounts is None:
                self._accounts = load_credentials(self._path)
            account = self._accounts[self._index % len(self._accounts)]
            self._index += 1
            return account
