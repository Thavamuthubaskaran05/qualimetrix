"""HTTP client for the vendor source API — §2.4 retry/backoff requirements.

Reaches the source *only* via QM_PROVIDER_BASE_URL / QM_PROVIDER_TOKEN, per
§2.2 — never touches generator files directly.
"""
from __future__ import annotations

import httpx
from tenacity import AsyncRetrying, retry_if_exception_type, stop_after_attempt


class TransientSourceError(Exception):
    def __init__(self, status_code: int, retry_after: float | None = None):
        self.status_code = status_code
        self.retry_after = retry_after
        super().__init__(f"transient source error: status={status_code}")


def _wait_strategy(retry_state):
    exc = retry_state.outcome.exception() if retry_state.outcome else None
    if isinstance(exc, TransientSourceError) and exc.retry_after is not None:
        return exc.retry_after
    # Exponential backoff with a cap for plain 500s / network errors.
    return min(0.5 * (2 ** (retry_state.attempt_number - 1)), 8.0)


class SourceClient:
    def __init__(self, base_url: str, token: str, timeout: float = 30.0):
        self._client = httpx.AsyncClient(
            base_url=base_url,
            headers={"Authorization": f"Bearer {token}"},
            timeout=timeout,
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def healthz(self) -> dict:
        resp = await self._client.get("/healthz")
        resp.raise_for_status()
        return resp.json()

    async def get_reference_csv(self, name: str) -> bytes:
        resp = await self._get(f"/v1/reference/{name}")
        return resp.content

    async def get_events_page(self, cursor: str | None, limit: int = 500, since: str | None = None) -> dict:
        params: dict = {"limit": limit}
        if cursor is not None:
            params["cursor"] = cursor
        if since is not None:
            params["since"] = since
        resp = await self._get("/v1/usage/events", params=params)
        return resp.json()

    async def _get(self, path: str, params: dict | None = None) -> httpx.Response:
        async for attempt in AsyncRetrying(
            retry=retry_if_exception_type(TransientSourceError),
            stop=stop_after_attempt(8),
            wait=_wait_strategy,
            reraise=True,
        ):
            with attempt:
                try:
                    resp = await self._client.get(path, params=params)
                except httpx.TransportError as exc:
                    raise TransientSourceError(status_code=0) from exc

                if resp.status_code == 429:
                    retry_after_hdr = resp.headers.get("Retry-After")
                    retry_after = float(retry_after_hdr) if retry_after_hdr else 1.0
                    raise TransientSourceError(status_code=429, retry_after=retry_after)
                if resp.status_code >= 500:
                    raise TransientSourceError(status_code=resp.status_code)

                resp.raise_for_status()
                return resp
        raise AssertionError("unreachable")  # AsyncRetrying always returns or raises
