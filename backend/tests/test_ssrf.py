"""SSRF protection security tests with mocked DNS and HTTP responses (Module 1.6)."""

from __future__ import annotations

import httpx
import pytest

from app.monitoring.ssrf_guard import (
    ResponseTooLargeError,
    SSRFBlockedError,
    safe_http_request,
    validate_and_resolve_url,
    validate_url_syntax,
)


@pytest.mark.parametrize(
    "bad_url",
    [
        "",
        "ftp://example.com/file",
        "file:///etc/passwd",
        "gopher://127.0.0.1:6379/_INFO",
        "https://user:pass@example.com/",
        "https://example.com\\@127.0.0.1/",
        "https://localhost/health",
        "https://sub.localhost/health",
        "https://service.internal/health",
        "https://printer.local/health",
        "http://127.0.0.1/health",
        "http://127.0.0.2/health",
        "http://0.0.0.0/health",
        "http://10.0.0.1/health",
        "http://172.16.0.1/health",
        "http://192.168.1.1/health",
        "http://100.64.0.1/health",
        "http://169.254.169.254/latest/meta-data/",
        "http://metadata.google.internal/computeMetadata/v1/",
        "http://[::1]/health",
        "http://[::127.0.0.1]/health",
        "http://[64:ff9b::127.0.0.1]/health",
        "http://[64:ff9b::169.254.169.254]/latest/meta-data/",
        "http://[::ffff:127.0.0.1]/health",
        "http://[::ffff:169.254.169.254]/latest/meta-data/",
        "http://[fd00:ec2::254]/latest/meta-data/",
        "http://[fe80::1]/health",
        "http://2130706433/",
        "http://0177.0.0.1/",
        "http://0x7f000001/",
        "http://127.1/",
    ],
)
def test_static_ssrf_bypasses_and_private_targets_are_blocked(bad_url: str) -> None:
    with pytest.raises(SSRFBlockedError):
        validate_url_syntax(bad_url)


def test_dns_resolution_blocks_if_any_record_is_private_or_ipv6_private() -> None:
    def _mixed_resolver(_host: str, _port: int) -> list[str]:
        return ["93.184.216.34", "10.0.0.5"]

    with pytest.raises(SSRFBlockedError):
        validate_and_resolve_url("https://rebind.example.com/api", resolver=_mixed_resolver)

    def _ipv6_ula_resolver(_host: str, _port: int) -> list[str]:
        return ["fd12:3456:789a::1"]

    with pytest.raises(SSRFBlockedError):
        validate_and_resolve_url("https://v6.example.com/api", resolver=_ipv6_ula_resolver)

    def _empty_resolver(_host: str, _port: int) -> list[str]:
        return []

    with pytest.raises(SSRFBlockedError):
        validate_and_resolve_url("https://nxdomain.example.com/api", resolver=_empty_resolver)


async def test_safe_http_request_pins_resolved_ip_against_dns_rebinding() -> None:
    calls = 0
    seen_urls: list[str] = []
    seen_hosts: list[str] = []
    seen_sni: list[object] = []

    def _rebinding_resolver(_host: str, _port: int) -> list[str]:
        nonlocal calls
        calls += 1
        # First call returns public IP; a second unpinned resolution would return 127.0.0.1.
        return ["93.184.216.34"] if calls == 1 else ["127.0.0.1"]

    def _handler(request: httpx.Request) -> httpx.Response:
        seen_urls.append(str(request.url))
        seen_hosts.append(request.headers["host"])
        seen_sni.append(request.extensions.get("sni_hostname"))
        return httpx.Response(200, text="ok")

    transport = httpx.MockTransport(_handler)
    res = await safe_http_request(
        method="GET",
        url="https://api.example.com/health",
        resolver=_rebinding_resolver,
        transport=transport,
    )
    assert res.status_code == 200
    assert res.body == b"ok"
    assert calls == 1
    assert seen_urls == ["https://93.184.216.34/health"]
    assert seen_hosts == ["api.example.com"]
    assert seen_sni == ["api.example.com"]


async def test_safe_http_request_validates_every_redirect_destination() -> None:
    def _resolver(host: str, _port: int) -> list[str]:
        if host == "public.example.com":
            return ["93.184.216.34"]
        if host == "evil-internal.example.com":
            return ["169.254.169.254"]
        return ["93.184.216.35"]

    def _handler(request: httpx.Request) -> httpx.Response:
        if request.headers["host"] == "public.example.com":
            return httpx.Response(
                302,
                headers={"Location": "http://evil-internal.example.com/latest/meta-data/"},
            )
        raise AssertionError("Redirect to unsafe host must not be executed")

    transport = httpx.MockTransport(_handler)
    with pytest.raises(SSRFBlockedError):
        await safe_http_request(
            method="GET",
            url="https://public.example.com/start",
            resolver=_resolver,
            transport=transport,
        )


