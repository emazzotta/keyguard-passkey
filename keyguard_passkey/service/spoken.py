"""Hand each answer that Telegram took to mazzotta-bot, which speaks it when it holds a spoken paragraph, and the ids
of the messages sent for each session, which the bot deletes once the session ended.

Each is off unless its URL at the bot and the token that the two services share are set. The bot decides.
"""
from __future__ import annotations

import json
import sys
import urllib.request
from dataclasses import dataclass
from typing import Final

from .notify import ClaudeNotice, Send, describe_failure, shown_title

RELAY_TIMEOUT_SECONDS: Final = 10


def _post(request: urllib.request.Request) -> None:
    with urllib.request.urlopen(request, timeout=RELAY_TIMEOUT_SECONDS) as response:
        response.read()


@dataclass(frozen=True)
class SpokenAnswerRelay:
    url: str
    token: str
    send: Send = _post

    def relay(self, notice: ClaudeNotice, reply_to: int) -> None:
        _post_json(self.send, self.url, self.token, "spoken answer", {
            "session": notice.session, "text": notice.text, "presence": notice.presence.value, "seen": notice.seen,
            "reply_to": reply_to, "title": shown_title(notice.title) or None})


@dataclass(frozen=True)
class SessionMessagesRelay:
    url: str
    token: str
    send: Send = _post

    def note(self, session: str, message_ids: list[int]) -> None:
        _post_json(self.send, self.url, self.token, "session messages",
                   {"session": session, "message_ids": message_ids})


def _post_json(send: Send, url: str, token: str, what: str, payload: dict[str, object]) -> None:
    """One try. A failure is one line without the body or the token."""
    request = urllib.request.Request(url, data=json.dumps(payload).encode(), method="POST", headers={
        "Content-Type": "application/json", "Authorization": f"Bearer {token}"})
    try:
        send(request)
    except (OSError, ValueError) as error:
        print(f"{what}: not sent ({describe_failure(error)})", file=sys.stderr, flush=True)


def spoken_answer_relay(url: str, token: str) -> SpokenAnswerRelay | None:
    return SpokenAnswerRelay(url, token) if url and token else None


def session_messages_relay(url: str, token: str) -> SessionMessagesRelay | None:
    return SessionMessagesRelay(url, token) if url and token else None
