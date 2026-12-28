import asyncio
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from dotstage.app import App
from dotstage.mods_builtin import mail
from dotstage.mods_builtin.mail import decode, preview
from dotstage.services import SERVICE_TYPES


def test_decode_encoded_headers():
    assert decode("=?utf-8?q?Gr=C3=BC=C3=9Fe_aus_M=C3=BCnchen?=") == "Grüße aus München"
    assert decode("=?ISO-8859-1?B?SGFsbG8g3HN0ZXI=?=") == "Hallo Üster"
    assert decode("Re: =?utf-8?b?w4RwZmVs?= und\r\n Birnen") == "Re: Äpfel und Birnen"
    assert decode("=?x-unknown?q?abc?=") == "=?x-unknown?q?abc?="  # unknown charset: shown as is
    assert decode(None) == ""


def test_preview():
    raw = (b"From: =?utf-8?q?J=C3=BCrgen_M=C3=BCller?= <juergen@example.org>\r\n"
           b"Subject: =?utf-8?b?RmVyaWVuIPCfjLQ=?=\r\n\r\n")
    assert preview(raw) == ("Jürgen Müller", "Ferien 🌴")
    assert preview(b"From: shop@example.org\r\n\r\n") == ("shop@example.org", "")


class FakeIMAP:
    """Answers like imaplib.IMAP4_SSL; records the commands."""
    log: list = []

    def __init__(self, host, port, timeout=None):
        self.log.append(("connect", host, port))

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.log.append(("logout",))

    def login(self, user, password):
        self.log.append(("login", user, password))

    def status(self, box, items):
        self.log.append(("status", box, items))
        return "OK", [box.encode() + b" (UNSEEN %d)" % self.unseen]

    def select(self, box, readonly=False):
        self.log.append(("select", box, readonly))
        return "OK", [b"12"]

    def search(self, charset, criteria):
        return "OK", [b"3 7 12"]

    def fetch(self, num, parts):
        self.log.append(("fetch", num, parts))
        return "OK", [(b"12 (BODY[HEADER.FIELDS (FROM SUBJECT)] {60}",
                       b"From: Oma <oma@example.org>\r\nSubject: =?utf-8?q?Gr=C3=BC=C3=9Fe?=\r\n\r\n"), b")"]


@pytest.fixture
def imap(monkeypatch):
    FakeIMAP.log = []
    FakeIMAP.unseen = 3
    monkeypatch.setattr(mail.imaplib, "IMAP4_SSL", FakeIMAP)
    return FakeIMAP


@pytest.fixture
def app(tmp_path):
    app = App(tmp_path, backend="preview")
    assert app.mods.mods["mail"].loaded, app.mods.mods["mail"].error
    return app


def test_fetch_counts_only(app, imap):
    svc = SERVICE_TYPES["mail"](id="mail", host="imap.example.org", user="me", password="secret")
    assert asyncio.run(svc.fetch()) == {"unread": 3, "color": "#ffb224", "from": "", "subject": ""}
    assert imap.log == [("connect", "imap.example.org", 993), ("login", "me", "secret"),
                        ("status", '"INBOX"', "(UNSEEN)"), ("logout",)]
    assert "secret" not in svc.model_dump_json()


def test_fetch_preview(app, imap):
    svc = SERVICE_TYPES["mail"](id="mail", host="imap.example.org", folder="Work Mail", preview=True)
    assert asyncio.run(svc.fetch()) == {"unread": 3, "color": "#ffb224", "from": "Oma", "subject": "Grüße"}
    assert ("select", '"Work Mail"', True) in imap.log  # read-only: nothing gets marked as read
    assert ("fetch", b"12", "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT)])") in imap.log

    imap.log.clear()
    imap.unseen = 0
    assert asyncio.run(svc.fetch()) == {"unread": 0, "color": "#5a616c", "from": "", "subject": ""}
    assert not any(c[0] in ("select", "fetch") for c in imap.log)


def test_validation(app):
    with pytest.raises(ValueError, match="no IMAP server"):
        asyncio.run(SERVICE_TYPES["mail"](id="mail").fetch())
    for bad in ({"folder": 'IN"BOX'}, {"folder": "INBOX\r\nA1 DELETE x"}, {"folder": ""},
                {"host": "imap.example.org/x"}, {"port": 0}):
        with pytest.raises(ValidationError):
            SERVICE_TYPES["mail"](id="mail", **bad)


def test_templates_render(app):
    data = json.loads((Path(mail.__file__).parent / "demo.json").read_text(encoding="utf-8"))
    ctx = app.ctx
    ctx.data.update(data)
    for size in ((64, 32), (64, 64)):
        for lang in ("en", "de"):
            tpls = {k: v for k, v in app.templates_for(size, lang).items() if k.startswith("mail/")}
            assert set(tpls) == {"mail/mail"}
            scene = app.scenes.parse_dict(tpls["mail/mail"])
            scene.tick(0, ctx, size)
            assert scene._layer.convert("RGB").getpixel((5, 6)) == (0xff, 0xb2, 0x24)  # envelope in the accent


def test_a_missing_folder_is_an_error_not_zero(app, imap, monkeypatch):
    monkeypatch.setattr(imap, "status", lambda *_: ("NO", [b"Mailbox doesn't exist: Posteingang"]))
    with pytest.raises(ValueError, match="Posteingang"):
        asyncio.run(SERVICE_TYPES["mail"](id="mail", host="imap.example.org", folder="Posteingang").fetch())


def test_an_encoded_name_with_a_comma():
    raw = b"From: =?utf-8?Q?M=C3=BCller=2C_Anna?= <anna@example.org>\r\nSubject: x\r\n\r\n"
    assert preview(raw) == ("Müller, Anna", "x")
