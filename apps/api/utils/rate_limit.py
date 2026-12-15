"""Shared rate limiter — defined separately from main.py so routers can
import it without a circular import (main.py imports the routers)."""
from slowapi import Limiter
from slowapi.util import get_remote_address
from starlette.requests import Request


def client_ip(request: Request) -> str:
    """X-Forwarded-For is whatever the caller sent, so it can't count attempts.
    Cloudflare, in front of Render, always overwrites CF-Connecting-IP."""
    return request.headers.get("cf-connecting-ip") or get_remote_address(request)


limiter = Limiter(key_func=client_ip)
