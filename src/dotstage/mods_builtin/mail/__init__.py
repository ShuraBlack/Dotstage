"""Unread mails of an IMAP mailbox (SSL). Only counts via STATUS; mail content is never fetched.

Data: unread, color (accent while there is unread mail) and, with preview on, from and subject of
the newest unread mail (read with a header-only BODY.PEEK, so it stays unread).
"""

from __future__ import annotations

import asyncio
import email
import imaplib
import re
from email.header import decode_header, make_header
from email.utils import parseaddr
from typing import Any, ClassVar

from pydantic import Field, SecretStr

COLORS = {True: "#ffb224", False: "#5a616c"}


def decode(value: str | None) -> str:
    """RFC 2047 header ('=?utf-8?q?Gr=C3=BC=C3=9Fe?=') -> 'Grüße'."""
    try:
        return " ".join(str(make_header(decode_header(value or ""))).split())
    except (LookupError, UnicodeDecodeError, ValueError):  # unknown charset, broken encoding
        return " ".join((value or "").split())


def preview(raw: bytes) -> tuple[str, str]:
    """From/Subject header block -> (sender name or address, subject)."""
    msg = email.message_from_bytes(raw)
    name, addr = parseaddr(str(msg["From"] or ""))  # split first: a decoded "Miller, Anna" has a comma
    return decode(name) or addr, decode(msg["Subject"])


def check(host: str, port: int, user: str, password: str, folder: str, with_preview: bool) -> dict[str, Any]:
    """Blocking: unread count (and newest unread sender/subject) of one folder."""
    # shortcut: folder names are sent as quoted ASCII; non-ASCII names need modified UTF-7 (RFC 3501)
    box = f'"{folder}"'
    with imaplib.IMAP4_SSL(host, port, timeout=20) as conn:
        conn.login(user, password)
        _, data = conn.status(box, "(UNSEEN)")
        m = re.search(rb"UNSEEN (\d+)", b" ".join(d for d in data if isinstance(d, bytes)))
        if not m:  # "NO": there is no such folder
            raise ValueError(f"cannot read the folder {folder!r}, does it exist?")
        unread = int(m.group(1))
        sender = subject = ""
        if with_preview and unread:
            conn.select(box, readonly=True)
            _, ids = conn.search(None, "UNSEEN")
            ids = (ids[0] or b"").split()
            if ids:
                _, parts = conn.fetch(ids[-1], "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT)])")
                raw = next((p[1] for p in parts if isinstance(p, tuple)), b"")
                sender, subject = preview(raw)
    return {"unread": unread, "color": COLORS[unread > 0], "from": sender, "subject": subject}


def setup(api) -> None:
    @api.register_service("mail")
    class MailService(api.Service):
        """Unread mails of an IMAP folder: unread, color, from, subject (preview only)."""

        help: ClassVar = {
            "en": 'Counts the **unread mails** of an IMAP mailbox (SSL, usually port 993). Dotstage only '
              'asks for the number; it never downloads your mails.\n\n'
              '- **Gmail:** `imap.gmail.com`, an [app password](https://myaccount.google.com/apppasswords) '
              'as password.\n- **Outlook.com / Microsoft 365** no longer allow passwords for IMAP '
              '(OAuth only), so they do not work here.\n- **GMX / Web.de:** `imap.gmx.net` / '
              '`imap.web.de`, enable IMAP in the web mailer first.\n- **Preview:** also shows sender '
              'and subject of the newest unread mail (only those two header lines are read; the mail '
              'stays unread). Anyone in the room can read them.\n\nValues: `{mail.unread}`, '
              '`{mail.color}`, `{mail.from}`, `{mail.subject}`. Template: **Mail**.',
            "de": 'Zählt die **ungelesenen Mails** eines IMAP-Postfachs (SSL, meist Port 993). Dotstage '
              'fragt nur die Anzahl ab und lädt nie deine Mails herunter.\n\n'
              '- **Gmail:** `imap.gmail.com`, als Passwort ein '
              '[App-Passwort](https://myaccount.google.com/apppasswords).\n- **Outlook.com / '
              'Microsoft 365** erlauben für IMAP keine Passwörter mehr (nur OAuth) und gehen hier '
              'deshalb nicht.\n- **GMX / Web.de:** `imap.gmx.net` / `imap.web.de`, IMAP vorher im '
              'Webmailer einschalten.\n- **Vorschau:** zeigt auch Absender und Betreff der neuesten '
              'ungelesenen Mail (nur diese zwei Kopfzeilen werden gelesen, die Mail bleibt '
              'ungelesen). Jeder im Raum kann sie lesen.\n\nWerte: `{mail.unread}`, `{mail.color}`, '
              '`{mail.from}`, `{mail.subject}`. Vorlage: **Mail**.',
        }

        host: str = Field("", pattern=r"^[A-Za-z0-9.-]*$", description="IMAP server, e.g. imap.gmail.com")
        port: int = Field(993, ge=1, le=65535)
        user: str = ""
        password: SecretStr = SecretStr("")
        # goes into an IMAP command: no quotes, backslashes or line breaks
        folder: str = Field("INBOX", pattern=r'^[^"\\\r\n]+$')
        preview: bool = Field(False, description="also show sender and subject of the newest unread mail")
        interval: float = Field(120, ge=30)

        async def fetch(self) -> dict[str, Any]:
            if not self.host:
                raise ValueError("no IMAP server set")
            return await asyncio.to_thread(check, self.host, self.port, self.user,
                                           self.password.get_secret_value(), self.folder, self.preview)
