"""Receipts posted in the school's Slack channel. The caption names the payment:
`student code, receipt number`, with the amount between them when more than one
payment is waiting. A post only attaches a receipt to money already recorded; it
never creates money or marks it verified.

Settings: SLACK_SIGNING_SECRET, SLACK_BOT_TOKEN, SLACK_CHANNEL_ID,
SLACK_ADMIN_USER_IDS and, for a school other than the first, SLACK_SCHOOL_ID."""
import hashlib
import hmac
import io
import json
import logging
import os
import re
import time
import urllib.request
from collections import OrderedDict
from urllib.parse import urlsplit

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import or_

from database import SessionLocal
from models import Enrollment, StudentPayment, Transaction
from routers.payment_checklist import MAX_RECEIPT_BYTES, attach_receipt
from utils.hand_recorded import is_bank_confirmed
from utils.student_codes import resolve_code

router = APIRouter(prefix="/slack", tags=["slack"])
logger = logging.getLogger(__name__)

# code, [amount,] [how paid,] receipt number. "How paid" is accepted from the older form and not kept.
_CAPTION = re.compile(
    r"^\s*(MLS/[^,\s]+)\s*,(?:\s*₦?\s*(\d[\d,]*(?:\.\d+)?)\s*,)?(?:\s*[A-Za-z ]+?\s*,)?"
    r"\s*((?=[\w-]*\d)[\w-]{1,30})\s*$",
    re.IGNORECASE,
)
_MONEY = re.compile(r"(?:ngn|n)?(\d+)(k?)(?:naira)?", re.IGNORECASE)  # 25000, N25000, 25k
MAX_EVENT_BYTES = 1024 * 1024
_HELP = "❓ Write the caption as: student code, receipt number\nExample: MLS/OBI/26-103, 000123"
_seen: "OrderedDict[str, None]" = OrderedDict()  # Slack repeats a delivery it thinks was missed


@router.post("/events")
async def events(request: Request, background: BackgroundTasks):
    secret = os.getenv("SLACK_SIGNING_SECRET")
    if not secret:
        raise HTTPException(503, "Slack is not set up")
    raw = b""
    async for chunk in request.stream():  # anyone can call this, so stop reading early
        raw += chunk
        if len(raw) > MAX_EVENT_BYTES:
            raise HTTPException(413, "Too large")
    stamp = request.headers.get("X-Slack-Request-Timestamp", "")
    expected = "v0=" + hmac.new(secret.encode(), b"v0:" + stamp.encode() + b":" + raw, hashlib.sha256).hexdigest()
    fresh = stamp.isascii() and stamp.isdigit() and abs(time.time() - int(stamp)) <= 300
    given = request.headers.get("X-Slack-Signature", "")
    if not fresh or not hmac.compare_digest(expected.encode(), given.encode()):
        raise HTTPException(401, "Not from Slack")

    body = json.loads(raw)
    if body.get("type") == "url_verification":
        return {"challenge": body.get("challenge")}

    event, event_id = body.get("event") or {}, body.get("event_id", "")
    wanted = (
        event.get("type") == "message" and event.get("files") and not event.get("bot_id")
        and event.get("channel") == os.getenv("SLACK_CHANNEL_ID")
    )
    if wanted and event_id not in _seen:
        _seen[event_id] = None
        while len(_seen) > 500:
            _seen.popitem(last=False)
        background.add_task(_handle, event)  # Slack wants an answer within 3 seconds
    return {}


def _handle(event: dict) -> None:
    try:
        answer = _record(event)
    except HTTPException as error:
        answer = f"❌ {error.detail}. Nothing saved."
    except ValueError as error:
        answer = f"❌ {error}. Nothing saved."
    except Exception:
        logger.exception("Slack receipt failed")
        answer = "❌ Something went wrong. Upload it on the Payment Checklist instead."
    if answer:
        _reply(event, answer)


def _as_amount(text: str) -> float | None:
    money = _MONEY.fullmatch(text)
    return float(money.group(1)) * (1000 if money.group(2) else 1) if money else None


