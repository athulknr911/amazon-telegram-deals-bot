"""Minimal Amazon Creators API client for the Amazon.in marketplace.

Uses OAuth 2.0 client credentials and the official Creators API SearchItems endpoint.
Credentials must be supplied through environment variables, never source code.
"""
from __future__ import annotations

import os
from typing import Any

import requests


TOKEN_ENDPOINTS = {
    "3.1": "https://api.amazon.com/auth/o2/token",
    "3.2": "https://api.amazon.co.uk/auth/o2/token",
    "3.3": "https://api.amazon.co.jp/auth/o2/token",
}
API_BASE_URL = "https://creatorsapi.amazon"


class CreatorsAPIError(RuntimeError):
    """Raised when Amazon Creators API cannot complete a request."""


class AmazonCreatorsAPI:
    def __init__(self) -> None:
        self.client_id = os.getenv("AMAZON_CREATOR_CLIENT_ID", "").strip()
        self.client_secret = os.getenv("AMAZON_CREATOR_CLIENT_SECRET", "").strip()
        raw_credential_version = os.getenv("AMAZON_CREDENTIAL_VERSION", "").strip()
        # Amazon may display this as "v3.2"; normalize it to the token-endpoint key.
        self.credential_version = raw_credential_version.lower().removeprefix("v")
        self.partner_tag = os.getenv("AMAZON_PARTNER_TAG", "").strip()
        self.marketplace = os.getenv("AMAZON_MARKETPLACE", "www.amazon.in").strip()

        missing = [
            name for name, value in {
                "AMAZON_CREATOR_CLIENT_ID": self.client_id,
                "AMAZON_CREATOR_CLIENT_SECRET": self.client_secret,
                "AMAZON_CREDENTIAL_VERSION": self.credential_version,
                "AMAZON_PARTNER_TAG": self.partner_tag,
            }.items() if not value
        ]
        if missing:
            raise CreatorsAPIError(
                "Missing configuration: " + ", ".join(missing)
                + ". Set these as environment variables or GitHub Actions secrets."
            )
        if self.credential_version not in TOKEN_ENDPOINTS:
            raise CreatorsAPIError(
                "Unsupported credential version. Use the exact version shown "
                "in your Amazon Creators API credentials (for example, 3.2)."
            )

        self.session = requests.Session()
        self._access_token: str | None = None

    def _get_access_token(self) -> str:
        token_url = TOKEN_ENDPOINTS[self.credential_version]
        payload = {
            "grant_type": "client_credentials",
            "client_id": self.client_id,
            "client_secret": self.client_secret,
            "scope": "creatorsapi::default",
        }
        try:
            response = self.session.post(token_url, json=payload, timeout=30)
        except requests.RequestException:
            raise CreatorsAPIError("Could not reach Amazon's authentication service.") from None

        if not response.ok:
            # Do not print the response body; keep credential-related details private.
            raise CreatorsAPIError(
                f"Amazon authentication failed (HTTP {response.status_code}). "
                "Check credential ID, secret, version, and API eligibility."
            )
        try:
            data = response.json()
        except ValueError:
            raise CreatorsAPIError("Amazon authentication returned an unreadable response.") from None

        token = data.get("access_token")
        if not token:
            raise CreatorsAPIError("Amazon authentication response did not contain an access token.")
        self._access_token = token
        return token

    def search_items(self, keywords: str, item_count: int = 10) -> list[dict[str, Any]]:
        if not keywords.strip():
            raise CreatorsAPIError("Search keywords cannot be empty.")
        if not 1 <= item_count <= 10:
            raise CreatorsAPIError("item_count must be between 1 and 10.")

        token = self._access_token or self._get_access_token()
        url = f"{API_BASE_URL}/catalog/v1/searchItems"
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "x-marketplace": self.marketplace,
        }
        payload = {
            "partnerTag": self.partner_tag,
            "keywords": keywords,
            "marketplace": self.marketplace,
            "itemCount": item_count,
            "resources": [
                "images.primary.medium",
                "itemInfo.title",
                "offersV2.listings.price",
                "offersV2.listings.availability",
            ],
        }

        try:
            response = self.session.post(url, headers=headers, json=payload, timeout=45)
        except requests.RequestException:
            raise CreatorsAPIError("Could not reach Amazon Creators API.") from None

        if response.status_code == 401:
            self._access_token = None
            token = self._get_access_token()
            headers["Authorization"] = f"Bearer {token}"
            try:
                response = self.session.post(url, headers=headers, json=payload, timeout=45)
            except requests.RequestException:
                raise CreatorsAPIError("Could not retry the Amazon API request.") from None

        if not response.ok:
            # Amazon returns a structured error body with a reason code.
            # Log only these diagnostic fields; never print credentials or tokens.
            try:
                error_data = response.json()
            except ValueError:
                error_data = {}

            error_type = str(error_data.get("type", "")).strip()
            error_reason = str(error_data.get("reason", "")).strip()
            error_message = str(error_data.get("message", "")).strip()
            details = "; ".join(
                part for part in (
                    f"type={error_type}" if error_type else "",
                    f"reason={error_reason}" if error_reason else "",
                    f"message={error_message[:350]}" if error_message else "",
                ) if part
            )
            suffix = f" Details: {details}" if details else (
                " Amazon did not return a readable structured error body."
            )
            raise CreatorsAPIError(
                f"Amazon SearchItems failed (HTTP {response.status_code}).{suffix}"
            )
        try:
            data = response.json()
        except ValueError:
            raise CreatorsAPIError("Amazon API returned an unreadable response.") from None

        errors = data.get("errors") or []
        if errors:
            # Report only generic error codes, not the complete response.
            codes = ", ".join(str(item.get("code", "APIError")) for item in errors[:3])
            print(f"Amazon reported partial search errors: {codes}")

        return data.get("searchResult", {}).get("items", [])
