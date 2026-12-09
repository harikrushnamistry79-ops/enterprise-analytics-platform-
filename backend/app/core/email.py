from __future__ import annotations

import asyncio
import logging
import smtplib
from email.message import EmailMessage

from app.core.config import settings

logger = logging.getLogger(__name__)


def _send_sync(
    to_emails: list[str],
    subject: str,
    body_text: str,
    body_html: str | None = None,
    attachment_name: str | None = None,
    attachment_bytes: bytes | None = None,
    attachment_maintype: str = "application",
    attachment_subtype: str = "octet-stream",
) -> bool:
    if not to_emails:
        return False

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = settings.SMTP_FROM_EMAIL
    msg["To"] = ", ".join(to_emails)
    msg.set_content(body_text)
    if body_html:
        msg.add_alternative(body_html, subtype="html")
    if attachment_name and attachment_bytes is not None:
        msg.add_attachment(
            attachment_bytes,
            maintype=attachment_maintype,
            subtype=attachment_subtype,
            filename=attachment_name,
        )

    with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=5) as server:
        if settings.SMTP_USE_TLS:
            server.starttls()
        if settings.SMTP_USER and settings.SMTP_PASSWORD:
            server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
        server.send_message(msg)
    return True


async def send_email(
    to_email: str,
    subject: str,
    body_text: str,
    body_html: str | None = None,
) -> bool:
    """Send transactional email via Mailpit/SMTP with graceful dev fallback."""
    if settings.APP_ENV == "test":
        logger.info("Test mode email suppressed -> to=%s subject=%s", to_email, subject)
        return False

    try:
        return await asyncio.to_thread(_send_sync, [to_email], subject, body_text, body_html)
    except Exception as exc:
        logger.warning("SMTP dispatch skipped (%s): %s", type(exc).__name__, exc)
        return False


def send_report_email_sync(
    to_emails: list[str],
    report_title: str,
    company_name: str,
    filename: str,
    file_bytes: bytes,
    is_pdf: bool,
) -> bool:
    """Send generated PDF/XLSX report attachment synchronously (used by Celery workers)."""
    if settings.APP_ENV == "test" or not to_emails:
        return False

    subtype = "pdf" if is_pdf else "vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    body = (
        f"Hello,\n\n"
        f"Attached is your automated executive report '{report_title}' for {company_name}.\n\n"
        f"— {settings.APP_NAME}"
    )
    try:
        return _send_sync(
            to_emails=to_emails,
            subject=f"[{company_name}] Automated Report: {report_title}",
            body_text=body,
            attachment_name=filename,
            attachment_bytes=file_bytes,
            attachment_maintype="application",
            attachment_subtype=subtype,
        )
    except Exception as exc:
        logger.warning("Report SMTP dispatch skipped (%s): %s", type(exc).__name__, exc)
        return False


async def send_verification_email(to_email: str, full_name: str, token: str) -> bool:
    verify_url = f"{settings.FRONTEND_URL}/login?verify_token={token}"
    text = (
        f"Hello {full_name},\n\n"
        f"Welcome to {settings.APP_NAME}.\n"
        f"Verify your email using this token or link:\n"
        f"Link: {verify_url}\nToken: {token}\n"
    )
    return await send_email(to_email, "Verify your DataPulse Enterprise email", text)


async def send_password_reset_email(to_email: str, full_name: str, token: str) -> bool:
    reset_url = f"{settings.FRONTEND_URL}/login?reset_token={token}"
    text = (
        f"Hello {full_name},\n\n"
        f"We received a password reset request for your account.\n"
        f"Reset link (valid for 30 minutes): {reset_url}\nToken: {token}\n"
    )
    return await send_email(to_email, "Reset your DataPulse Enterprise password", text)
