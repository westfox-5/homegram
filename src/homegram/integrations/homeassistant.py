"""Minimal async client for the Home Assistant REST API (long-lived access token)."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from urllib.parse import quote

import httpx

# Config flows may fetch remote resources to validate them (e.g. scrape): allow more time.
FLOW_TIMEOUT = 45.0


class HomeAssistantError(Exception):
    """Home Assistant is unreachable or returned an error."""

    def __init__(self, message: str, *, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status

    @property
    def forbidden(self) -> bool:
        """The token is valid but lacks permissions (e.g. not an administrator)."""
        return self.status in (401, 403)


class HomeAssistantClient:
    def __init__(
        self,
        base_url: str,
        token: str,
        *,
        timeout: float = 10.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._client = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            timeout=timeout,
            transport=transport,
        )

    async def close(self) -> None:
        await self._client.aclose()

    async def _request(self, method: str, path: str, *, raw: bool = False, **kwargs: Any) -> Any:
        try:
            response = await self._client.request(method, path, **kwargs)
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise HomeAssistantError(str(exc), status=exc.response.status_code) from exc
        except httpx.HTTPError as exc:
            raise HomeAssistantError(str(exc) or exc.__class__.__name__) from exc
        if raw:
            return response.text
        return response.json() if response.content else None

    async def ping(self) -> bool:
        data = await self._request("GET", "/api/")
        return isinstance(data, dict) and "message" in data

    async def call_service(
        self,
        domain: str,
        service: str,
        data: dict[str, Any],
        *,
        return_response: bool = False,
        request_timeout: float | None = None,
    ) -> Any:
        """Call a service; `request_timeout` overrides the client's default for slow services."""
        path = f"/api/services/{domain}/{service}"
        if return_response:
            path += "?return_response"
        extra: dict[str, Any] = {} if request_timeout is None else {"timeout": request_timeout}
        return await self._request("POST", path, json=data, **extra)

    # --- todo lists -------------------------------------------------------

    async def todo_items(
        self, entity_id: str, status: str = "needs_action"
    ) -> list[dict[str, Any]]:
        data = await self.call_service(
            "todo",
            "get_items",
            {"entity_id": entity_id, "status": [status]},
            return_response=True,
        )
        try:
            return list(data["service_response"][entity_id]["items"])
        except (KeyError, TypeError) as exc:
            raise HomeAssistantError(f"Unexpected todo.get_items response: {data!r}") from exc

    async def todo_add(self, entity_id: str, item: str) -> None:
        await self.call_service("todo", "add_item", {"entity_id": entity_id, "item": item})

    async def todo_complete(self, entity_id: str, item: str) -> None:
        await self.call_service(
            "todo", "update_item", {"entity_id": entity_id, "item": item, "status": "completed"}
        )

    async def todo_remove_completed(self, entity_id: str) -> None:
        await self.call_service("todo", "remove_completed_items", {"entity_id": entity_id})

    async def services(self) -> list[dict[str, Any]]:
        """Available services, grouped by domain."""
        return await self._request("GET", "/api/services")

    # --- states -------------------------------------------------------------

    async def states(self) -> dict[str, dict[str, Any]]:
        """Every entity state, by entity id ({"state": ..., "attributes": {...}, ...})."""
        data = await self._request("GET", "/api/states")
        return {item["entity_id"]: item for item in data or []}

    async def history(self, entity_id: str, start: datetime) -> list[str]:
        """States of `entity_id` from `start` (aware) to now, oldest first.

        The first one is the state the entity had at `start`.
        """
        data = await self._request(
            "GET",
            f"/api/history/period/{quote(start.isoformat())}",
            params={"filter_entity_id": entity_id, "minimal_response": "", "no_attributes": ""},
        )
        return [str(item.get("state", "")) for series in data or [] for item in series]

    async def now(self) -> datetime:
        """Current time in Home Assistant's time zone (aware)."""
        return datetime.fromisoformat(
            (await self.render_template("{{ now().isoformat() }}")).strip()
        )

    # --- templates ----------------------------------------------------------

    async def render_template(self, template: str) -> str:
        return await self._request("POST", "/api/template", raw=True, json={"template": template})

    # --- config entries (require an administrator token) --------------------

    async def config_flow(self, handler: str, data: dict[str, Any]) -> dict[str, Any]:
        """Start a config flow and submit its first step. Returns the final flow result."""
        flow = await self._request(
            "POST", "/api/config/config_entries/flow", json={"handler": handler}
        )
        return await self._request(
            "POST",
            f"/api/config/config_entries/flow/{flow['flow_id']}",
            json=data,
            timeout=FLOW_TIMEOUT,
        )

    async def subentry_flow(
        self, entry_id: str, subentry_type: str, data: dict[str, Any]
    ) -> dict[str, Any]:
        """Add a subentry (e.g. a scrape sensor) to a config entry."""
        flow = await self._request(
            "POST",
            "/api/config/config_entries/subentries/flow",
            json={"handler": [entry_id, subentry_type]},
        )
        return await self._request(
            "POST",
            f"/api/config/config_entries/subentries/flow/{flow['flow_id']}",
            json=data,
            timeout=FLOW_TIMEOUT,
        )

    async def delete_config_entry(self, entry_id: str) -> None:
        await self._request("DELETE", f"/api/config/config_entries/entry/{entry_id}")

    async def config_entries(self, domain: str) -> list[dict[str, Any]]:
        """Config entries of an integration (entry_id, title, pref_disable_polling, ...)."""
        data = await self._request(
            "GET", "/api/config/config_entries/entry", params={"domain": domain}
        )
        return list(data or [])

    async def options_flow(self, entry_id: str) -> dict[str, Any]:
        """Start the options flow of a config entry. Returns its first step (usually a form)."""
        return await self._request(
            "POST", "/api/config/config_entries/options/flow", json={"handler": entry_id}
        )

    async def options_flow_submit(self, flow_id: str, data: dict[str, Any]) -> dict[str, Any]:
        return await self._request(
            "POST",
            f"/api/config/config_entries/options/flow/{flow_id}",
            json=data,
            timeout=FLOW_TIMEOUT,
        )

    async def options_flow_abort(self, flow_id: str) -> None:
        await self._request("DELETE", f"/api/config/config_entries/options/flow/{flow_id}")

    # --- automations ----------------------------------------------------------

    async def automation_config(self, automation_id: str) -> dict[str, Any] | None:
        """Config of a UI automation, or None if it does not exist."""
        try:
            return await self._request("GET", f"/api/config/automation/config/{automation_id}")
        except HomeAssistantError as exc:
            if exc.status == 404:
                return None
            raise

    async def script_config(self, script_id: str) -> dict[str, Any] | None:
        """Config of a UI script (without the `script.` prefix), or None if not editable."""
        try:
            return await self._request("GET", f"/api/config/script/config/{script_id}")
        except HomeAssistantError as exc:
            if exc.status in (400, 404):
                return None
            raise

    async def save_automation_config(self, automation_id: str, config: dict[str, Any]) -> None:
        await self._request("POST", f"/api/config/automation/config/{automation_id}", json=config)
