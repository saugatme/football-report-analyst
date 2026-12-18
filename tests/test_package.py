"""Smoke tests for the project package."""

import football_report_analyst


def test_package_exposes_version() -> None:
    """The installed package exposes its semantic version."""
    assert football_report_analyst.__version__ == "0.1.0"