def _record(event: dict) -> str | None:
    admins = {u.strip() for u in os.getenv("SLACK_ADMIN_USER_IDS", "").split(",") if u.strip()}
    if event.get("user") not in admins:
        return "❌ Only the school admins can upload receipts here."
    caption = _CAPTION.match(event.get("text") or "")
    if not caption or len(event["files"]) != 1:
        return _HELP
    code, number = caption.group(1).upper(), caption.group(3)
    amount = float(caption.group(2).replace(",", "")) if caption.group(2) else None

    with SessionLocal() as db:
        db.info["school_id"] = int(os.getenv("SLACK_SCHOOL_ID", "1"))
        enrollment, family_id = resolve_code(db, code)
        if not enrollment:
            return f"❌ No student has the code {code}. Nothing saved."
        theirs = Enrollment.student_id == enrollment.student_id
        if family_id:
            theirs = or_(theirs, StudentPayment.family_id == family_id)
        query = (
            db.query(StudentPayment, Transaction.amount)
            .join(Enrollment, Enrollment.id == StudentPayment.enrollment_id)
            .join(Transaction, Transaction.id == StudentPayment.transaction_id)
            .filter(theirs)
        )
        if amount is not None:
            query = query.filter(Transaction.amount.between(amount - 0.01, amount + 0.01))
        payments = query.all()
        if any(p.receipt_number == number for p, _ in payments):
            return None  # already saved: a repeat delivery or a re-post
        # "code, 25000" is a forgotten receipt number far more often than receipt number 25000
        if amount is None and any(_as_amount(number) == paid for _, paid in payments):
            return f"❓ {number} looks like the amount. Add the receipt number after it. Nothing saved."
        waiting = [p for p, _ in payments if not p.receipt_number]
        if not waiting:
            of = f" of ₦{amount:,.0f}" if amount is not None else ""
            return f"❌ No payment{of} is waiting for a receipt for {code}. Nothing saved."
        if len(waiting) > 1:
            if amount is None:
                return "❓ More than one payment is waiting, so add the amount: student code, amount, receipt number."
            return "❓ More than one payment has that amount. Upload it on the Payment Checklist and pick the right one."

        attach_receipt(db, waiting[0], number, _fit(_download(event["files"][0].get("url_private_download", ""))))
        # name what it went to: without an amount in the caption, this is how a wrong match gets noticed
        money = db.get(Transaction, waiting[0].transaction_id)
        saved = (f"Receipt {number} saved for {waiting[0].enrollment.student.name}, "
                 f"₦{money.amount:,.0f} on {money.date:%-d %b %Y}")
        if is_bank_confirmed(db, waiting[0].transaction_id):
            return f"✅ {saved}. Payment complete."
        return f"🕓 {saved}, waiting for bank verification."


def _fit(content: bytes) -> bytes:
    """The photo as a JPEG within the receipt size limit."""
    try:
        image = ImageOps.exif_transpose(Image.open(io.BytesIO(content), formats=("JPEG", "PNG")))
    except (UnidentifiedImageError, Image.DecompressionBombError) as error:
        raise ValueError("Post a JPG or PNG photo of the receipt") from error
    image = image.convert("RGB")
    for side, quality in ((1600, 80), (1280, 70), (1000, 60)):
        image.thumbnail((side, side))
        out = io.BytesIO()
        image.save(out, "JPEG", quality=quality)
        if out.tell() <= MAX_RECEIPT_BYTES:
            return out.getvalue()
    raise ValueError("That photo is too large")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # a redirect would carry the token elsewhere
        return None


def _slack(url: str, data: bytes | None = None) -> bytes:
    request = urllib.request.Request(url, data=data, headers={
        "Authorization": f"Bearer {os.getenv('SLACK_BOT_TOKEN', '')}",
        "Content-Type": "application/json; charset=utf-8",
    })
    with urllib.request.build_opener(_NoRedirect).open(request, timeout=20) as response:
        return response.read(20 * 1024 * 1024)


def _download(url: str) -> bytes:
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.netloc != "files.slack.com":
        raise ValueError("That file is not stored in Slack")
    return _slack(url)


def _reply(event: dict, text: str) -> None:
    try:
        result = json.loads(_slack("https://slack.com/api/chat.postMessage", json.dumps(
            {"channel": event["channel"], "thread_ts": event.get("thread_ts") or event.get("ts"), "text": text}).encode()))
        if not result.get("ok"):
            logger.error("Slack reply refused: %s", result.get("error"))
    except Exception:
        logger.exception("Slack reply failed")
