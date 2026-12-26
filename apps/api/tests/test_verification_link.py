"""The emailed activation link, including the optional pass through a protected preview host."""
import pytest

from models import User
from routers import auth


@pytest.mark.parametrize("share_key, suffix", [(None, ""), ("", ""), ("k3y", "&_vercel_share=k3y")])
def test_activation_link_carries_the_preview_pass_only_when_configured(monkeypatch, share_key, suffix):
    sent = []
    monkeypatch.setattr(auth, "send_email_verification_email", lambda to, link: sent.append(link))
    monkeypatch.setenv("FRONTEND_URL", "https://staging.example/")
    monkeypatch.delenv("VERCEL_SHARE_KEY", raising=False)
    if share_key is not None:
        monkeypatch.setenv("VERCEL_SHARE_KEY", share_key)

    auth._send_email_verification(User(email="a@example.com"), "tok")

    assert sent == [f"https://staging.example/verify-email?token=tok{suffix}"]
