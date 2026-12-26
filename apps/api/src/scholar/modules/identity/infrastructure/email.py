"""Transactional email adapter for authentication messages."""

from __future__ import annotations

import smtplib
import ssl
from email.message import EmailMessage
from typing import Protocol

from scholar.core.config import Settings


class EmailProvider(Protocol):
    """Transactional email operations required by authentication."""

    def send_verification(self, *, recipient: str, link: str) -> None:
        """Send an email-verification link."""

    def send_password_reset(self, *, recipient: str, link: str) -> None:
        """Send a password-reset link."""


class SMTPEmailProvider:
    """Send authentication email through validated SMTP settings."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def send_verification(self, *, recipient: str, link: str) -> None:
        """Send an email-verification link."""
        self._send(
            recipient=recipient,
            subject="Verify your ScholarAI email",
            body=f"Verify your ScholarAI email by opening this link:\n{link}\n",
        )

    def send_password_reset(self, *, recipient: str, link: str) -> None:
        """Send a password-reset link."""
        self._send(
            recipient=recipient,
            subject="Reset your ScholarAI password",
            body=f"Reset your ScholarAI password by opening this link:\n{link}\n",
        )

    def _send(self, *, recipient: str, subject: str, body: str) -> None:
        message = EmailMessage()
        message["From"] = self._settings.email_from
        message["To"] = recipient
        message["Subject"] = subject
        message.set_content(body)

        context = ssl.create_default_context()
        with smtplib.SMTP(
            self._settings.smtp_host,
            self._settings.smtp_port,
            timeout=10,
        ) as smtp:
            if self._settings.smtp_use_tls:
                smtp.starttls(context=context)
            username = self._settings.smtp_username
            password = self._settings.smtp_password
            if username is not None and password is not None:
                smtp.login(
                    username.get_secret_value(),
                    password.get_secret_value(),
                )
            smtp.send_message(message)
