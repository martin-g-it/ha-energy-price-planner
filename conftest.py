"""Fork-only pytest hooks (Energy Price Planner).

Upstream tests that drive the Tibber GraphQL client (the ``mock_api`` fixture patches its
``_api_wrapper``) or the Tibber token flows do not apply to this fork: the fork replaces that
client with a Nord Pool source. They are skipped here, in a fork-only file, so the upstream
test files stay untouched and merge cleanly. The Nord Pool path is covered by
``tests/test_fork_nordpool_source.py``.
"""

import pytest

# Whole modules that only test the Tibber API client or the Tibber token flows
_TIBBER_ONLY_MODULES = (
    "tests/test_api_client_errors.py",
    "tests/config_flow_handler/test_user_flow.py",
)

# Single tests that assert upstream wording ("Tibber") that the rebrand changes to "Nord Pool"
_REBRANDED_WORDING = ("tests/test_setup_entry_errors.py::test_entry_without_home_id_fails_without_reauth",)


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Skip upstream tests that need the Tibber API."""
    tibber = pytest.mark.skip(reason="fork: needs the Tibber API client, replaced by the Nord Pool source")
    wording = pytest.mark.skip(reason="fork: asserts upstream wording that the rebrand changes")
    for item in items:
        path = item.nodeid.split("::", 1)[0]
        if path in _TIBBER_ONLY_MODULES or "mock_api" in getattr(item, "fixturenames", ()):
            item.add_marker(tibber)
        elif item.nodeid.split("[", 1)[0] in _REBRANDED_WORDING:
            item.add_marker(wording)
