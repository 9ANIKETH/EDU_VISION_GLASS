"""Config-driven HTTP helper. No provider URL, key or API shape is hard-coded.

Security defaults: HTTPS only (http allowed for localhost), no redirects, no
private/link-local destinations, bounded responses, and no CR/LF in headers.
"""

from __future__ import annotations

import ipaddress
import json
import re
import socket
from string import Template
from typing import Any, Dict, Optional, Tuple
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

MAX_RESPONSE_BYTES = 2_000_000
MAX_ERROR_CHARS = 200
_HEADER_NAME_RE = re.compile(r"^[A-Za-z0-9!#$%&'*+.^_`|~-]+$")


class _NoRedirect(HTTPRedirectHandler):
    """Do not follow redirects: an endpoint must not silently move to another host."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def dig(payload: Any, dotted: str) -> Any:
    """Read a dotted path such as 'results.0.latitude' from JSON-like data."""
    node = payload
    for part in dotted.split("."):
        if isinstance(node, dict) and part in node:
            node = node[part]
        elif isinstance(node, list) and part.lstrip("-").isdigit():
            index = int(part)
            if -len(node) <= index < len(node):
                node = node[index]
            else:
                return None
        else:
            return None
    return node


def sanitize_url(endpoint: str) -> str:
    """Strip credentials/query/fragment so URLs are safe to log."""
    try:
        parsed = urlparse(str(endpoint))
        host = parsed.hostname or ""
        port = f":{parsed.port}" if parsed.port else ""
        path = parsed.path or ""
        return f"{parsed.scheme}://{host}{port}{path}"
    except (TypeError, ValueError):
        return "<invalid-url>"


def safe_error(exc: BaseException, endpoint: str = "") -> str:
    """Return a short error string that cannot leak credentials or a full URL."""
    text = str(exc)
    if endpoint and endpoint in text:
        text = text.replace(endpoint, sanitize_url(endpoint))
    text = re.sub(r"[\r\n\t]+", " ", text)
    return text[:MAX_ERROR_CHARS]


def _is_loopback_host(host: str) -> bool:
    if host.casefold() in {"localhost", "ip6-localhost", "ip6-loopback"}:
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _blocked_ip(ip: ipaddress._BaseAddress, allow_private: bool) -> bool:
    if ip.is_loopback:
        return False
    if allow_private:
        return ip.is_link_local or ip.is_multicast or ip.is_unspecified or ip.is_reserved
    return (
        ip.is_private
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_unspecified
        or ip.is_reserved
    )


def validate_endpoint(
    endpoint: str,
    *,
    allow_insecure_http: bool = False,
    allow_private: bool = False,
) -> Tuple[bool, str]:
    """Best-effort SSRF guard. Does not protect against DNS rebinding after check."""
    value = str(endpoint or "").strip()
    if not value:
        return False, "no endpoint configured"
    try:
        parsed = urlparse(value)
    except ValueError as exc:
        return False, f"invalid endpoint: {safe_error(exc)}"
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return False, "unsupported endpoint scheme (only http/https with a host are allowed)"
    if parsed.username or parsed.password:
        return False, "endpoint must not contain credentials"
    host = parsed.hostname or ""
    if not host:
        return False, "endpoint has no host"
    if parsed.scheme == "http" and not (allow_insecure_http or _is_loopback_host(host)):
        return False, "https is required (http only for localhost or an explicitly trusted endpoint)"
    try:
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (socket.gaierror, ValueError, OSError) as exc:
        return False, f"endpoint host could not be resolved: {safe_error(exc, value)}"
    if not infos:
        return False, "endpoint host could not be resolved"
    for info in infos:
        try:
            ip = ipaddress.ip_address(info[4][0].split("%", 1)[0])
        except ValueError:
            return False, "endpoint resolved to an invalid address"
        if _blocked_ip(ip, allow_private):
            return False, f"endpoint resolves to a blocked address ({ip})"
    return True, ""


def _clean_headers(headers: Optional[Dict[str, Any]]) -> Tuple[Optional[Dict[str, str]], str]:
    cleaned: Dict[str, str] = {}
    for raw_name, raw_value in dict(headers or {}).items():
        name = str(raw_name)
        value = str(raw_value)
        if not _HEADER_NAME_RE.fullmatch(name):
            return None, f"invalid HTTP header name: {name[:40]!r}"
        if any(ch in value for ch in "\r\n") or len(value) > 4096:
            return None, f"invalid HTTP header value for {name[:40]!r}"
        cleaned[name] = value
    return cleaned, ""


def request_bytes(
    endpoint: str,
    method: str = "GET",
    headers: Optional[Dict[str, Any]] = None,
    body: Optional[bytes] = None,
    timeout_s: float = 5.0,
    allow_insecure_http: bool = False,
    allow_private: bool = False,
) -> Tuple[Optional[bytes], str]:
    """Return (raw bytes, error). Outbound calls are deliberately restricted."""
    ok, error = validate_endpoint(
        endpoint, allow_insecure_http=allow_insecure_http, allow_private=allow_private
    )
    if not ok:
        return None, error
    try:
        timeout = max(0.1, float(timeout_s))
    except (TypeError, ValueError):
        return None, "invalid timeout"
    clean_headers, error = _clean_headers(headers)
    if error:
        return None, error
    use_method = (method or ("POST" if body else "GET")).upper()
    try:
        req = Request(endpoint, data=body, headers=clean_headers, method=use_method)
        opener = build_opener(_NoRedirect())
        with opener.open(req, timeout=timeout) as response:
            raw = response.read(MAX_RESPONSE_BYTES + 1)
        if len(raw) > MAX_RESPONSE_BYTES:
            return None, "response too large"
        return raw, ""
    except (HTTPError, URLError, TimeoutError, ValueError, OSError) as exc:
        return None, safe_error(exc, endpoint)


def request_json(
    endpoint: str,
    method: str = "GET",
    headers: Optional[Dict[str, Any]] = None,
    body_template: str = "",
    substitutions: Optional[Dict[str, str]] = None,
    timeout_s: float = 5.0,
    allow_insecure_http: bool = False,
    allow_private: bool = False,
) -> Tuple[Optional[Any], str]:
    """Return (parsed JSON, error). Never raises network errors to the caller."""
    data: Optional[bytes] = None
    if body_template:
        try:
            rendered = Template(str(body_template)).safe_substitute(**(substitutions or {}))
        except (TypeError, ValueError) as exc:
            return None, f"invalid body template: {safe_error(exc)}"
        data = rendered.encode("utf-8")
    raw, error = request_bytes(
        endpoint,
        method=method,
        headers=headers,
        body=data,
        timeout_s=timeout_s,
        allow_insecure_http=allow_insecure_http,
        allow_private=allow_private,
    )
    if error:
        return None, error
    try:
        return json.loads(raw.decode("utf-8", errors="replace")), ""
    except (UnicodeError, ValueError) as exc:
        return None, f"invalid JSON response: {safe_error(exc)}"


def render(template: str, **values: str) -> str:
    """Substitute $phone / $message style placeholders from config templates."""
    return Template(str(template or "")).safe_substitute(**values)
