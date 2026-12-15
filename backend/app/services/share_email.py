"""The e-mail Training & Placement sends an employer with students' resumes attached.

Same branded, table-based layout as the portal's other e-mails (inline styles render reliably in Gmail, Outlook and phone
mail apps) with the IICT logo travelling inside the message as a Content-ID image. It is written to be replied to: the
reply address is the TPO's own (set by the caller as Reply-To), so there is no "reply to" line in the body.
"""
import re
from html import escape

from app.services.email_templates import LOGO_CID

_BRAND = "#6d28d9"
_FONT = "Segoe UI,Helvetica,Arial,sans-serif"


def _paragraphs_html(message: str) -> str:
    blocks = [b.strip() for b in re.split(r"\n\s*\n", message.strip()) if b.strip()]
    return "\n".join(
        f'<p style="margin:0 0 14px;font-family:{_FONT};font-size:15px;line-height:1.65;color:#1f2937;">{escape(b).replace(chr(10), "<br>")}</p>'
        for b in blocks
    )


def _row(label: str, value: str) -> str:
    return (
        f'<tr><td style="padding:7px 0;width:128px;font-family:{_FONT};font-size:12px;font-weight:600;letter-spacing:0.04em;'
        f'text-transform:uppercase;color:#6b7280;vertical-align:top;">{escape(label)}</td>'
        f'<td style="padding:7px 0;font-family:{_FONT};font-size:14px;font-weight:600;color:#111827;">{escape(value)}</td></tr>'
    )


def candidate_share_email(
    *, message: str, job_title: str, employer_name: str | None, job_target: str, programme: str,
    resume_count: int, sender_name: str, logo_src: str | None = f"cid:{LOGO_CID}",
) -> tuple[str, str]:
    """(html, plain text). `message` is the covering text (AI-written or the TPO's own)."""
    position = f"{job_title} · {employer_name}" if employer_name else job_title
    resumes = f"{resume_count} resume{'s' if resume_count != 1 else ''} attached (PDF)"
    rows = "".join([_row("Position", position), _row("Job target", job_target), _row("Programme", programme), _row("Resumes", resumes)])

    logo = (
        f'<img src="{logo_src}" width="168" alt="IICT" style="display:block;border:0;outline:none;height:auto;">'
        if logo_src else f'<div style="font-family:{_FONT};font-size:26px;font-weight:700;color:{_BRAND};">IICT</div>'
    )
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Candidate profiles from IICT</title>
</head>
<body style="margin:0;padding:0;background-color:#f3f4f8;">
<div style="display:none;max-height:0;overflow:hidden;opacity:0;color:#f3f4f8;">{escape(resumes)} for {escape(job_title)} - IICT Training &amp; Placement</div>
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="background-color:#f3f4f8;">
  <tr><td align="center" style="padding:30px 12px;">
    <table role="presentation" width="600" cellspacing="0" cellpadding="0" border="0" style="width:100%;max-width:600px;background-color:#ffffff;border-radius:12px;border:1px solid #e5e7eb;">
      <tr><td style="padding:26px 36px 20px;border-bottom:4px solid {_BRAND};border-radius:12px 12px 0 0;">{logo}</td></tr>
      <tr><td style="padding:30px 36px 6px;">
        <div style="font-family:{_FONT};font-size:12px;font-weight:700;letter-spacing:0.08em;text-transform:uppercase;color:{_BRAND};margin-bottom:6px;">Candidate profiles</div>
        <h1 style="margin:0 0 22px;font-family:{_FONT};font-size:22px;line-height:1.3;color:#111827;">From the Training &amp; Placement team, IICT</h1>
        {_paragraphs_html(message)}
      </td></tr>
      <tr><td style="padding:6px 36px 8px;">
        <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="background-color:#f7f5fd;border:1px solid #e7defa;border-radius:10px;">
          <tr><td style="padding:12px 20px;"><table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0">{rows}</table></td></tr>
        </table>
      </td></tr>
      <tr><td style="padding:22px 36px 30px;font-family:{_FONT};font-size:15px;line-height:1.6;color:#1f2937;">
        Regards,<br>
        <strong style="color:#111827;">{escape(sender_name)}</strong><br>
        <span style="color:#4b5563;">Training &amp; Placement</span>
      </td></tr>
      <tr><td style="padding:16px 36px 22px;border-top:1px solid #eef0f4;font-family:{_FONT};font-size:12px;line-height:1.6;color:#6b7280;">
        Indian Institute of Creative Technologies (IICT)<br>
        The resumes are attached to this e-mail as PDF files. You can reply directly to this message.
      </td></tr>
    </table>
  </td></tr>
</table>
</body>
</html>"""

    text = (
        f"{message.strip()}\n\n"
        f"Position: {position}\nJob target: {job_target}\nProgramme: {programme}\nResumes: {resumes}\n\n"
        f"Regards,\n{sender_name}\nTraining & Placement\nIndian Institute of Creative Technologies (IICT)"
    )
    return html, text
