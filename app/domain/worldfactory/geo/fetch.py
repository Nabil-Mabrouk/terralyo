"""The only outbound HTTP path of the geo pipeline.

- the URL is never supplied by a user: a fixed allowlisted host, HTTPS only,
  a fixed path, and query parameters encoded by httpx;
- the host must resolve to public addresses only (no loopback, private,
  link-local, metadata...), checked before the request;
- no redirect followed, bounded time, response streamed with a size cap;
- per-source pacing well under the provider's published limits, bounded
  retries on 429/5xx honouring Retry-After;
- nothing of the query (address, coordinates) is logged: only source and status.
"""

import asyncio
import ipaddress
import json
import logging
import socket
import time

import httpx

from app.domain.worldfactory.config import get_wf_settings
from app.domain.worldfactory.geo.sources import GEOPF_HOST, SOURCES

log = logging.getLogger("wf.geo")
ALLOWED_HOSTS = frozenset({GEOPF_HOST})
USER_AGENT = "terralyo-worldfactory/1.0"
MAX_RETRIES = 2
MAX_RETRY_AFTER_S = 10.0

# Tests replace this with an httpx.MockTransport (no network in the test suite).
transport: httpx.AsyncBaseTransport | None = None
# Tests disable the DNS check together with the mock transport.
check_dns = True

_pace_locks: dict[str, asyncio.Lock] = {}
_last_call: dict[str, float] = {}


class GeoUnavailable(Exception):
    """The source cannot answer now (network off, timeout, quota, server error)."""

    def __init__(self, source_id: str, reason: str, *, retryable: bool = True):
        super().__init__(f"{source_id}: {reason}")
        self.source_id = source_id
        self.reason = reason
        self.retryable = retryable


class GeoRefused(Exception):
    """A request we refuse to send (host not allowed, bad scheme): a bug, never retried."""


def _is_public(address: str) -> bool:
    ip = ipaddress.ip_address(address)
    return ip.is_global and not ip.is_multicast


async def _assert_public_host(host: str) -> None:
    if not check_dns:
        return
    loop = asyncio.get_running_loop()
    try:
        infos = await loop.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise GeoUnavailable("dns", f"résolution impossible ({type(exc).__name__})") from exc
    addresses = {info[4][0] for info in infos}
    if not addresses or not all(_is_public(a) for a in addresses):
        raise GeoRefused(f"{host} ne résout pas vers des adresses publiques uniquement")


async def _pace(source_id: str) -> None:
    """At most a fraction of the published rate, per process."""
    min_interval = 1.0 / (SOURCES[source_id].provider_rate_limit_per_s / 2)
    lock = _pace_locks.setdefault(source_id, asyncio.Lock())
    async with lock:
        wait = _last_call.get(source_id, 0.0) + min_interval - time.monotonic()
        if wait > 0:
            await asyncio.sleep(wait)
        _last_call[source_id] = time.monotonic()


async def get_bytes(source_id: str, path: str, params: dict, *,
                    max_bytes: int | None = None) -> tuple[bytes, dict]:
    """GET https://<allowed host><path>?params from a registered source.

    Returns (body, headers subset). Raises GeoUnavailable / GeoRefused.
    """
    settings = get_wf_settings()
    if source_id not in SOURCES:
        raise GeoRefused(f"source inconnue : {source_id}")
    if not settings.geo_network:
        raise GeoUnavailable(source_id, "accès réseau géographique désactivé (WF_GEO_NETWORK)",
                             retryable=False)
    if not path.startswith("/") or "//" in path or ".." in path:
        raise GeoRefused("chemin invalide")
    url = httpx.URL(scheme="https", host=GEOPF_HOST, path=path)
    if url.host not in ALLOWED_HOSTS or url.scheme != "https":
        raise GeoRefused("hôte non autorisé")
    await _assert_public_host(url.host)
    limit = max_bytes or settings.geo_max_response_bytes
    timeout = httpx.Timeout(settings.geo_timeout_seconds, connect=10.0)
    async with httpx.AsyncClient(transport=transport, timeout=timeout, follow_redirects=False,
                                 headers={"User-Agent": USER_AGENT}) as client:
        for attempt in range(MAX_RETRIES + 1):
            await _pace(source_id)
            try:
                async with client.stream("GET", url, params=params) as response:
                    status = response.status_code
                    if status == 200:
                        declared = int(response.headers.get("content-length") or 0)
                        if declared > limit:
                            raise GeoUnavailable(source_id, f"réponse trop volumineuse ({declared} o)",
                                                 retryable=False)
                        body = bytearray()
                        async for chunk in response.aiter_bytes():
                            body.extend(chunk)
                            if len(body) > limit:
                                raise GeoUnavailable(source_id, f"réponse > {limit} o",
                                                     retryable=False)
                        headers = {k: response.headers[k] for k in
                                   ("content-type", "etag", "last-modified")
                                   if k in response.headers}
                        log.info("geo %s: 200 (%d o)", source_id, len(body))
                        return bytes(body), headers
                    retry_after = response.headers.get("retry-after")
            except httpx.TimeoutException as exc:
                log.warning("geo %s: délai dépassé (essai %d)", source_id, attempt + 1)
                if attempt == MAX_RETRIES:
                    raise GeoUnavailable(source_id, "délai dépassé") from exc
                await asyncio.sleep(1.0 + attempt)
                continue
            except httpx.HTTPError as exc:
                log.warning("geo %s: %s (essai %d)", source_id, type(exc).__name__, attempt + 1)
                if attempt == MAX_RETRIES:
                    raise GeoUnavailable(source_id, f"erreur réseau ({type(exc).__name__})") from exc
                await asyncio.sleep(1.0 + attempt)
                continue
            log.warning("geo %s: HTTP %d (essai %d)", source_id, status, attempt + 1)
            if 300 <= status < 400:
                raise GeoUnavailable(source_id, f"redirection refusée (HTTP {status})",
                                     retryable=False)
            if status == 429 or status >= 500:
                if attempt == MAX_RETRIES:
                    raise GeoUnavailable(source_id, f"HTTP {status}")
                try:
                    delay = min(MAX_RETRY_AFTER_S, float(retry_after or 1.0 + attempt))
                except ValueError:
                    delay = 1.0 + attempt
                await asyncio.sleep(delay)
                continue
            raise GeoUnavailable(source_id, f"HTTP {status}", retryable=False)
    raise GeoUnavailable(source_id, "épuisé")  # pragma: no cover


async def get_json(source_id: str, path: str, params: dict, *,
                   max_bytes: int | None = None) -> tuple[dict, dict]:
    body, headers = await get_bytes(source_id, path, params, max_bytes=max_bytes)
    try:
        return json.loads(body), headers
    except ValueError as exc:
        raise GeoUnavailable(source_id, "réponse JSON invalide", retryable=False) from exc
