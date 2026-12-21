"""Verify that backend mutations are rejected before authentication or I/O."""
from unittest.mock import AsyncMock, MagicMock

import pytest

from custom_components.clever.api import CleverApiClient
from custom_components.clever.exceptions import CleverApiError


@pytest.mark.asyncio
@pytest.mark.parametrize("method,path", [
    ("PUT", "/chargingprofiles/example/departure-time"),
    ("POST", "/smartcharging/example"),
    ("DELETE", "/installations"),
    ("GET", "/unknown"),
])
async def test_backend_guard(method, path):
    session = MagicMock()
    client = CleverApiClient(session)
    client.async_ensure_token = AsyncMock()
    with pytest.raises(CleverApiError, match="permissions"):
        await client._async_request(method, path)
    client.async_ensure_token.assert_not_awaited()
    session.request.assert_not_called()
