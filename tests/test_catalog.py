"""Tests for the tool catalog: listed tools run, anything else is refused."""

import pytest

from sre_copilot.tools.catalog import call_tool


def test_listed_tool_runs():
    result = call_tool("read_metrics", incident_id="inc-001")
    assert result["panel"].startswith("checkout-api")


def test_unlisted_tool_is_refused():
    with pytest.raises(ValueError, match="not in catalog"):
        call_tool("run_shell", command="kubectl delete pod x")
