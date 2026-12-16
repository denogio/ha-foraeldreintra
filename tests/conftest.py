"""Tests run against a real Home Assistant via pytest-homeassistant-custom-component."""

import pytest

pytest_plugins = ["pytest_homeassistant_custom_component"]


@pytest.fixture
def enable_integration(enable_custom_integrations):
    """Allow loading custom_components/foraeldreintra in tests that need ``hass``."""
    yield
