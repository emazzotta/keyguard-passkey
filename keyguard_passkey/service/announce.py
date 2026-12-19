"""Tells the owner's chat about unlock requests: a wait notice for each one, whatever the presence, which goes away
once the request is answered or withdrawn, and turns into a failure line, without its link, when it expires.

All go through the notifier of the session pings. The text names the requester by the label in the settings and the
variables by name, never a value. The link comes from the settings and the request's id, never from the request.
"""
from __future__ import annotations

import re
import threading
from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum, auto
from typing import Final

from .notify import ClaudeNotice, NoticeKind, Notifier, notice_message
from .requests import UnlockRequest

APPROVE_PATH: Final = "/approve?id="
UNLISTED_REQUESTER: Final = "an unlisted machine"
KEYGUARD_ORIGIN: Final = "unlock service"
ACTIONS: Final = {"set": "set", "rm": "remove"}
WHOLE_ACTIONS: Final = {"list": "list the variable names", "sign": "sign a message"}
SHOWN_NAME: Final = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,63}")
MAX_SHOWN_NAMES: Final = 3


class Ending(Enum):
    CLOSED = auto()
    EXPIRED = auto()


@dataclass
class Wait:
    """A wait notice on its way or in the chat. An end that comes before Telegram named the message waits here."""
    request: UnlockRequest
    message_id: int | None = None
    ending: Ending | None = None


class KeyguardAnnouncer:
    """The listener of the request queue."""

    def __init__(self, notifier: Notifier, labels: Mapping[str, str], public_url: str = "") -> None:
        self._notifier = notifier
        self._labels = labels
        self._public_url = public_url
        self._waits: dict[str, Wait] = {}
        self._lock = threading.Lock()

    def created(self, request: UnlockRequest) -> None:
        link = f"{self._public_url}{APPROVE_PATH}{request.id}" if self._public_url else None
        with self._lock:
            self._waits[request.id] = Wait(request)
        self._notifier.claude_notice(self._notice(request, NoticeKind.KEYGUARD_WAIT, link),
                                     lambda message_id: self._sent(request.id, message_id))

    def closed(self, request: UnlockRequest) -> None:
        self._end(request, Ending.CLOSED)

    def expired(self, request: UnlockRequest) -> None:
        self._end(request, Ending.EXPIRED)

    def _end(self, request: UnlockRequest, ending: Ending) -> None:
        with self._lock:
            wait = self._waits.get(request.id)
            if wait is not None and wait.message_id is None:
                wait.ending = ending
                return
            self._waits.pop(request.id, None)
        self._finish(request, ending, wait.message_id if wait else None)

    def _sent(self, request_id: str, message_id: int | None) -> None:
        with self._lock:
            wait = self._waits.get(request_id)
            if wait is None:
                return
            wait.message_id = message_id
            if wait.ending is None and message_id is not None:
                return
            del self._waits[request_id]
        if wait.ending is not None:
            self._finish(wait.request, wait.ending, message_id)

    def _finish(self, request: UnlockRequest, ending: Ending, message_id: int | None) -> None:
        """The wait notice goes, or becomes the failure line. With no wait notice to edit, a failure gets its own."""
        if ending is Ending.CLOSED:
            if message_id is not None:
                self._notifier.delete(message_id)
            return
        failure = self._notice(request, NoticeKind.KEYGUARD_FAILED)
        if message_id is None:
            self._notifier.claude_notice(failure)
        else:
            self._notifier.edit(message_id, notice_message(failure))

    def _notice(self, request: UnlockRequest, kind: NoticeKind, link: str | None = None) -> ClaudeNotice:
        text = (f"Waiting for your approval: {self._what(request, 'asks')}." if kind is NoticeKind.KEYGUARD_WAIT
                else f"Request expired with no answer: {self._what(request, 'asked')}.")
        container = request.hint.container if request.hint else None
        return ClaudeNotice(session=request.session, container=container, text=text, origin=KEYGUARD_ORIGIN, kind=kind,
                            title=request.title, link=link)

    def _what(self, request: UnlockRequest, verb: str) -> str:
        # The queue keeps host and vars as posted and the phone checks them, so a wrong type must not stop a notice.
        who = self._labels.get(request.host, UNLISTED_REQUESTER) if isinstance(request.host, str) else UNLISTED_REQUESTER
        return f"{who} {verb} to {_action(request)}"


def _action(request: UnlockRequest) -> str:
    if request.op in WHOLE_ACTIONS:
        return WHOLE_ACTIONS[request.op]
    return f"{ACTIONS.get(request.op or '', 'read')} {_variables(request.vars)}"


def _variables(posted: object) -> str:
    """Up to three names, then the count of the rest. Only a name that is a variable name shows, since anyone can post."""
    names = posted if isinstance(posted, list) else []
    shown = [name for name in names if isinstance(name, str) and SHOWN_NAME.fullmatch(name)][:MAX_SHOWN_NAMES]
    rest = len(names) - len(shown)
    if not shown:
        return f"{rest} {'variable' if rest == 1 else 'variables'}"
    if rest:
        return f"{', '.join(shown)} and {rest} more"
    return shown[0] if len(shown) == 1 else f"{', '.join(shown[:-1])} and {shown[-1]}"
