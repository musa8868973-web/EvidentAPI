"""Standalone SSRF-safe HTTP request layer (parity with app.monitoring.ssrf_guard)."""

from __future__ import annotations

import ipaddress
import re
import socket
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import urljoin, urlparse

import httpx

IPAddress = ipaddress.IPv4Address | ipaddress.IPv6Address
ResolverFn = Callable[[str, int], list[str]]

DEFAULT_MAX_REDIRECTS = 5
DEFAULT_MAX_RESPONSE_BYTES = 1024 * 1024  # 1 MiB
DEFAULT_CONNECT_TIMEOUT_SECONDS = 5.0

_CGNAT_NETWORK = ipaddress.ip_network("100.64.0.0/10")
_IPV4_COMPAT_NETWORK = ipaddress.ip_network("::/96")
_NAT64_NETWORKS = (
    ipaddress.ip_network("64:ff9b::/96"),
    ipaddress.ip_network("64:ff9b:1::/48"),
)
_METADATA_NETWORKS = (
    ipaddress.ip_network("169.254.0.0/16"),
    ipaddress.ip_network("fd00:ec2::/32"),
)
_SENSITIVE_REDIRECT_HEADERS = frozenset(
    {"authorization", "proxy-authorization", "cookie", "x-api-key"}
)
_BLOCKED_HOSTNAMES = frozenset(
    {
        "localhost",
        "localhost.localdomain",
        "metadata.google.internal",
        "metadata",
        "169.254.169.254",
    }
)
_BLOCKED_SUFFIXES = (".localhost", ".local", ".internal")
_DOTTED_PART_RE = re.compile(r"^(?:0[xX][0-9a-fA-F]+|0[0-7]+|[0-9]+)$")


class AgentSSRFBlockedError(RuntimeError):
    """Raised when a probe target violates SSRF policy."""


class AgentResponseTooLargeError(RuntimeError):
    """Raised when a target response exceeds the maximum allowed byte cap."""


@dataclass(frozen=True)
class ValidatedTarget:
    url: str
    scheme: str
    hostname: str
    port: int
    pinned_ip: str
    resolved_ips: tuple[str, ...]


@dataclass(frozen=True)
class SafeHTTPResponse:
    status_code: int
    final_url: str
    body: bytes


def is_ip_address_allowed(ip: IPAddress) -> bool:
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped is not None:
            return is_ip_address_allowed(ip.ipv4_mapped)
        if ip in _IPV4_COMPAT_NETWORK:
            return False
        for nat64_net in _NAT64_NETWORKS:
            if ip in nat64_net:
                embedded_v4 = ipaddress.IPv4Address(ip.packed[12:16])
                return is_ip_address_allowed(embedded_v4)
        if ip.sixtofour is not None and not is_ip_address_allowed(ip.sixtofour):
            return False
        if ip.teredo is not None:
            if not is_ip_address_allowed(ip.teredo[0]) or not is_ip_address_allowed(ip.teredo[1]):
                return False

    if (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    ):
        return False

    if isinstance(ip, ipaddress.IPv4Address) and ip in _CGNAT_NETWORK:
        return False

    for net in _METADATA_NETWORKS:
        if ip in net:
            return False

    return ip.is_global


def _is_ambiguous_numeric_ip(hostname: str) -> bool:
    stripped = hostname.rstrip(".")
    if not stripped:
        return True
    try:
        ipaddress.ip_address(stripped)
        return False
    except ValueError:
        pass
    parts = stripped.split(".")
    return all(_DOTTED_PART_RE.match(part) for part in parts)


def validate_url_syntax(url: str) -> tuple[str, str, int]:
    if not url or len(url) > 2048:
        raise AgentSSRFBlockedError("URL is empty or exceeds maximum length.")
    if any(ch.isspace() or ord(ch) < 32 for ch in url) or "\\" in url:
        raise AgentSSRFBlockedError("URL contains disallowed characters.")

    parsed = urlparse(url)
    scheme = parsed.scheme.lower()
    if scheme not in {"http", "https"}:
        raise AgentSSRFBlockedError(f"Unsupported URL scheme: {scheme!r}.")
    if parsed.username is not None or parsed.password is not None:
        raise AgentSSRFBlockedError("URL userinfo credentials are not permitted.")
    if not parsed.netloc or not parsed.hostname:
        raise AgentSSRFBlockedError("URL must contain a valid hostname.")

    hostname = parsed.hostname.lower().rstrip(".")
    if not hostname or hostname in _BLOCKED_HOSTNAMES or hostname.endswith(_BLOCKED_SUFFIXES):
        raise AgentSSRFBlockedError(f"Hostname {hostname!r} is blocked by SSRF policy.")
    if _is_ambiguous_numeric_ip(hostname):
        raise AgentSSRFBlockedError(f"Ambiguous numeric IP {hostname!r} is not permitted.")

    try:
        literal_ip = ipaddress.ip_address(hostname)
    except ValueError:
        literal_ip = None

    if literal_ip is not None and not is_ip_address_allowed(literal_ip):
        raise AgentSSRFBlockedError(f"IP address {hostname!r} is blocked by SSRF policy.")

    try:
        port = parsed.port or (443 if scheme == "https" else 80)
    except ValueError as exc:
        raise AgentSSRFBlockedError("Invalid port in URL.") from exc

    if port < 1 or port > 65535:
        raise AgentSSRFBlockedError("Port out of valid range.")

    return scheme, hostname, port


def default_dns_resolver(hostname: str, port: int) -> list[str]:
    infos = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    ips: list[str] = []
    for info in infos:
        ip_str = info[4][0].split("%", 1)[0]
        if ip_str not in ips:
            ips.append(ip_str)
    return ips


