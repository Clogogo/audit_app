"""A receipt photo posted in Slack is attached to the payment its caption names."""
import hashlib
import hmac
import io
import json
import time

import pytest
from PIL import Image

from models import Term
from routers import slack
from tests.test_payment_checklist import _income, _payment, _rows

SECRET, CHANNEL, ADMIN = "signing-secret", "C123", "UADMIN"


def _photo(size=(300, 200)):
    out = io.BytesIO()
    Image.new("RGB", size, "white").save(out, "PNG")
    return out.getvalue()


@pytest.fixture
def slack_app(monkeypatch):
    for key, value in {"SLACK_SIGNING_SECRET": SECRET, "SLACK_BOT_TOKEN": "xoxb-test",
                       "SLACK_CHANNEL_ID": CHANNEL, "SLACK_ADMIN_USER_IDS": f"UOTHER, {ADMIN}"}.items():
        monkeypatch.setenv(key, value)
    replies: list[str] = []
    monkeypatch.setattr(slack, "_reply", lambda event, text: replies.append(text))
    monkeypatch.setattr(slack, "_download", lambda url: _photo())
    slack._seen.clear()
    return replies


def _send(client, body, secret=SECRET, at=None):
    raw = json.dumps(body).encode()
    stamp = str(int(at or time.time()))
    signature = "v0=" + hmac.new(secret.encode(), b"v0:" + stamp.encode() + b":" + raw, hashlib.sha256).hexdigest()
    return client.post("/slack/events", content=raw, headers={
        "X-Slack-Request-Timestamp": stamp, "X-Slack-Signature": signature, "Content-Type": "application/json"})


def _post(client, caption, event_id="Ev1", **event):
    return _send(client, {"type": "event_callback", "event_id": event_id, "event": {
        "type": "message", "subtype": "file_share", "channel": CHANNEL, "user": ADMIN, "text": caption, "ts": "1.1",
        "files": [{"mimetype": "image/png", "url_private_download": "https://files.slack.com/a.png"}], **event}})


def _code(client, db_session):
    (row,) = _rows(client)
    return client.get(f"/students/{row['student_id']}").json()["current_payment_reference"]


def test_slack_can_verify_the_address(client, slack_app):
    resp = _send(client, {"type": "url_verification", "challenge": "abc"})

    assert resp.json() == {"challenge": "abc"}


def test_unsigned_or_old_requests_are_refused(client, slack_app):
    body = {"type": "url_verification", "challenge": "abc"}

    assert _send(client, body, secret="wrong").status_code == 401
    assert _send(client, body, at=time.time() - 3600).status_code == 401


def test_refused_when_slack_is_not_set_up(client, monkeypatch):
    monkeypatch.delenv("SLACK_SIGNING_SECRET", raising=False)

    assert _send(client, {"type": "url_verification", "challenge": "abc"}, secret="").status_code == 503


def test_receipt_is_attached_to_the_matching_payment(client, db_session, slack_app):
    _payment(client, db_session)
    code = _code(client, db_session)

    assert _post(client, f"{code}, 25,000, Transfer, 000123").status_code == 200

    (row,) = _rows(client)
    assert (row["receipt_number"], row["complete"]) == ("000123", True)
    assert slack_app == ["✅ Receipt 000123 saved for Ada Obi, ₦25,000 on 10 Sep 2026. Payment complete."]


def test_receipt_waits_when_the_money_is_not_on_a_statement(client, db_session, slack_app):
    _payment(client, db_session, verified=False)

    _post(client, f"{_code(client, db_session)}, 25000, Transfer, 000123")

    assert "waiting for bank verification" in slack_app[0]


def test_nothing_is_saved_when_no_payment_has_that_amount(client, db_session, slack_app):
    _payment(client, db_session)

    _post(client, f"{_code(client, db_session)}, 999, Transfer, 000123")

    assert _rows(client)[0]["receipt_number"] is None
    assert slack_app[0].startswith("❌")


def test_a_caption_that_cannot_be_read_explains_the_format(client, db_session, slack_app):
    _post(client, "here is the receipt")

    assert "student code, receipt number" in slack_app[0]


def test_a_repeat_delivery_is_answered_once(client, db_session, slack_app):
    _payment(client, db_session)
    caption = f"{_code(client, db_session)}, 25000, Transfer, 000123"

    _post(client, caption)
    _post(client, caption)
    slack._seen.clear()  # as after a restart
    _post(client, caption)

    assert len(slack_app) == 1


