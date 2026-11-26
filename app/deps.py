"""Shared FastAPI dependencies: database sessions, object store, caller details."""

from __future__ import annotations

import ipaddress
from functools import lru_cache

from fastapi import Request
from sqlalchemy.orm import Session, sessionmaker

from .evidence.storage import ObjectStore

IPNet = ipaddress.IPv4Network | ipaddress.IPv6Network


def session_factory(request: Request) -> sessionmaker[Session]:
    return request.app.state.session_factory


def object_store(request: Request) -> ObjectStore:
    return request.app.state.object_store


@lru_cache(maxsize=16)
def _networks(spec: str) -> tuple[IPNet, ...]:
    out: list[IPNet] = []
    for part in spec.split(","):
        if part.strip():
            out.append(ipaddress.ip_network(part.strip(), strict=False))
    return tuple(out)


def _ip(text: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    try:
        return ipaddress.ip_address(text.strip())
    except ValueError:
        return None


def resolve_client_ip(peer: str | None, forwarded_for: str | None, real_ip: str | None, trusted: str) -> str | None:
    """The caller's address (ASVS V15.3.4, V4.1.3). The forwarding headers are believed only when the direct
    peer is a trusted proxy (nginx). nginx replaces X-Forwarded-For with the address it saw (it does not
    append), so a value the client sent is never passed on. XFF is read from the right: the first address
    outside the trusted ranges is the client; if all are inside them (a client on a private network), the
    leftmost is."""
    if not peer:
        return None
    peer_ip = _ip(peer)
    nets = _networks(trusted)
    if peer_ip is None or not any(peer_ip in n for n in nets):
        return peer[:45]
    if forwarded_for:
        hops = [_ip(h) for h in forwarded_for.split(",") if h.strip()]
        if hops and all(h is not None for h in hops):
            for addr in reversed(hops):
                if not any(addr in n for n in nets):  # type: ignore[operator]
                    return str(addr)
            return str(hops[0])  # every hop is a trusted-range address: the leftmost is the origin (a LAN client)
    addr = _ip(real_ip) if real_ip else None
    return str(addr) if addr is not None else peer[:45]


def client_ip(request: Request) -> str | None:
    """The real client address. Behind nginx the direct peer is nginx; see resolve_client_ip."""
    trusted = request.app.state.settings.trusted_proxies
    return resolve_client_ip(request.client.host if request.client else None, request.headers.get("x-forwarded-for"),
                             request.headers.get("x-real-ip"), trusted)
