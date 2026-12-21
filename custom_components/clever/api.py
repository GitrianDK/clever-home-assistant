"""API client for Clever's private mobile-app backend and Firebase auth."""
from __future__ import annotations

import asyncio
import base64
import binascii
import json
import logging
import re
import time
from typing import Any

import aiohttp

from .const import (
    ANDROID_CERT,
    ANDROID_PACKAGE,
    ANDROID_USER_AGENT,
    API_BASE_URL,
    API_KEY_HEADER_VALUE,
    APP_USER_AGENT,
    APP_VERSION,
    FIREBASE_API_KEY,
    FIREBASE_CLIENT,
    FIREBASE_GMPID,
    FIRESTORE_BASE_URL,
    FIRESTORE_ROOT_COLLECTION,
    REFRESH_TOKEN_URL,
    TOKEN_REFRESH_MARGIN_SECONDS,
    VERIFY_PASSWORD_URL,
)
from .exceptions import CleverApiError, CleverAuthError
from .models import ChargingProfile, CleverCharger

_LOGGER = logging.getLogger(__name__)


class CleverApiClient:
    """Handles Firebase auth and calls to Clever's mobile-app backend."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        refresh_token: str | None = None,
        *,
        allow_charging_control: bool = False,
    ) -> None:
        self._session = session
        self._refresh_token = refresh_token
        self._id_token: str | None = None
        self._expires_at: float = 0.0
        self._token_lock = asyncio.Lock()
        self._allow_charging_control = allow_charging_control

    @property
    def refresh_token(self) -> str | None:
        """The current refresh token, to be persisted in the config entry."""
        return self._refresh_token

    async def async_login(self, email: str, password: str) -> None:
        """Log in with email/password and obtain the initial tokens."""
        payload = {
            "email": email,
            "password": password,
            "returnSecureToken": True,
            "clientType": "CLIENT_TYPE_ANDROID",
        }
        # Google's API-key restriction requires these Android identity headers on
        # verifyPassword too, not just the refresh-token endpoint - without them the
        # request is rejected with "Requests from this Android client application
        # <empty> are blocked."
        headers = {
            "X-Android-Package": ANDROID_PACKAGE,
            "X-Android-Cert": ANDROID_CERT,
            "User-Agent": ANDROID_USER_AGENT,
        }
        try:
            async with self._session.post(
                VERIFY_PASSWORD_URL,
                params={"key": FIREBASE_API_KEY},
                json=payload,
                headers=headers,
            ) as resp:
                data = await resp.json(content_type=None)
                if resp.status != 200:
                    message = (data or {}).get("error", {}).get("message", resp.status)
                    raise CleverAuthError(f"Login failed: {message}")
        except aiohttp.ClientError as err:
            raise CleverAuthError(f"Error communicating with Clever login: {err}") from err

        self._id_token = data["idToken"]
        self._refresh_token = data["refreshToken"]
        self._expires_at = time.time() + int(data["expiresIn"])

    async def async_ensure_token(self) -> None:
        """Make sure one refresh is shared by concurrent API calls."""
        if self._id_token and time.time() < self._expires_at - TOKEN_REFRESH_MARGIN_SECONDS:
            return
        async with self._token_lock:
            if self._id_token and time.time() < self._expires_at - TOKEN_REFRESH_MARGIN_SECONDS:
                return
            await self._async_refresh_token_unlocked()

    async def _async_refresh_token(self) -> None:
        """Serialize forced refreshes used after an authorization failure."""
        async with self._token_lock:
            await self._async_refresh_token_unlocked()

    async def _async_refresh_token_if_unchanged(self, rejected_token: str | None) -> None:
        """Avoid repeated refreshes when concurrent requests reject the same token."""
        async with self._token_lock:
            if self._id_token != rejected_token:
                return
            await self._async_refresh_token_unlocked()

    async def _async_refresh_token_unlocked(self) -> None:
        if not self._refresh_token:
            raise CleverAuthError("No refresh token available; login required")

        # These Android-identity headers are required by Clever/Firebase's API key
        # restrictions for this endpoint - confirmed to 403 without them.
        headers = {
            "X-Android-Package": ANDROID_PACKAGE,
            "X-Android-Cert": ANDROID_CERT,
            "X-Firebase-GMPID": FIREBASE_GMPID,
            "X-Firebase-Client": FIREBASE_CLIENT,
            "User-Agent": ANDROID_USER_AGENT,
        }
        payload = {"grantType": "refresh_token", "refreshToken": self._refresh_token}
        try:
            async with self._session.post(
                REFRESH_TOKEN_URL,
                params={"key": FIREBASE_API_KEY},
                json=payload,
                headers=headers,
            ) as resp:
                data = await resp.json(content_type=None)
                if resp.status != 200:
                    message = (data or {}).get("error", {}).get("message", resp.status)
                    raise CleverAuthError(f"Token refresh failed: {message}")
        except aiohttp.ClientError as err:
            raise CleverAuthError(f"Error communicating with Clever token refresh: {err}") from err

        self._id_token = data["id_token"]
        self._refresh_token = data.get("refresh_token", self._refresh_token)
        self._expires_at = time.time() + int(data["expires_in"])

    def _api_headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._id_token}",
            "Accept": "application/json",
            "x-api-key": API_KEY_HEADER_VALUE,
            "App-Version": APP_VERSION,
            "App-Platform": "Android",
            "Accept-Language": "en",
            "User-Agent": APP_USER_AGENT,
            "Content-Type": "application/json; charset=UTF-8",
        }

    async def _async_request(
        self, method: str, path: str, retry_on_auth_error: bool = True, **kwargs: Any
    ) -> Any:
        read_allowed = method == "GET" and path in {
            "/installations",
            "/chargingprofiles",
        }
        control_allowed = (
            self._allow_charging_control
            and method == "POST"
            and re.fullmatch(
                r"/smartcharging/chargePoints/[^/]+/connectors/[^/]+/(timebox-boost|unboost)",
                path,
            )
            is not None
        )
        if not (read_allowed or control_allowed):
            raise CleverApiError(
                "Backend request blocked by Clever integration permissions"
            )
        await self.async_ensure_token()
        url = f"{API_BASE_URL}{path}"
        try:
            request_token = self._id_token
            async with self._session.request(
                method, url, headers=self._api_headers(), **kwargs
            ) as resp:
                _LOGGER.debug("%s %s -> %s", method, path, resp.status)
                if resp.status == 401 and retry_on_auth_error:
                    await self._async_refresh_token_if_unchanged(request_token)
                    return await self._async_request(
                        method, path, retry_on_auth_error=False, **kwargs
                    )
                return await self._async_handle_response(resp)
        except aiohttp.ClientError as err:
            raise CleverApiError(f"Error communicating with Clever API: {err}") from err

    @staticmethod
    async def _async_handle_response(resp: aiohttp.ClientResponse) -> Any:
        if resp.status >= 400:
            raise CleverApiError(f"Clever API returned {resp.status} for {resp.url}")
        if resp.content_length == 0:
            return None
        return await resp.json(content_type=None)

    async def async_get_installations(self) -> list[CleverCharger]:
        """Fetch all charger installations for this account."""
        data = await self._async_request("GET", "/installations")
        return [CleverCharger.from_api(item) for item in (data or {}).get("data", [])]

    async def async_get_charging_profiles(self) -> list[ChargingProfile]:
        """Fetch all charging profiles for this account."""
        data = await self._async_request("GET", "/chargingprofiles")
        return [ChargingProfile.from_api(item) for item in (data or {}).get("data", [])]

    async def async_timebox_boost(
        self, charge_box_id: str, connector_id: int, duration_minutes: int
    ) -> Any:
        """Temporarily disable smart charging for an approved duration only."""
        if duration_minutes not in {60, 180}:
            raise CleverApiError(
                "Only 60-minute and 180-minute charging overrides are allowed"
            )
        return await self._async_request(
            "POST",
            f"/smartcharging/chargePoints/{charge_box_id}/connectors/{connector_id}/timebox-boost",
            params={"durationInMinutes": duration_minutes},
        )

    async def async_unboost(self, charge_box_id: str, connector_id: int) -> Any:
        """Re-enable Clever smart charging."""
        return await self._async_request(
            "POST",
            f"/smartcharging/chargePoints/{charge_box_id}/connectors/{connector_id}/unboost",
        )

    def _firebase_uid(self) -> str | None:
        """Decode the Firebase user id from the current ID token (a JWT).

        The uid is the owner segment of the Firestore path holding this account's
        live charging data, and it's carried in the token's `user_id` claim.
        """
        if not self._id_token:
            return None
        parts = self._id_token.split(".")
        if len(parts) != 3:
            return None
        try:
            payload = parts[1] + "=" * (-len(parts[1]) % 4)
            claims = json.loads(base64.urlsafe_b64decode(payload))
        except (ValueError, binascii.Error, json.JSONDecodeError):
            return None
        return claims.get("user_id") or claims.get("sub")

    async def async_get_active_transactions(self) -> dict[str, Any] | None:
        """Fetch the live `active-transactions` Firestore collection for this user.

        This is the same live-session data the official app shows (charging or not,
        energy delivered, smart-charging plan), read directly from Firestore with the
        ID token we already hold from login.
        Returns the raw Firestore REST response, or None if the uid can't be resolved.
        """
        await self.async_ensure_token()
        uid = self._firebase_uid()
        if not uid:
            return None
        url = f"{FIRESTORE_BASE_URL}/{FIRESTORE_ROOT_COLLECTION}/{uid}/active-transactions"

        async def _fetch() -> dict[str, Any]:
            documents: list[dict[str, Any]] = []
            page_token: str | None = None
            while True:
                params: dict[str, Any] = {"pageSize": 1000}
                if page_token:
                    params["pageToken"] = page_token
                request_token = self._id_token
                headers = {"Authorization": f"Bearer {request_token}"}
                async with self._session.get(url, headers=headers, params=params) as resp:
                    if resp.status == 401:
                        await self._async_refresh_token_if_unchanged(request_token)
                        retry_headers = {"Authorization": f"Bearer {self._id_token}"}
                        async with self._session.get(url, headers=retry_headers, params=params) as retry:
                            if retry.status != 200:
                                raise CleverApiError(f"Firestore returned {retry.status}")
                            page = await retry.json(content_type=None)
                    else:
                        if resp.status != 200:
                            raise CleverApiError(f"Firestore returned {resp.status}")
                        page = await resp.json(content_type=None)
                documents.extend(page.get("documents") or [])
                page_token = page.get("nextPageToken")
                if not page_token:
                    return {"documents": documents}
        try:
            return await _fetch()
        except aiohttp.ClientError as err:
            raise CleverApiError(f"Error communicating with Firestore: {err}") from err
