from __future__ import annotations

import itertools
from collections.abc import Callable
from enum import Enum, auto

import pytest

from keyguard_passkey.service.announce import KeyguardAnnouncer
from keyguard_passkey.service.notify import ClaudeNotice, NoticeKind, notice_messages
from keyguard_passkey.service.requests import RequestQueue

PUBLIC_URL = "https://unlock.example.test"
TTL = 300
FAILED_MARK = "\u274c\U0001f510"
LOCK_MARK = "\U0001f510"


FIRST_ID = 500


class Delivery(Enum):
    SENT = auto()
    FAILED = auto()
    HELD = auto()


class RecordingNotifier:
    """Telegram takes each notice at once and names ids from 500 on, refuses each, or holds it until `release`."""

    def __init__(self, delivery: Delivery = Delivery.SENT) -> None:
        self.notices: list[ClaudeNotice] = []
        self.deleted: list[int] = []
        self.edits: list[tuple[int, str]] = []
        self.delivery = delivery
        self._held: list[Callable[[int | None], None]] = []
        self._ids = itertools.count(FIRST_ID)

    def claude_notice(self, notice: ClaudeNotice, on_sent: Callable[[int | None], None] | None = None) -> None:
        self.notices.append(notice)
        if on_sent is None:
            return
        if self.delivery is Delivery.HELD:
            self._held.append(on_sent)
        else:
            on_sent(next(self._ids) if self.delivery is Delivery.SENT else None)

    def release(self) -> None:
        for on_sent in self._held:
            on_sent(next(self._ids))
        self._held.clear()

    def delete(self, message_id: int) -> None:
        self.deleted.append(message_id)

    def edit(self, message_id: int, text: str) -> None:
        self.edits.append((message_id, text))


class Clock:
    now = 1000.0

    def __call__(self) -> float:
        return self.now


def payload(**over: object) -> dict[str, object]:
    return {"vars": ["DB_PASSWORD", "API_TOKEN"], "host": "devbox", "eph_pubkey": "pk", "ts": 1, "sig": "s",
            "session": "4a015f0f", "title": "Plan the migration", "notify": {"presence": "away", "container": "box-1"},
            **over}


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def notifier() -> RecordingNotifier:
    return RecordingNotifier()


@pytest.fixture
def queue(notifier, clock) -> RequestQueue:
    announcer = KeyguardAnnouncer(notifier, {"devbox": "dev box"}, PUBLIC_URL)
    return RequestQueue(ttl_seconds=TTL, now=clock, events=announcer)


def expire(queue: RequestQueue, clock: Clock) -> None:
    clock.now += TTL + 1
    queue.sweep()


FAILURE_TEXT = "Request expired with no answer: dev box asked to read DB_PASSWORD and API_TOKEN."


@pytest.mark.spec("docs/service.md")
@pytest.mark.parametrize("notify", [{"presence": "away"}, {"presence": "unknown"}, {"presence": "computer"},
                                    {"presence": "phone"}, {}, {"presence": "present"}, None, "away", 7])
def test_should_post_a_wait_notice_at_once_whatever_the_presence_or_the_client(queue, notifier, notify):
    body = payload(notify=notify)
    if notify is None:
        del body["notify"]
    request_id = queue.create(body)

    wait, = notifier.notices
    assert wait.kind is NoticeKind.KEYGUARD_WAIT
    assert wait.text == "Waiting for your approval: dev box asks to read DB_PASSWORD and API_TOKEN."
    assert wait.link == f"{PUBLIC_URL}/approve?id={request_id}"


@pytest.mark.spec("docs/service.md")
def test_should_delete_the_wait_notice_once_the_request_is_answered(queue, notifier, clock):
    queue.respond(queue.create(payload()), "sealed")

    expire(queue, clock)

    assert (notifier.deleted, notifier.edits, len(notifier.notices)) == ([FIRST_ID], [], 1)


@pytest.mark.spec("docs/service.md")
def test_should_delete_the_wait_notice_once_the_requester_withdraws_it(queue, notifier, clock):
    queue.withdraw(queue.create(payload()))

    expire(queue, clock)

    assert (notifier.deleted, notifier.edits, len(notifier.notices)) == ([FIRST_ID], [], 1)


