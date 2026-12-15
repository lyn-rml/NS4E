"""Send the login code by e-mail.

In development the SMTP server is Mailpit (localhost:1025): it accepts every message
and shows it at http://localhost:8025, nothing leaves the machine.

The sender is a FastAPI dependency (get_mailer), so tests replace it with a fake
that just remembers the codes.
"""

import logging
import smtplib
from email.message import EmailMessage
from typing import Protocol

from app.config import get_settings

logger = logging.getLogger(__name__)


class MailDeliveryError(Exception):
    """The mail server could not be reached or refused the message."""


class Mailer(Protocol):
    """Anything that can send a login code (the real SMTP sender, or a test fake)."""

    def send_login_code(self, to_email: str, code: str) -> None: ...


class SmtpMailer:
    """Sends real e-mails through the SMTP server named in .env."""

    def send_login_code(self, to_email: str, code: str) -> None:
        """Send the 6-digit code. Raises MailDeliveryError if the server fails."""
        settings = get_settings()
        message = EmailMessage()
        # Subject as in mockup 3: "NS4E · Votre code de connexion : 482719".
        message["Subject"] = f"NS4E · Votre code de connexion : {code}"
        message["From"] = settings.mail_from
        message["To"] = to_email
        message.set_content(
            f"Votre code de vérification NS4E : {code}\n\n"
            f"Il expire dans {settings.login_code_minutes} minutes.\n"
            "Si vous n'avez pas demandé ce code, ignorez ce message."
        )
        try:
            # timeout: a dead mail server must not block the request forever.
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=5) as smtp:
                smtp.send_message(message)
        except (OSError, smtplib.SMTPException) as error:
            logger.exception("Could not send the login code to the SMTP server")
            raise MailDeliveryError(str(error)) from error


def get_mailer() -> Mailer:
    """FastAPI dependency returning the mail sender."""
    return SmtpMailer()
