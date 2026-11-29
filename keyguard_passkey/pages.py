"""The approval and enrolment pages, as both the loopback ceremony and the unlock service serve them.

They are read through the package loader, so a zipped copy of this client serves them too.
"""
from __future__ import annotations

import pkgutil
from collections.abc import Callable
from dataclasses import dataclass
from typing import Final, Optional

HTML: Final = "text/html; charset=utf-8"
JAVASCRIPT: Final = "text/javascript; charset=utf-8"
CSS: Final = "text/css; charset=utf-8"
APPROVE_ROUTE: Final = "/approve"
ENROLL_ROUTE: Final = "/enroll"
FRAME_CHECK_ROUTE: Final = "/frame-check"
ROUTES: Final = {
    APPROVE_ROUTE: ("approve.html", HTML),
    ENROLL_ROUTE: ("enroll.html", HTML),
    FRAME_CHECK_ROUTE: ("frame-check.html", HTML),
    "/frame-check.js": ("frame-check.js", JAVASCRIPT),
    "/approve.js": ("approve.js", JAVASCRIPT),
    "/enroll.js": ("enroll.js", JAVASCRIPT),
    "/page.js": ("page.js", JAVASCRIPT),
    "/store-client.js": ("store-client.js", JAVASCRIPT),
    "/transport-local.js": ("transport-local.js", JAVASCRIPT),
    "/transport-service.js": ("transport-service.js", JAVASCRIPT),
    "/unlock-core.js": ("unlock-core.js", JAVASCRIPT),
    "/owner-message.js": ("owner-message.js", JAVASCRIPT),
    "/pin-paste.js": ("pin-paste.js", JAVASCRIPT),
    "/pin-paste-form.js": ("pin-paste-form.js", JAVASCRIPT),
    "/typage.js": ("typage.js", JAVASCRIPT),
    "/unlock.css": ("unlock.css", CSS),
}
NO_FRAMING: Final = "frame-ancestors 'none'"
SECURITY_HEADERS: Final = {
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'self'; connect-src 'self'; style-src 'self'; img-src 'self' data:; "
        f"base-uri 'none'; form-action 'none'; {NO_FRAMING}"),
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
}


def security_headers(route: str, terminal_url: str) -> dict[str, str]:
    """The headers of a page: only the frame check may sit in a frame, and only in the web terminal's."""
    if route != FRAME_CHECK_ROUTE or not terminal_url:
        return dict(SECURITY_HEADERS)
    policy = SECURITY_HEADERS["Content-Security-Policy"].replace(NO_FRAMING, f"frame-ancestors {terminal_url}")
    return {**SECURITY_HEADERS, "Content-Security-Policy": policy}


@dataclass(frozen=True)
class Page:
    body: bytes
    content_type: str


PageSource = Callable[[str], Optional[Page]]


def page(route: str) -> Page | None:
    if route not in ROUTES:
        return None
    name, content_type = ROUTES[route]
    try:
        body = pkgutil.get_data(__package__ or "keyguard_passkey", f"pages/{name}")
    except OSError:
        return None
    return None if body is None else Page(body, content_type)
