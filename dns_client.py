"""
DNS-API Client for multi-provider record management.
Part of DNS Brute Genius Admin, built on tools by Lewis James Seals Jr (ljrseals-dev).
Supports token/API-key auth via environment variables.
Uses requests; extendable to lexicon for broader provider coverage.
"""

from __future__ import annotations

import os
from typing import Any, Dict, List, Optional

import requests


class DNSClientError(Exception):
    """Base exception for DNS client failures."""


class DNSClient:
    """
    Thin HTTP client against a DNS management API (or provider endpoints).

    Environment variables (required unless overridden at init):
        DNS_API_BASE_URL   – e.g. https://api.example-dns.com/v1
        DNS_API_TOKEN      – Bearer / API key
    """

    def __init__(
        self,
        base_url: Optional[str] = None,
        token: Optional[str] = None,
        timeout: float = 30.0,
        session: Optional[requests.Session] = None,
    ) -> None:
        self.base_url = (base_url or os.getenv("DNS_API_BASE_URL", "")).rstrip("/")
        self.token = token or os.getenv("DNS_API_TOKEN", "")
        if not self.base_url or not self.token:
            raise DNSClientError(
                "DNS_API_BASE_URL and DNS_API_TOKEN must be set (env or constructor)"
            )
        self.timeout = timeout
        self.session = session or requests.Session()
        self.session.headers.update(
            {
                "Authorization": f"Bearer {self.token}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            }
        )

    def _request(
        self,
        method: str,
        path: str,
        *,
        json: Optional[Dict[str, Any]] = None,
        params: Optional[Dict[str, Any]] = None,
    ) -> Any:
        url = f"{self.base_url}/{path.lstrip('/')}"
        try:
            resp = self.session.request(
                method,
                url,
                json=json,
                params=params,
                timeout=self.timeout,
            )
            resp.raise_for_status()
            if resp.status_code == 204 or not resp.content:
                return None
            return resp.json()
        except requests.HTTPError as exc:
            raise DNSClientError(
                f"{method} {url} failed: {exc.response.status_code} {exc.response.text}"
            ) from exc
        except requests.RequestException as exc:
            raise DNSClientError(f"Network error talking to DNS API: {exc}") from exc

    def create_record(
        self,
        zone: str,
        name: str,
        type_: str,
        content: str,
        *,
        ttl: int = 300,
        priority: Optional[int] = None,
        weight: Optional[int] = None,
        extra: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Create a DNS record. Returns the created record object."""
        payload: Dict[str, Any] = {
            "name": name,
            "type": type_.upper(),
            "content": content,
            "ttl": ttl,
        }
        if priority is not None:
            payload["priority"] = priority
        if weight is not None:
            payload["weight"] = weight
        if extra:
            payload.update(extra)
        return self._request("POST", f"/zones/{zone}/records", json=payload)

    def list_records(
        self,
        zone: str,
        *,
        name: Optional[str] = None,
        type_: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """List records in a zone, optionally filtered."""
        params: Dict[str, Any] = {}
        if name:
            params["name"] = name
        if type_:
            params["type"] = type_.upper()
        data = self._request("GET", f"/zones/{zone}/records", params=params)
        # Normalise common provider shapes
        if isinstance(data, dict) and "records" in data:
            return data["records"]
        if isinstance(data, list):
            return data
        return []

    def update_record(
        self,
        zone: str,
        record_id: str,
        *,
        content: Optional[str] = None,
        ttl: Optional[int] = None,
        weight: Optional[int] = None,
        priority: Optional[int] = None,
        extra: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Partial update of an existing record."""
        payload: Dict[str, Any] = {}
        if content is not None:
            payload["content"] = content
        if ttl is not None:
            payload["ttl"] = ttl
        if weight is not None:
            payload["weight"] = weight
        if priority is not None:
            payload["priority"] = priority
        if extra:
            payload.update(extra)
        if not payload:
            raise DNSClientError("update_record requires at least one field to change")
        return self._request(
            "PATCH", f"/zones/{zone}/records/{record_id}", json=payload
        )

    def delete_record(self, zone: str, record_id: str) -> None:
        """Delete a record by ID. Idempotent."""
        self._request("DELETE", f"/zones/{zone}/records/{record_id}")
