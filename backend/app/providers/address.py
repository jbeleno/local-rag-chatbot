"""Addresses typed by the user: which ones are accepted and where they lead."""

from ipaddress import IPv4Address, IPv6Address, ip_address
from urllib.parse import SplitResult, urlsplit

from app.providers.errors import SettingsError

_MAX_LENGTH = 500
# What people paste when they copy the address of an example
_ENDPOINTS = ("/chat/completions", "/completions", "/models")


def clean_address(address: str) -> str:
    """The base address, without a final slash. Raises SettingsError if it cannot be used."""
    parts = _split(address.strip())
    host = parts.hostname or ""
    if parts.scheme not in ("http", "https") or not host or len(address) > _MAX_LENGTH:
        raise SettingsError("address_invalid", "Write an address such as http://localhost:1234/v1")
    if parts.username is not None or parts.password is not None or parts.query or parts.fragment:
        raise SettingsError("address_invalid", "The address cannot hold credentials or parameters")
    ip = _ip(host)
    if ip and (ip.is_link_local or ip.is_multicast or ip.is_unspecified):
        raise SettingsError("address_invalid", "That address does not belong to a model server")
    if parts.scheme == "http" and not _is_nearby(host, ip):
        raise SettingsError("address_insecure", "Outside your network the address must be https")
    path = parts.path.rstrip("/")
    for endpoint in _ENDPOINTS:
        path = path.removesuffix(endpoint)
    return f"{parts.scheme}://{parts.netloc.lower()}{path}"


def receiver(base_url: str) -> str | None:
    """Who gets what is sent to an address, or None when it does not leave this computer."""
    # The address of Ollama can come from its settings without a scheme
    parts = _split(base_url if "://" in base_url else f"http://{base_url}")
    host = parts.hostname or ""
    ip = _ip(host)
    is_here = ip.is_loopback or ip.is_unspecified if ip else _is_this_computer(host)
    return None if is_here else parts.netloc.lower()


def _is_this_computer(name: str) -> bool:
    return name in ("localhost", "host.docker.internal") or name.endswith(".localhost")


def _is_nearby(host: str, ip: IPv4Address | IPv6Address | None) -> bool:
    if ip:
        return not ip.is_global
    return "." not in host or host.endswith(".local") or _is_this_computer(host)


def _split(address: str) -> SplitResult:
    try:
        parts = urlsplit(address)
        _ = parts.port
    except ValueError as error:
        raise SettingsError("address_invalid", "The address is not valid") from error
    return parts


def _ip(host: str) -> IPv4Address | IPv6Address | None:
    try:
        ip = ip_address(host)
    except ValueError:
        return None
    return ip.ipv4_mapped or ip if isinstance(ip, IPv6Address) else ip
