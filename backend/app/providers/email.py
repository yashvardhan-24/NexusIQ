import asyncio
import logging
import smtplib
from abc import ABC, abstractmethod
from dataclasses import dataclass
from email.message import EmailMessage

import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class SentEmailRecord:
    to_email: str
    subject: str
    text_body: str


_TEST_OUTBOX: list[SentEmailRecord] = []


def get_test_outbox() -> list[SentEmailRecord]:
    return _TEST_OUTBOX


def clear_test_outbox() -> None:
    _TEST_OUTBOX.clear()


class EmailProvider(ABC):
    """Abstract interface for transactional email delivery."""

    @abstractmethod
    async def send_email(
        self,
        *,
        to_email: str,
        subject: str,
        text_body: str,
        html_body: str | None = None,
    ) -> None:
        """Deliver a transactional email."""


class ConsoleEmailProvider(EmailProvider):
    """Safe development/test fallback email provider."""

    async def send_email(
        self,
        *,
        to_email: str,
        subject: str,
        text_body: str,
        html_body: str | None = None,
    ) -> None:
        _TEST_OUTBOX.append(SentEmailRecord(to_email=to_email, subject=subject, text_body=text_body))
        logger.info("Email queued (console provider) to=%s subject=%s", to_email, subject)


class SMTPEmailProvider(EmailProvider):
    """SMTP email provider supporting Gmail SMTP, Brevo SMTP, and local Mailpit."""

    def __init__(
        self,
        *,
        host: str,
        port: int,
        from_email: str,
        username: str = "",
        password: str = "",
        use_tls: bool = True,
    ) -> None:
        self.host = host
        self.port = port
        self.from_email = from_email
        self.username = username
        self.password = password
        self.use_tls = use_tls

    def _send_sync(self, msg: EmailMessage) -> None:
        with smtplib.SMTP(self.host, self.port, timeout=20) as client:
            if self.use_tls:
                client.starttls()
            if self.username and self.password:
                client.login(self.username, self.password)
            client.send_message(msg)

    async def send_email(
        self,
        *,
        to_email: str,
        subject: str,
        text_body: str,
        html_body: str | None = None,
    ) -> None:
        msg = EmailMessage()
        msg["From"] = self.from_email
        msg["To"] = to_email
        msg["Subject"] = subject
        msg.set_content(text_body)
        if html_body:
            msg.add_alternative(html_body, subtype="html")
        await asyncio.to_thread(self._send_sync, msg)


class ResendEmailProvider(EmailProvider):
    """Resend HTTP API transactional email adapter."""

    def __init__(self, *, api_key: str, from_email: str) -> None:
        self.api_key = api_key
        self.from_email = from_email

    async def send_email(
        self,
        *,
        to_email: str,
        subject: str,
        text_body: str,
        html_body: str | None = None,
    ) -> None:
        payload: dict[str, object] = {
            "from": self.from_email,
            "to": [to_email],
            "subject": subject,
            "text": text_body,
        }
        if html_body:
            payload["html"] = html_body
        async with httpx.AsyncClient(timeout=20.0) as client:
            res = await client.post(
                "https://api.resend.com/emails",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json=payload,
            )
            res.raise_for_status()


def get_email_provider() -> EmailProvider:
    settings = get_settings()
    if settings.email_provider == "resend" and settings.resend_api_key.strip():
        return ResendEmailProvider(
            api_key=settings.resend_api_key.strip(),
            from_email=settings.email_from,
        )
    if settings.email_provider == "smtp" and settings.smtp_host.strip():
        return SMTPEmailProvider(
            host=settings.smtp_host.strip(),
            port=settings.smtp_port,
            from_email=settings.email_from,
            username=settings.smtp_username.strip(),
            password=settings.smtp_password,
            use_tls=settings.smtp_use_tls,
        )
    return ConsoleEmailProvider()
