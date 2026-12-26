"""Shared fixtures (needs pytest-homeassistant-custom-component)."""

from unittest.mock import patch

import pytest

pytest_plugins = "pytest_homeassistant_custom_component"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


@pytest.fixture(autouse=True)
def _no_frontend():
    """The test environment has no built frontend."""
    with (
        patch("homeassistant.components.frontend.async_setup", return_value=True),
        patch("custom_components.flightspot.add_extra_js_url"),
    ):
        yield


@pytest.fixture(autouse=True)
def _no_waiting():
    with patch("custom_components.flightspot.api.Client.min_gap", 0):
        yield
