"""메일 발송. SMTP 설정이 없으면 실제로 보내지 않고 로그와 OUTBOX에 남긴다.

요청을 붙잡지 않도록 FastAPI BackgroundTasks 로 호출한다. 발송 실패는 로그만 남긴다
(알림 메일이 안 갔다고 고객의 승인·서명이 실패하면 안 된다).
"""
import logging
import smtplib
from email.message import EmailMessage

from . import config

log = logging.getLogger("lancer.mail")
OUTBOX: list[dict[str, str]] = []  # SMTP 미설정 시 보낸 것으로 친 메일 (테스트에서 확인)


def send(to: str, subject: str, body: str) -> None:
    if not to:
        return
    if not config.SMTP_HOST:
        OUTBOX.append({"to": to, "subject": subject, "body": body})
        del OUTBOX[:-100]  # 오래된 것은 버린다
        log.warning("SMTP_HOST 미설정 — 메일을 보내지 않음\nTo: %s\nSubject: %s\n\n%s", to, subject, body)
        return
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = config.MAIL_FROM, to, subject
    msg.set_content(body)
    try:
        cls = smtplib.SMTP_SSL if config.SMTP_TLS == "ssl" else smtplib.SMTP
        with cls(config.SMTP_HOST, config.SMTP_PORT, timeout=15) as s:
            if config.SMTP_TLS == "starttls":
                s.starttls()
            if config.SMTP_USER:
                s.login(config.SMTP_USER, config.SMTP_PASSWORD)
            s.send_message(msg)
    except Exception:  # noqa: BLE001 — 알림 실패가 요청을 깨뜨리지 않게
        log.exception("메일 발송 실패: %s / %s", to, subject)