def test_other_people_channels_and_bots_are_ignored(client, db_session, slack_app):
    _payment(client, db_session)
    caption = f"{_code(client, db_session)}, 25000, Transfer, 000123"

    _post(client, caption, "Ev2", channel="CELSEWHERE")
    _post(client, caption, "Ev3", bot_id="B1")
    _post(client, caption, "Ev4", user="USTRANGER")

    assert _rows(client)[0]["receipt_number"] is None
    assert slack_app == ["❌ Only the school admins can upload receipts here."]


def test_large_photos_are_shrunk_and_other_files_refused():
    import os
    out = io.BytesIO()
    Image.frombytes("RGB", (2500, 2500), os.urandom(2500 * 2500 * 3)).save(out, "PNG")

    small = slack._fit(out.getvalue())

    assert len(small) <= 1024 * 1024 and max(Image.open(io.BytesIO(small)).size) <= 1600
    with pytest.raises(ValueError):
        slack._fit(b"%PDF-1.4")


@pytest.mark.parametrize("url", ["http://files.slack.com/a", "https://evil.example/a", "https://files.slack.com.evil.example/a"])
def test_the_token_is_only_sent_to_slack(url):
    with pytest.raises(ValueError):
        slack._download(url)


def test_oversized_requests_are_refused_before_being_checked(client, slack_app):
    resp = client.post("/slack/events", content=b"x" * (1024 * 1024 + 1))

    assert resp.status_code == 413


@pytest.mark.parametrize("stamp, signature", [(None, "v0=é"), ("²", "v0=abc")])
def test_malformed_headers_are_refused_not_crashed(client, slack_app, stamp, signature):
    stamp = stamp or str(int(time.time()))
    resp = client.post("/slack/events", content=b"{}", headers={
        "X-Slack-Request-Timestamp": stamp.encode("latin-1"), "X-Slack-Signature": signature.encode("latin-1")})

    assert resp.status_code == 401


def test_a_reply_stays_in_the_thread_the_photo_was_posted_in(monkeypatch):
    sent = []
    monkeypatch.setattr(slack, "_slack", lambda url, data=None: sent.append(json.loads(data)) or b'{"ok": true}')

    slack._reply({"channel": CHANNEL, "ts": "2.2", "thread_ts": "1.1"}, "hello")

    assert sent[0]["thread_ts"] == "1.1"


@pytest.mark.parametrize("rest", ["000123", "25,000, 000123", "Transfer, 000123", "₦25000, Transfer, 000123"])
def test_only_the_code_and_receipt_number_are_needed(client, db_session, slack_app, rest):
    _payment(client, db_session)

    _post(client, f"{_code(client, db_session)}, {rest}")

    assert _rows(client)[0]["receipt_number"] == "000123"
    assert slack_app == ["✅ Receipt 000123 saved for Ada Obi, ₦25,000 on 10 Sep 2026. Payment complete."]


def test_an_amount_is_not_taken_for_a_receipt_number(client, db_session, slack_app):
    _payment(client, db_session)

    _post(client, f"{_code(client, db_session)}, 25000")

    assert _rows(client)[0]["receipt_number"] is None
    assert slack_app[0].startswith("❓ 25000 looks like the amount")


def test_two_waiting_payments_ask_for_the_amount(client, db_session, slack_app):
    _payment(client, db_session)
    code = _code(client, db_session)
    _second_payment(client, db_session, amount=10000.0)

    _post(client, f"{code}, 000123")
    assert "add the amount" in slack_app[0]
    assert [r["receipt_number"] for r in _rows(client)] == [None, None]

    _post(client, f"{code}, 10000, 000123", "Ev2")
    assert [r["receipt_number"] for r in _rows(client) if r["amount"] == 10000] == ["000123"]


def _second_payment(client, db_session, amount):
    (row,) = _rows(client)
    (enrolled,) = client.get("/students/enrollments", params={"term_id": db_session.query(Term).one().id}).json()
    tx = _income(db_session, amount=amount, description="More fees")
    resp = client.post(f"/students/{row['student_id']}/payments", json={
        "enrollment_id": enrolled["enrollment_id"], "transaction_id": tx.id, "payment_type": "school_fee"})
    assert resp.status_code == 201, resp.text


@pytest.mark.parametrize("amount", ["N25000", "NGN25000", "25k", "25000naira"])
def test_an_amount_written_with_letters_is_not_a_receipt_number(client, db_session, slack_app, amount):
    _payment(client, db_session)

    _post(client, f"{_code(client, db_session)}, {amount}")

    assert _rows(client)[0]["receipt_number"] is None
    assert "looks like the amount" in slack_app[0]
