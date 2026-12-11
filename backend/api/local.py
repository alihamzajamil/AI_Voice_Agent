"""Keep browser requests to the voice service on loopback."""

from urllib.parse import urlsplit

from fastapi import HTTPException, Request
from starlette.datastructures import Headers


LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}


def local_headers(headers: Headers) -> bool:
    origin = headers.get("origin")
    forwarded = headers.get("x-forwarded-host")
    try:
        if origin is not None:
            url = urlsplit(origin)
            if url.scheme not in {"http", "https"} or url.hostname not in LOOPBACK_HOSTS:
                return False
        # Next.js rewrites Host to the destination and retains the original here.
        return forwarded is None or urlsplit(f"//{forwarded}").hostname in LOOPBACK_HOSTS
    except ValueError:
        return False


async def require_local(request: Request):
    if not local_headers(request.headers):
        raise HTTPException(403, "Use the local voice service from a loopback address.")