async def test_safe_http_request_enforces_max_redirects_and_response_size_limit() -> None:
    def _resolver(_host: str, _port: int) -> list[str]:
        return ["93.184.216.34"]

    def _loop_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"Location": "https://api.example.com/loop"})

    with pytest.raises(SSRFBlockedError, match="redirect"):
        await safe_http_request(
            method="GET",
            url="https://api.example.com/loop",
            max_redirects=2,
            resolver=_resolver,
            transport=httpx.MockTransport(_loop_handler),
        )

    def _large_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"x" * 2048)

    with pytest.raises(ResponseTooLargeError):
        await safe_http_request(
            method="GET",
            url="https://api.example.com/big",
            max_response_bytes=1024,
            resolver=_resolver,
            transport=httpx.MockTransport(_large_handler),
        )


async def test_safe_http_request_ignores_proxy_env_enforces_tls_verify_and_handles_redirects(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:8888")
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:8888")
    monkeypatch.setenv("ALL_PROXY", "socks5://127.0.0.1:9050")

    captured_client_kwargs: dict[str, object] = {}
    orig_async_client = httpx.AsyncClient

    class InspectingAsyncClient(orig_async_client):
        def __init__(self, *args: object, **kwargs: object) -> None:
            captured_client_kwargs.update(kwargs)
            super().__init__(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr("app.monitoring.ssrf_guard.httpx.AsyncClient", InspectingAsyncClient)

    def _resolver(_host: str, _port: int) -> list[str]:
        return ["93.184.216.34"]

    def _relative_redirect_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/start":
            return httpx.Response(302, headers={"Location": "/v2/health"})
        return httpx.Response(200, text="ok-v2")

    res = await safe_http_request(
        method="GET",
        url="https://api.example.com/start",
        resolver=_resolver,
        transport=httpx.MockTransport(_relative_redirect_handler),
    )
    assert res.status_code == 200
    assert res.final_url == "https://api.example.com/v2/health"
    assert captured_client_kwargs.get("trust_env") is False
    assert captured_client_kwargs.get("verify") is True
    assert captured_client_kwargs.get("follow_redirects") is False

    # Chunked streaming response without Content-Length exceeding max_response_bytes
    class ChunkedStream(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b"a" * 600
            yield b"b" * 600

    def _chunked_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, stream=ChunkedStream())

    with pytest.raises(ResponseTooLargeError):
        await safe_http_request(
            method="GET",
            url="https://api.example.com/stream",
            max_response_bytes=1024,
            resolver=_resolver,
            transport=httpx.MockTransport(_chunked_handler),
        )

    # Redirect to non-HTTP scheme is blocked
    def _file_redirect_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"Location": "file:///etc/passwd"})

    with pytest.raises(SSRFBlockedError):
        await safe_http_request(
            method="GET",
            url="https://api.example.com/start",
            resolver=_resolver,
            transport=httpx.MockTransport(_file_redirect_handler),
        )


async def test_safe_http_request_strips_sensitive_headers_and_blocks_https_downgrade() -> None:
    def _resolver(_host: str, _port: int) -> list[str]:
        return ["93.184.216.34"]

    seen_headers: list[dict[str, str]] = []

    def _cross_origin_handler(request: httpx.Request) -> httpx.Response:
        seen_headers.append(dict(request.headers))
        if request.headers["host"] == "api.example.com":
            return httpx.Response(302, headers={"Location": "https://other.example.com/target"})
        return httpx.Response(200, text="ok")

    res = await safe_http_request(
        method="GET",
        url="https://api.example.com/start",
        headers={
            "Authorization": "Bearer secret",
            "Cookie": "sid=abc",
            "X-Api-Key": "k1",
            "X-Trace": "keep-me",
        },
        resolver=_resolver,
        transport=httpx.MockTransport(_cross_origin_handler),
    )
    assert res.status_code == 200
    assert "authorization" in seen_headers[0]
    assert "authorization" not in seen_headers[1]
    assert "cookie" not in seen_headers[1]
    assert "x-api-key" not in seen_headers[1]
    assert seen_headers[1]["x-trace"] == "keep-me"

    # HTTPS -> HTTP downgrade on redirect is blocked
    def _downgrade_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"Location": "http://api.example.com/insecure"})

    with pytest.raises(SSRFBlockedError, match="downgrade"):
        await safe_http_request(
            method="GET",
            url="https://api.example.com/start",
            resolver=_resolver,
            transport=httpx.MockTransport(_downgrade_handler),
        )