@pytest.mark.spec("docs/service.md")
def test_should_delete_nothing_more_when_an_answered_request_is_collected_and_withdrawn(queue, notifier):
    request_id = queue.create(payload())
    queue.respond(request_id, "sealed")
    queue.get(request_id)
    queue.withdraw(request_id)

    assert notifier.deleted == [FIRST_ID]


@pytest.mark.spec("docs/service.md")
@pytest.mark.parametrize("presence", ["computer", "phone", "away", "unknown"])
def test_should_turn_the_wait_notice_into_the_failure_line_once_it_expires(queue, notifier, clock, presence):
    queue.create(payload(notify={"presence": presence, "container": "box-1"}))

    expire(queue, clock)
    expire(queue, clock)

    (message_id, text), = notifier.edits
    assert message_id == FIRST_ID
    assert FAILURE_TEXT in text and "Approve in browser" not in text
    assert (len(notifier.notices), notifier.deleted) == (1, [])


@pytest.mark.spec("docs/service.md")
def test_should_post_the_failure_line_when_the_wait_notice_never_reached_the_chat(clock):
    notifier = RecordingNotifier(Delivery.FAILED)
    queue = RequestQueue(ttl_seconds=TTL, now=clock, events=KeyguardAnnouncer(notifier, {"devbox": "dev box"}))
    closed = queue.create(payload())
    queue.respond(closed, "sealed")
    queue.create(payload())

    expire(queue, clock)

    assert [notice.kind for notice in notifier.notices] == [NoticeKind.KEYGUARD_WAIT, NoticeKind.KEYGUARD_WAIT,
                                                            NoticeKind.KEYGUARD_FAILED]
    assert notifier.notices[-1].text == FAILURE_TEXT
    assert (notifier.deleted, notifier.edits) == ([], [])


@pytest.mark.spec("docs/service.md")
def test_should_delete_a_wait_notice_that_reached_the_chat_after_its_answer(clock):
    notifier = RecordingNotifier(Delivery.HELD)
    queue = RequestQueue(ttl_seconds=TTL, now=clock, events=KeyguardAnnouncer(notifier, {"devbox": "dev box"}))
    queue.respond(queue.create(payload()), "sealed")
    assert notifier.deleted == []

    notifier.release()

    assert notifier.deleted == [FIRST_ID]


@pytest.mark.spec("docs/service.md")
def test_should_edit_a_wait_notice_that_reached_the_chat_after_its_expiry(clock):
    notifier = RecordingNotifier(Delivery.HELD)
    queue = RequestQueue(ttl_seconds=TTL, now=clock, events=KeyguardAnnouncer(notifier, {"devbox": "dev box"}))
    queue.create(payload())
    expire(queue, clock)
    assert notifier.edits == []

    notifier.release()

    (message_id, text), = notifier.edits
    assert message_id == FIRST_ID and FAILURE_TEXT in text


@pytest.mark.spec("docs/service.md")
@pytest.mark.parametrize(("over", "action"), [
    ({"vars": ["A"]}, "read A"),
    ({"vars": ["A", "B"]}, "read A and B"),
    ({"vars": ["A", "B", "C"]}, "read A, B and C"),
    ({"vars": ["A", "B", "C", "D", "E"]}, "read A, B, C and 2 more"),
    ({"vars": ["A"], "op": "set", "value": "c2VhbGVk"}, "set A"),
    ({"vars": ["A"], "op": "rm"}, "remove A"),
    ({"vars": ["A", "<b>B</b>", "1C", "D" * 65]}, "read A and 3 more"),
    ({"vars": ["<b>B</b>", "_" + "D" * 64]}, "read 2 variables"),
    ({"vars": ["A", 7]}, "read A and 1 more"),
    ({"vars": "A"}, "read 0 variables"),
    ({"vars": [], "op": "list"}, "list the variable names"),
    ({"vars": [], "op": "sign", "text": "yes", "target": "212df38e-7c4b-4a51-9d0e-3f6b2a8c1e57", "target_box": "macbook"},
     "sign a message"),
])
def test_should_say_what_a_request_asks_by_its_operation_and_its_variables(queue, notifier, over, action):
    queue.create(payload(**over))

    assert notifier.notices[0].text == f"Waiting for your approval: dev box asks to {action}."


