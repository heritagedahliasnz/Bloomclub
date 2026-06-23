"""Shared test utilities for the Bloom Club backend test suite.

Loads credentials and base URLs from the environment so we never commit
real credentials in test files. Tests that need an admin account read
`ADMIN_EMAIL` / `ADMIN_PASSWORD` from environment variables. If they
aren't set we fall back to known dev defaults that only work locally;
in CI / production the env values must be supplied.
"""
from __future__ import annotations

import os
from pathlib import Path


def load_backend_url() -> str:
    url = os.environ.get("REACT_APP_BACKEND_URL")
    if not url:
        env_path = Path(__file__).resolve().parent.parent.parent / "frontend" / ".env"
        if env_path.exists():
            for line in env_path.read_text().splitlines():
                line = line.strip()
                if line.startswith("REACT_APP_BACKEND_URL="):
                    url = line.split("=", 1)[1].strip().strip('"').strip("'")
                    break
    if not url:
        raise RuntimeError("REACT_APP_BACKEND_URL not configured")
    return url.rstrip("/")


def admin_credentials() -> tuple[str, str]:
    """Return (email, password) for the admin account used by integration tests.

    Reads `TEST_ADMIN_EMAIL` / `TEST_ADMIN_PASSWORD` first, then falls back to
    `ADMIN_EMAIL` / `ADMIN_PASSWORD`, and finally the legacy dev defaults.
    Real credentials must be supplied via env in any non-local environment.
    """
    email = (
        os.environ.get("TEST_ADMIN_EMAIL")
        or os.environ.get("ADMIN_EMAIL")
        or "admin@heritagedahlias.co.nz"
    )
    password = (
        os.environ.get("TEST_ADMIN_PASSWORD")
        or os.environ.get("ADMIN_PASSWORD")
        or "BloomAdmin2026!"
    )
    return email, password


def club_admin_credentials() -> tuple[str, str]:
    """Same as admin_credentials but for the Phase B+ club admin account."""
    email = (
        os.environ.get("TEST_CLUB_ADMIN_EMAIL")
        or os.environ.get("CLUB_ADMIN_EMAIL")
        or "heritagebloomclub@gmail.com"
    )
    password = (
        os.environ.get("TEST_CLUB_ADMIN_PASSWORD")
        or os.environ.get("CLUB_ADMIN_PASSWORD")
        or "BloomAdmin2026!"
    )
    return email, password


def grower_fixture_credentials() -> tuple[str, str]:
    """Phase D grower fixture credentials (read from env, dev default for local)."""
    email = os.environ.get("TEST_GROWER_EMAIL") or "test_sign+1781842735936@example.com"
    password = os.environ.get("TEST_GROWER_PASSWORD") or "GrowerPass123!"
    return email, password


def subscriber_fixture_credentials() -> tuple[str, str]:
    """Phase C subscriber fixture credentials (read from env, dev default for local)."""
    email = os.environ.get("TEST_SUBSCRIBER_EMAIL") or "testsub@example.com"
    password = os.environ.get("TEST_SUBSCRIBER_PASSWORD") or "TestPass123!"
    return email, password
