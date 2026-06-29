"""Email the daily briefing via Gmail SMTP (App Password).

Renders the briefing markdown to lightweight, email-safe HTML (no external CSS,
inline styles only) and sends a multipart text+HTML message. Uses STARTTLS on
smtp.gmail.com:587. The markdown converter is intentionally minimal and
dependency-free — it handles the subset the analyst actually emits (headings,
bold/italic/code, bullet/numbered lists, hr, paragraphs).
"""
from __future__ import annotations

import html
import re
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

_SMTP_HOST = "smtp.gmail.com"
_SMTP_PORT = 587

# Severity → accent color for the emoji headings the prompt emits.
_STYLE = """
body{font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;
 color:#1a1a1a;line-height:1.5;max-width:720px;margin:0 auto;padding:16px}
h1{font-size:20px;border-bottom:2px solid #333;padding-bottom:6px}
h2{font-size:16px;margin-top:22px;background:#f4f4f6;padding:6px 10px;border-radius:6px}
h3{font-size:14px;margin-top:16px}
code{background:#f0f0f3;padding:1px 5px;border-radius:4px;font-size:90%}
ul,ol{margin:6px 0 6px 4px;padding-left:22px}
li{margin:3px 0}
hr{border:none;border-top:1px solid #ddd;margin:18px 0}
em{color:#666}
"""

_INLINE = [
    (re.compile(r"`([^`]+)`"), r"<code>\1</code>"),
    (re.compile(r"\*\*([^*]+)\*\*"), r"<strong>\1</strong>"),
    (re.compile(r"(?<!\*)\*([^*]+)\*(?!\*)"), r"<em>\1</em>"),
    (re.compile(r"\[([^\]]+)\]\((https?://[^)]+)\)"), r'<a href="\2">\1</a>'),
]


def _inline(text: str) -> str:
    text = html.escape(text)
    # un-escape the bits our patterns need to see, then apply formatting
    text = text.replace("&amp;", "&")
    for pat, repl in _INLINE:
        text = pat.sub(repl, text)
    return text


def markdown_to_html(md: str) -> str:
    """Convert the analyst's markdown subset to inline-styled HTML."""
    lines = md.splitlines()
    out: list[str] = []
    list_stack: list[str] = []  # 'ul' or 'ol'

    def close_lists():
        while list_stack:
            out.append(f"</{list_stack.pop()}>")

    for raw in lines:
        line = raw.rstrip()
        if not line.strip():
            close_lists()
            continue
        if re.match(r"^---+\s*$", line):
            close_lists()
            out.append("<hr>")
            continue
        m = re.match(r"^(#{1,4})\s+(.*)$", line)
        if m:
            close_lists()
            level = len(m.group(1))
            out.append(f"<h{level}>{_inline(m.group(2))}</h{level}>")
            continue
        m = re.match(r"^(\s*)([-*])\s+(.*)$", line)
        if m:
            if "ul" not in list_stack[-1:]:
                close_lists()
                list_stack.append("ul")
                out.append("<ul>")
            out.append(f"<li>{_inline(m.group(3))}</li>")
            continue
        m = re.match(r"^(\s*)(\d+)\.\s+(.*)$", line)
        if m:
            if "ol" not in list_stack[-1:]:
                close_lists()
                list_stack.append("ol")
                out.append("<ol>")
            out.append(f"<li>{_inline(m.group(3))}</li>")
            continue
        close_lists()
        out.append(f"<p>{_inline(line)}</p>")

    close_lists()
    body = "\n".join(out)
    return f"<!DOCTYPE html><html><head><meta charset='utf-8'>" \
           f"<style>{_STYLE}</style></head><body>{body}</body></html>"


def send_briefing(
    *,
    gmail_user: str,
    gmail_app_password: str,
    recipients: list[str],
    subject: str,
    markdown_body: str,
) -> dict:
    """Send the briefing as a text+HTML email. Returns a status dict."""
    if not (gmail_user and gmail_app_password and recipients):
        return {"sent": False, "error": "missing Gmail credentials or recipients"}

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = gmail_user
    msg["To"] = ", ".join(recipients)
    msg.attach(MIMEText(markdown_body, "plain", "utf-8"))
    msg.attach(MIMEText(markdown_to_html(markdown_body), "html", "utf-8"))

    try:
        with smtplib.SMTP(_SMTP_HOST, _SMTP_PORT, timeout=30) as server:
            server.starttls()
            server.login(gmail_user, gmail_app_password)
            server.sendmail(gmail_user, recipients, msg.as_string())
        return {"sent": True, "recipients": recipients}
    except Exception as exc:
        return {"sent": False, "error": str(exc)}