@pytest.mark.spec("docs/service.md")
def test_should_name_the_variables_but_never_a_value_in_either_notice(queue, notifier, clock):
    queue.create(payload(vars=["TELEGRAM_BOT_WEB_TERMINAL_AUTOMATION_TOKEN"], op="set", value="c2VhbGVk"))
    expire(queue, clock)

    texts = [*notice_messages(notifier.notices[0]), *(text for _message_id, text in notifier.edits)]

    assert len(texts) == 2
    assert all("set TELEGRAM_BOT_WEB_TERMINAL_AUTOMATION_TOKEN." in text for text in texts)
    assert not any("c2VhbGVk" in text for text in texts)


@pytest.mark.spec("docs/service.md")
def test_should_name_a_requester_by_its_label_and_an_unlisted_one_as_such(queue, notifier):
    queue.create(payload(host="stranger"))
    queue.create(payload(host=["devbox"]))

    assert [notice.text for notice in notifier.notices] == [
        "Waiting for your approval: an unlisted machine asks to read DB_PASSWORD and API_TOKEN."] * 2


@pytest.mark.spec("docs/service.md")
def test_should_carry_the_session_title_and_container_of_the_request(queue, notifier, clock):
    queue.create(payload())
    expire(queue, clock)

    for notice in notifier.notices:
        assert (notice.session, notice.title, notice.container) == ("4a015f0f", "Plan the migration", "box-1")


@pytest.mark.spec("docs/service.md")
def test_should_carry_no_session_when_the_requester_has_none(queue, notifier):
    body = payload()
    del body["session"], body["title"]

    queue.create(body)

    wait, = notifier.notices
    assert (wait.session, wait.title) == (None, None)


@pytest.mark.spec("docs/service.md")
def test_should_build_the_link_from_the_settings_and_never_from_the_request(notifier):
    announcer = KeyguardAnnouncer(notifier, {"devbox": "dev box"}, "")
    queue = RequestQueue(events=announcer)

    queue.create(payload(title="https://evil.example/approve", notify={"presence": "away", "link": "https://evil.example"}))

    wait, = notifier.notices
    assert wait.link is None


@pytest.mark.spec("docs/service.md")
def test_should_write_the_wait_notice_with_its_mark_first_and_the_approve_link(queue, notifier):
    request_id = queue.create(payload())

    message, = notice_messages(notifier.notices[0])

    assert message.splitlines() == [
        f"{LOCK_MARK} Waiting for your approval: dev box asks to read DB_PASSWORD and API_TOKEN.", "",
        f'<a href="{PUBLIC_URL}/approve?id={request_id}">Approve in browser</a>', "",
        "box-1", "[session 4a015f0f (Plan the migration)]"]


@pytest.mark.spec("docs/service.md")
def test_should_keep_the_title_above_when_the_request_names_no_session(queue, notifier):
    queue.create(payload(session=None))

    message, = notice_messages(notifier.notices[0])

    assert message.splitlines()[-1] == "Plan the migration \u00b7 box-1"


@pytest.mark.spec("docs/service.md")
def test_should_write_the_failure_line_with_its_mark_first(queue, notifier, clock):
    queue.create(payload(notify={"presence": "computer", "container": "box-1"}))
    expire(queue, clock)

    (_message_id, message), = notifier.edits

    assert message.splitlines() == [
        f"{FAILED_MARK} Request expired with no answer: dev box asked to read DB_PASSWORD and API_TOKEN.", "",
        "box-1", "[session 4a015f0f (Plan the migration)]"]


@pytest.mark.spec("docs/service.md")
def test_should_write_a_notice_of_a_requester_without_a_session_as_one_line(queue, notifier, clock):
    queue.create(payload(notify={"presence": "computer"}, session=None, title=None))
    expire(queue, clock)

    (_message_id, message), = notifier.edits

    assert message == f"{FAILED_MARK} Request expired with no answer: dev box asked to read DB_PASSWORD and API_TOKEN."
