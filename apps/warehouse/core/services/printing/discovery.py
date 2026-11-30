"""Network discovery - finds hosts listening on the usual raw printing ports"""

from __future__ import annotations

import ipaddress
import socket
from concurrent.futures import ThreadPoolExecutor

from apps.warehouse.core.exceptions import ApiBaseException

DISCOVERY_PORT = 9100
MAX_HOSTS = 1024
CONNECT_TIMEOUT = 0.4


def local_network() -> ipaddress.IPv4Network:
    """The /24 the server lives in (no packets are sent by the UDP "connect")"""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        try:
            sock.connect(("10.255.255.255", 1))
            host = sock.getsockname()[0]
        except OSError:
            host = "127.0.0.1"
    return ipaddress.ip_network(f"{host}/24", strict=False)  # type: ignore[return-value]


def _parse_network(network: str | None) -> ipaddress.IPv4Network:
    if not network:
        return local_network()
    try:
        parsed = ipaddress.ip_network(network.strip(), strict=False)
    except ValueError:
        raise ApiBaseException(f"Invalid network '{network}'", http_status=400)
    if not isinstance(parsed, ipaddress.IPv4Network) or not parsed.is_private:
        raise ApiBaseException("Only private IPv4 networks can be scanned", 400)
    if parsed.num_addresses > MAX_HOSTS:
        raise ApiBaseException(f"Network too large (max {MAX_HOSTS} hosts)", 400)
    return parsed


def _probe(ip: str, port: int) -> bool:
    try:
        with socket.create_connection((ip, port), timeout=CONNECT_TIMEOUT):
            return True
    except OSError:
        return False


def discover_printers(
    network: str | None = None, port: int = DISCOVERY_PORT
) -> list[str]:
    """IPs of the hosts of `network` accepting connections on `port`, sorted"""
    hosts = [str(ip) for ip in _parse_network(network).hosts()]
    with ThreadPoolExecutor(max_workers=64) as pool:
        alive = list(pool.map(lambda ip: _probe(ip, port), hosts))
    found = [ip for ip, ok in zip(hosts, alive) if ok]
    return sorted(found, key=lambda ip: tuple(int(p) for p in ip.split(".")))