def validate_and_resolve_url(
    url: str,
    *,
    resolver: ResolverFn = default_dns_resolver,
) -> ValidatedTarget:
    scheme, hostname, port = validate_url_syntax(url)
    try:
        literal_ip = ipaddress.ip_address(hostname)
    except ValueError:
        literal_ip = None

    if literal_ip is not None:
        resolved = [str(literal_ip)]
    else:
        try:
            resolved = resolver(hostname, port)
        except OSError as exc:
            raise AgentSSRFBlockedError(f"DNS resolution failed for {hostname!r}.") from exc

    if not resolved:
        raise AgentSSRFBlockedError(f"DNS returned no addresses for {hostname!r}.")

    for ip_str in resolved:
        try:
            parsed_ip = ipaddress.ip_address(ip_str)
        except ValueError as exc:
            raise AgentSSRFBlockedError(f"Invalid resolved IP {ip_str!r}.") from exc
        if not is_ip_address_allowed(parsed_ip):
            raise AgentSSRFBlockedError(f"Resolved IP {ip_str!r} is blocked by SSRF policy.")

    return ValidatedTarget(
        url=url,
        scheme=scheme,
        hostname=hostname,
        port=port,
        pinned_ip=resolved[0],
        resolved_ips=tuple(resolved),
    )


def _build_pinned_url(target: ValidatedTarget) -> str:
    parsed = urlparse(target.url)
    ip_obj = ipaddress.ip_address(target.pinned_ip)
    host_part = (
        f"[{target.pinned_ip}]"
        if isinstance(ip_obj, ipaddress.IPv6Address)
        else target.pinned_ip
    )
    default_port = 443 if target.scheme == "https" else 80
    netloc = host_part if target.port == default_port else f"{host_part}:{target.port}"
    return parsed._replace(netloc=netloc).geturl()


def _host_header_value(target: ValidatedTarget) -> str:
    ip_obj: IPAddress | None
    try:
        ip_obj = ipaddress.ip_address(target.hostname)
    except ValueError:
        ip_obj = None
    host = f"[{target.hostname}]" if isinstance(ip_obj, ipaddress.IPv6Address) else target.hostname
    default_port = 443 if target.scheme == "https" else 80
    return host if target.port == default_port else f"{host}:{target.port}"


async def safe_http_request(
    *,
    method: str,
    url: str,
    headers: dict[str, str] | None = None,
    content: bytes | None = None,
    timeout_ms: int = 10000,
    max_redirects: int = DEFAULT_MAX_REDIRECTS,
    max_response_bytes: int = DEFAULT_MAX_RESPONSE_BYTES,
    resolver: ResolverFn = default_dns_resolver,
    transport: httpx.AsyncBaseTransport | None = None,
) -> SafeHTTPResponse:
    current_url = url
    timeout_s = max(0.1, timeout_ms / 1000.0)
    timeout = httpx.Timeout(
        connect=min(DEFAULT_CONNECT_TIMEOUT_SECONDS, timeout_s),
        read=timeout_s,
        write=timeout_s,
        pool=min(DEFAULT_CONNECT_TIMEOUT_SECONDS, timeout_s),
    )
    client_kwargs: dict[str, object] = {
        "follow_redirects": False,
        "timeout": timeout,
        "trust_env": False,
        "verify": True,
    }
    if transport is not None:
        client_kwargs["transport"] = transport

    async with httpx.AsyncClient(**client_kwargs) as client:  # type: ignore[arg-type]
        initial_origin: tuple[str, str, int] | None = None
        for hop in range(max_redirects + 1):
            target = validate_and_resolve_url(current_url, resolver=resolver)
            current_origin = (target.scheme, target.hostname, target.port)
            if initial_origin is None:
                initial_origin = current_origin
            elif initial_origin[0] == "https" and target.scheme != "https":
                raise AgentSSRFBlockedError("HTTPS-to-HTTP redirect downgrade is not permitted.")

            pinned_url = _build_pinned_url(target)

            req_headers = dict(headers or {})
            if current_origin != initial_origin:
                req_headers = {
                    k: v
                    for k, v in req_headers.items()
                    if k.lower() not in _SENSITIVE_REDIRECT_HEADERS
                }
            req_headers["Host"] = _host_header_value(target)
            extensions: dict[str, object] = {}
            if target.scheme == "https":
                extensions["sni_hostname"] = target.hostname

            async with client.stream(
                method if hop == 0 else "GET",
                pinned_url,
                headers=req_headers,
                content=content if hop == 0 else None,
                extensions=extensions,
            ) as response:
                if response.status_code in {301, 302, 303, 307, 308}:
                    location = response.headers.get("location")
                    if not location:
                        raise AgentSSRFBlockedError("Redirect missing Location header.")
                    if hop >= max_redirects:
                        raise AgentSSRFBlockedError("Exceeded maximum redirect hops.")
                    current_url = urljoin(target.url, location)
                    continue

                content_length = response.headers.get("content-length")
                if content_length is not None:
                    try:
                        if int(content_length) > max_response_bytes:
                            raise AgentResponseTooLargeError("Response exceeds maximum size.")
                    except ValueError:
                        pass

                chunks: list[bytes] = []
                total = 0
                async for chunk in response.aiter_bytes():
                    total += len(chunk)
                    if total > max_response_bytes:
                        raise AgentResponseTooLargeError("Response exceeds maximum size.")
                    chunks.append(chunk)

                return SafeHTTPResponse(
                    status_code=response.status_code,
                    final_url=target.url,
                    body=b"".join(chunks),
                )

    raise AgentSSRFBlockedError("Exceeded maximum redirect hops.")
