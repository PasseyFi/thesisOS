"""Thin PocketBase HTTP client. Superuser credentials stay on the FastAPI process."""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

import httpx

from backend.config import pocketbase_admin_email, pocketbase_admin_password, pocketbase_url
from backend.storage_file import StorageError


class PocketBaseClient:
    def __init__(self, base_url: str | None = None) -> None:
        self.base_url = (base_url or pocketbase_url()).rstrip("/")
        self._token = ""
        self._http = httpx.Client(timeout=20.0)

    def close(self) -> None:
        self._http.close()

    def health(self) -> bool:
        try:
            response = self._http.get(f"{self.base_url}/api/health")
            return response.status_code == 200
        except httpx.HTTPError:
            return False

    def authenticate_admin(self) -> str:
        email = pocketbase_admin_email()
        password = pocketbase_admin_password()
        if not email or not password:
            raise StorageError("POCKETBASE_ADMIN_EMAIL and POCKETBASE_ADMIN_PASSWORD are required")
        response = self._http.post(
            f"{self.base_url}/api/collections/_superusers/auth-with-password",
            json={"identity": email, "password": password},
        )
        if response.status_code >= 400:
            raise StorageError(f"PocketBase admin auth failed: {response.text}")
        payload = response.json()
        token = str(payload.get("token") or "")
        if not token:
            raise StorageError("PocketBase admin auth returned no token")
        self._token = token
        return token

    def auth_refresh(self, user_token: str) -> dict[str, Any]:
        token = user_token.removeprefix("Bearer ").strip()
        response = self._http.post(
            f"{self.base_url}/api/collections/users/auth-refresh",
            headers={"Authorization": token},
        )
        if response.status_code >= 400:
            raise StorageError("Invalid or expired session")
        payload = response.json()
        if not isinstance(payload, dict):
            raise StorageError("Invalid PocketBase auth payload")
        return payload

    def request(
        self,
        method: str,
        path: str,
        *,
        json: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
        auth: bool = True,
    ) -> Any:
        headers = {}
        if auth:
            if not self._token:
                self.authenticate_admin()
            headers["Authorization"] = self._token
        response = self._http.request(
            method,
            f"{self.base_url}{path}",
            headers=headers,
            json=json,
            params=params,
        )
        if response.status_code == 401 and auth:
            self.authenticate_admin()
            headers["Authorization"] = self._token
            response = self._http.request(
                method,
                f"{self.base_url}{path}",
                headers=headers,
                json=json,
                params=params,
            )
        if response.status_code >= 400:
            raise StorageError(f"PocketBase {method} {path} failed: {response.text}")
        if not response.content:
            return None
        return response.json()

    def list_records(self, collection: str, *, filter_expr: str = "", per_page: int = 200) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        page = 1
        while True:
            params: dict[str, Any] = {"page": page, "perPage": per_page}
            if filter_expr:
                params["filter"] = filter_expr
            payload = self.request("GET", f"/api/collections/{collection}/records", params=params)
            batch = list(payload.get("items") or [])
            items.extend(batch)
            if page >= int(payload.get("totalPages") or 1) or not batch:
                break
            page += 1
        return items

    def first_record(self, collection: str, filter_expr: str) -> dict[str, Any] | None:
        payload = self.request(
            "GET",
            f"/api/collections/{collection}/records",
            params={"page": 1, "perPage": 1, "filter": filter_expr},
        )
        items = list(payload.get("items") or [])
        return items[0] if items else None

    def get_record(self, collection: str, record_id: str) -> dict[str, Any]:
        return self.request("GET", f"/api/collections/{collection}/records/{quote(record_id)}")

    def create_record(self, collection: str, payload: dict[str, Any]) -> dict[str, Any]:
        return self.request("POST", f"/api/collections/{collection}/records", json=payload)

    def update_record(self, collection: str, record_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        return self.request("PATCH", f"/api/collections/{collection}/records/{quote(record_id)}", json=payload)

    def delete_record(self, collection: str, record_id: str) -> None:
        self.request("DELETE", f"/api/collections/{collection}/records/{quote(record_id)}")

    def get_collection(self, name: str) -> dict[str, Any] | None:
        try:
            return self.request("GET", f"/api/collections/{quote(name)}")
        except StorageError:
            return None

    def create_collection(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self.request("POST", "/api/collections", json=payload)

    def update_collection(self, collection_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        return self.request("PATCH", f"/api/collections/{quote(collection_id)}", json=payload)


def pb_quote(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')
