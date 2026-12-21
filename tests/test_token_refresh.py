"""Token refresh concurrency regression tests."""
import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest

from custom_components.clever.api import CleverApiClient


@pytest.mark.asyncio
async def test_concurrent_expired_token_checks_share_one_refresh():
    client = CleverApiClient(MagicMock(), refresh_token="refresh")
    client._expires_at = 0

    async def refresh():
        await asyncio.sleep(0)
        client._id_token = "new-id-token"
        client._expires_at = 10**12

    refresh_mock = AsyncMock(side_effect=refresh)
    client._async_refresh_token_unlocked = refresh_mock

    await asyncio.gather(*(client.async_ensure_token() for _ in range(10)))

    refresh_mock.assert_awaited_once()
