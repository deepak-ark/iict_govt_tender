from html import escape


def portal_email_html(
    *,
    greeting_name: str,
    title: str,
    intro: str,
    action_url: str,
    action_label: str,
    logo_url: str,
    credentials: list[tuple[str, str]] | None = None,
    note: str | None = None,
) -> str:
    safe_greeting_name = escape(greeting_name)
    safe_title = escape(title)
    safe_intro = escape(intro)
    safe_action_url = escape(action_url, quote=True)
    safe_action_label = escape(action_label)
    safe_logo_url = escape(logo_url, quote=True)
    safe_note = escape(note) if note else ""

    credentials_html = ""
    if credentials:
        rows = "\n".join(
            f"<div><strong>{escape(label)}:</strong> {escape(value)}</div>"
            for label, value in credentials
        )
        credentials_html = f"""
                <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin:18px 0;background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;">
                  <tr>
                    <td style="padding:14px 16px;font-size:14px;line-height:1.7;">
                      {rows}
                    </td>
                  </tr>
                </table>"""

    note_html = ""
    if safe_note:
        note_html = f'<p style="margin:0;font-size:14px;line-height:1.6;color:#475569;text-align:center;">{safe_note}</p>'

    return f"""\
<!doctype html>
<html>
  <body style="margin:0;padding:0;background:#f4f7fb;font-family:Arial,Helvetica,sans-serif;color:#172b4d;">
    <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background:#f4f7fb;padding:28px 12px;">
      <tr>
        <td align="center">
          <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:560px;background:#ffffff;border:1px solid #e2e8f0;border-radius:12px;">
            <tr>
              <td style="padding:30px 28px 20px;text-align:center;background:#ffffff;">
                <img src="{safe_logo_url}" alt="IICT" width="220" style="display:block;width:220px;max-width:220px;height:auto;margin:0 auto;border:0;outline:none;text-decoration:none;">
              </td>
            </tr>
            <tr>
              <td style="padding:0 32px 28px;">
                <h1 style="margin:8px 0 14px;font-size:22px;line-height:1.3;color:#172b4d;text-align:center;">{safe_title}</h1>
                <p style="margin:0 0 14px;font-size:15px;line-height:1.6;">Hi {safe_greeting_name},</p>
                <p style="margin:0 0 18px;font-size:15px;line-height:1.6;">{safe_intro}</p>
                {credentials_html}
                <table role="presentation" cellspacing="0" cellpadding="0" align="center" style="margin:24px auto 20px;border-collapse:separate;">
                  <tr>
                    <td align="center" bgcolor="#5c26bc" style="background:#5c26bc;border-radius:8px;mso-padding-alt:13px 26px;">
                      <a href="{safe_action_url}" style="display:inline-block;padding:13px 26px;min-width:150px;color:#ffffff;text-decoration:none;font-size:15px;font-weight:700;line-height:1.2;text-align:center;border-radius:8px;">{safe_action_label}</a>
                    </td>
                  </tr>
                </table>
                {note_html}
              </td>
            </tr>
          </table>
        </td>
      </tr>
    </table>
  </body>
</html>"""

"""Branded HTML emails. Layout is table-based with inline styles - that is what Gmail, Outlook and phone mail apps
render reliably - and the logo travels inside the message (a Content-ID image) so it shows without the reader having
to "load remote images" and without the portal needing a public address."""
from html import escape
from pathlib import Path

LOGO_CID = "iict-logo"
_LOGO_PATH = Path(__file__).resolve().parent.parent / "templates" / "email" / "iict-logo.png"
_BRAND = "#6d28d9"


def logo_bytes() -> bytes | None:
    """The IICT logo as a PNG (email clients cannot show the SVG version)."""
    return _LOGO_PATH.read_bytes() if _LOGO_PATH.exists() else None


def _layout(*, preheader: str, title: str, inner_html: str, logo_src: str | None) -> str:
    logo = (
        f'<img src="{logo_src}" width="150" alt="IICT" style="display:block;margin:0 auto;border:0;outline:none;height:auto;">'
        if logo_src else
        f'<div style="font-size:26px;font-weight:700;color:{_BRAND};text-align:center;">IICT</div>'
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)}</title>
</head>
<body style="margin:0;padding:0;background-color:#f4f5f7;">
<div style="display:none;max-height:0;overflow:hidden;opacity:0;color:#f4f5f7;">{escape(preheader)}</div>
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="background-color:#f4f5f7;">
  <tr><td align="center" style="padding:28px 12px;">
    <table role="presentation" width="560" cellspacing="0" cellpadding="0" border="0" style="width:100%;max-width:560px;background-color:#ffffff;border-radius:10px;border:1px solid #e5e7eb;">
      <tr><td style="padding:28px 32px 18px;border-bottom:3px solid {_BRAND};border-radius:10px 10px 0 0;">{logo}</td></tr>
      <tr><td style="padding:30px 32px 8px;font-family:Segoe UI,Helvetica,Arial,sans-serif;color:#172b4d;font-size:15px;line-height:1.6;">
        {inner_html}
      </td></tr>
      <tr><td style="padding:18px 32px 28px;font-family:Segoe UI,Helvetica,Arial,sans-serif;font-size:12px;line-height:1.5;color:#6b778c;border-top:1px solid #eef0f3;">
        IICT Resume  Portal<br>
        This is an automated message, please do not reply to it.
      </td></tr>
    </table>
  </td></tr>
</table>
</body>
</html>"""


def reset_password_email(*, name: str, reset_url: str, minutes: int = 15, logo_src: str | None = f"cid:{LOGO_CID}") -> tuple[str, str]:
    """(html, plain text) for the Forgot Password email: logo, a big Reset Password button that carries the link, and
    the plain link underneath for mail apps that block buttons."""
    first = escape((name or "").strip().split(" ")[0] or "there")
    url = escape(reset_url, quote=True)
    inner = f"""
        <h1 style="margin:0 0 14px;font-size:22px;line-height:1.3;color:#172b4d;">Reset your password</h1>
        <p style="margin:0 0 14px;">Hi {first},</p>
        <p style="margin:0 0 22px;">We received a request to reset the password for your IICT Resume  Portal account. Click the button below to choose a new one.</p>
        <table role="presentation" cellspacing="0" cellpadding="0" border="0" align="center" style="margin:0 auto 24px;">
          <tr><td align="center" bgcolor="{_BRAND}" style="border-radius:6px;">
            <a href="{url}" target="_blank" style="display:inline-block;padding:14px 34px;font-family:Segoe UI,Helvetica,Arial,sans-serif;font-size:16px;font-weight:700;color:#ffffff;text-decoration:none;border-radius:6px;background-color:{_BRAND};border:1px solid {_BRAND};">Reset Password</a>
          </td></tr>
        </table>
        <p style="margin:0 0 6px;font-size:13px;color:#44546f;">This link is valid for <strong>{minutes} minutes</strong> and can be used once.</p>
        <p style="margin:0 0 18px;font-size:13px;color:#44546f;">If you didn't ask to reset your password, you can safely ignore this email - your password will stay the same.</p>
        
        
        <p style="margin:0;">Regards,<br>IICT </p>"""
    html = _layout(
        preheader=f"Reset your IICT portal password - the link is valid for {minutes} minutes.",
        title="Reset your password", inner_html=inner, logo_src=logo_src,
    )
    text = (
        f"Hi {(name or '').strip().split(' ')[0] or 'there'},\n\n"
        "We received a request to reset the password for your IICT Resume Portal.\n\n"
        f"Reset your password: {reset_url}\n\n"
        f"This link is valid for {minutes} minutes and can be used once. If you did not request this, you can safely "
        "ignore this email.\n\n- IICT "
    )
    return html, text


def resume_approved_email(
    *,
    student_name: str,
    student_code: str | None = None,
    program_name: str | None = None,
    batch_name: str | None = None,
    reviewer_name: str | None = None,
    review_date: str | None = None,
    remarks: str | None = None,
    attachment_filename: str | None = None,
    portal_url: str | None = None,
    logo_src: str | None = f"cid:{LOGO_CID}",
) -> tuple[str, str]:
    """Returns (html, plain_text) for the resume approval notification email with PDF attachment."""
    first = escape((student_name or "").strip().split(" ")[0] or "Student")
    name = escape(student_name)
    code = escape(student_code or "—")
    prog = escape(program_name or "—")
    batch = escape(batch_name or "—")
    reviewer = escape(reviewer_name or "Faculty Reviewer")
    safe_remarks = escape(remarks) if remarks else ""
    filename = escape(attachment_filename or "resume.pdf")
    url = escape(portal_url or "#", quote=True)

    remarks_html = ""
    if safe_remarks:
        remarks_html = f"""
        <div style="margin: 16px 0; padding: 12px 16px; background-color: #faf5ff; border-left: 4px solid {_BRAND}; border-radius: 4px;">
            <p style="margin: 0 0 4px; font-weight: 600; font-size: 13px; color: #581c87;">Faculty Remarks:</p>
            <p style="margin: 0; font-size: 14px; color: #374151; font-style: italic;">"{safe_remarks}"</p>
        </div>
        """

    inner = f"""
        <div style="text-align: center; margin-bottom: 18px;">
          <span style="display: inline-block; background-color: #ecfdf5; color: #047857; border: 1px solid #a7f3d0; font-size: 12px; font-weight: 700; padding: 5px 14px; border-radius: 9999px; text-transform: uppercase; letter-spacing: 0.5px;">
            &#10003; Resume Approved &amp; Verified
          </span>
        </div>

        <h1 style="margin: 0 0 12px; font-size: 22px; line-height: 1.3; color: #172b4d; text-align: center;">
          Congratulations, {first}!
        </h1>
        <p style="margin: 0 0 16px; text-align: center; color: #475569; font-size: 15px;">
          Your submitted profile and resume details have been reviewed and <strong>approved</strong> by faculty.
        </p>

        <!-- Summary Details Table -->
        <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin: 18px 0; background-color: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px;">
          <tr>
            <td style="padding: 14px 18px; font-size: 14px; line-height: 1.8; color: #334155;">
              <div><strong>Student Name:</strong> {name}</div>
              <div><strong>Student ID:</strong> {code}</div>
              <div><strong>Program:</strong> {prog}</div>
              <div><strong>Batch:</strong> {batch}</div>
              <div><strong>Approved By:</strong> {reviewer}</div>
              {f"<div><strong>Review Date:</strong> {escape(review_date)}</div>" if review_date else ""}
            </td>
          </tr>
        </table>

        {remarks_html}

        <!-- Attachment Announcement Box -->
        <div style="margin: 20px 0; padding: 14px 18px; background-color: #f0fdf4; border: 1px solid #bbf7d0; border-radius: 8px;">
          <table role="presentation" width="100%" cellspacing="0" cellpadding="0">
            <tr>
              <td style="font-size: 22px; width: 34px; vertical-align: top;">&#128206;</td>
              <td style="font-size: 14px; line-height: 1.5; color: #166534;">
                <strong>Attached Resume:</strong> <code style="background:#dcfce7;padding:2px 6px;border-radius:4px;">{filename}</code><br>
                <span>Your official ATS-friendly resume PDF has been auto-generated with verified status and is attached to this email. You may readily use it for campus placements, internship drives, and job applications.</span>
              </td>
            </tr>
          </table>
        </div>

        <table role="presentation" cellspacing="0" cellpadding="0" border="0" align="center" style="margin: 24px auto 16px;">
          <tr>
            <td align="center" bgcolor="{_BRAND}" style="border-radius: 6px;">
              <a href="{url}" target="_blank" style="display: inline-block; padding: 13px 32px; font-family: Segoe UI,Helvetica,Arial,sans-serif; font-size: 15px; font-weight: 700; color: #ffffff; text-decoration: none; border-radius: 6px; background-color: {_BRAND}; border: 1px solid {_BRAND};">
                View Profile in Portal
              </a>
            </td>
          </tr>
        </table>

        <p style="margin: 20px 0 0; font-size: 13px; color: #64748b; text-align: center;">
          Best wishes for your career ahead!<br>
          <strong>IICT Placement &amp; Academic Cell</strong>
        </p>
    """

    html = _layout(
        preheader=f"Resume Approved - Congratulations {student_name}, your official IICT resume is attached.",
        title="Resume Approved - IICT Portal",
        inner_html=inner,
        logo_src=logo_src,
    )

    remarks_text = f"\nFaculty Remarks:\n\"{remarks}\"\n" if remarks else ""
    text = (
        f"Hi {first},\n\n"
        "Congratulations! Your profile and resume details submitted on the IICT Resume Portal have been officially reviewed and APPROVED.\n\n"
        f"Student Name: {student_name}\n"
        f"Student ID: {student_code or '—'}\n"
        f"Program: {program_name or '—'}\n"
        f"Batch: {batch_name or '—'}\n"
        f"Reviewed By: {reviewer_name or 'Faculty Reviewer'}\n"
        f"{remarks_text}\n"
        f"Your auto-generated official ATS resume ({attachment_filename or 'resume.pdf'}) is attached to this email.\n\n"
        f"You can log in to view and download your resume anytime: {portal_url or ''}\n\n"
        "Best regards,\n"
        "IICT Placement & Academic Cell\n"
    )

    return html, text


def resume_rejected_resubmit_email(
    *,
    student_name: str,
    student_code: str | None = None,
    program_name: str | None = None,
    batch_name: str | None = None,
    reviewer_name: str | None = None,
    review_date: str | None = None,
    remarks: str | None = None,
    portal_url: str | None = None,
    logo_src: str | None = f"cid:{LOGO_CID}",
) -> tuple[str, str]:
    """Returns (html, plain_text) for the resume resubmission required email without attachment."""
    first = escape((student_name or "").strip().split(" ")[0] or "Student")
    name = escape(student_name)
    code = escape(student_code or "—")
    prog = escape(program_name or "—")
    batch = escape(batch_name or "—")
    reviewer = escape(reviewer_name or "Faculty Reviewer")
    safe_remarks = escape(remarks) if remarks else "Please review and correct your resume details."
    url = escape(portal_url or "#", quote=True)

    remarks_html = f"""
    <div style="margin: 18px 0; padding: 14px 18px; background-color: #fef2f2; border-left: 4px solid #dc2626; border-radius: 6px;">
        <p style="margin: 0 0 6px; font-weight: 700; font-size: 13px; color: #991b1b; text-transform: uppercase; letter-spacing: 0.5px;">
          Faculty Remarks &amp; Feedback:
        </p>
        <p style="margin: 0; font-size: 14px; color: #1f2937; line-height: 1.5; font-style: italic;">
          "{safe_remarks}"
        </p>
    </div>
    """

    inner = f"""
        <div style="text-align: center; margin-bottom: 18px;">
          <span style="display: inline-block; background-color: #fef2f2; color: #b91c1c; border: 1px solid #fecaca; font-size: 12px; font-weight: 700; padding: 5px 14px; border-radius: 9999px; text-transform: uppercase; letter-spacing: 0.5px;">
            &#9888; Action Required: Resume Revision &amp; Resubmission
          </span>
        </div>

        <h1 style="margin: 0 0 12px; font-size: 22px; line-height: 1.3; color: #172b4d; text-align: center;">
          Resume Review Update
        </h1>
        <p style="margin: 0 0 16px; text-align: center; color: #475569; font-size: 15px;">
          Hi {first}, your submitted resume details have been reviewed by faculty and <strong>corrections are required</strong> before approval can be granted.
        </p>

        <!-- Summary Details Table -->
        <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin: 18px 0; background-color: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px;">
          <tr>
            <td style="padding: 14px 18px; font-size: 14px; line-height: 1.8; color: #334155;">
              <div><strong>Student Name:</strong> {name}</div>
              <div><strong>Student ID:</strong> {code}</div>
              <div><strong>Program:</strong> {prog}</div>
              <div><strong>Batch:</strong> {batch}</div>
              <div><strong>Reviewed By:</strong> {reviewer}</div>
              {f"<div><strong>Review Date:</strong> {escape(review_date)}</div>" if review_date else ""}
              <div><strong>Status:</strong> <span style="color:#b91c1c;font-weight:700;">Revision / Resubmit Required</span></div>
            </td>
          </tr>
        </table>

        <!-- Faculty Remarks Callout -->
        {remarks_html}

        <!-- Information Box (Without Attachment) -->
        <div style="margin: 20px 0; padding: 14px 18px; background-color: #fffbeb; border: 1px solid #fde68a; border-radius: 8px;">
          <table role="presentation" width="100%" cellspacing="0" cellpadding="0">
            <tr>
              <td style="font-size: 22px; width: 34px; vertical-align: top;">&#9432;</td>
              <td style="font-size: 14px; line-height: 1.6; color: #92400e;">
                <strong>Next Steps to Resubmit Your Resume:</strong><br>
                <span>1. Log in to the IICT Resume Portal using the button below.<br>
                2. Update your profile sections (projects, education, skills, or summary) in accordance with the faculty feedback.<br>
                3. Go to the Student Declaration step, review your checklist, and click <strong>Submit for Faculty Approval</strong>.<br>
                <em style="color:#78350f;">Note: No attachment is included with this email as your resume requires corrections prior to official verification.</em></span>
              </td>
            </tr>
          </table>
        </div>

        <table role="presentation" cellspacing="0" cellpadding="0" border="0" align="center" style="margin: 24px auto 16px;">
          <tr>
            <td align="center" bgcolor="{_BRAND}" style="border-radius: 6px;">
              <a href="{url}" target="_blank" style="display: inline-block; padding: 13px 32px; font-family: Segoe UI,Helvetica,Arial,sans-serif; font-size: 15px; font-weight: 700; color: #ffffff; text-decoration: none; border-radius: 6px; background-color: {_BRAND}; border: 1px solid {_BRAND};">
                Log In &amp; Resubmit Resume
              </a>
            </td>
          </tr>
        </table>

        <p style="margin: 20px 0 0; font-size: 13px; color: #64748b; text-align: center;">
          Need assistance? Please contact your assigned faculty mentor or academic cell.<br>
          <strong>IICT Placement &amp; Academic Cell</strong>
        </p>
    """

    html = _layout(
        preheader=f"Action Required: Resume Resubmission - {student_name}, faculty feedback received.",
        title="Resume Review Update - IICT Portal",
        inner_html=inner,
        logo_src=logo_src,
    )

    remarks_text = f"\nFaculty Remarks / Feedback:\n\"{remarks}\"\n" if remarks else ""
    text = (
        f"Hi {first},\n\n"
        "Your submitted resume details on the IICT Resume Portal have been reviewed by faculty, and corrections are required before approval can be granted.\n\n"
        f"Student Name: {student_name}\n"
        f"Student ID: {student_code or '—'}\n"
        f"Program: {program_name or '—'}\n"
        f"Batch: {batch_name or '—'}\n"
        f"Reviewed By: {reviewer_name or 'Faculty Reviewer'}\n"
        f"Status: Revision / Resubmit Required\n"
        f"{remarks_text}\n"
        "Next Steps to Resubmit:\n"
        f"1. Log in to the IICT Placement & Resume Portal: {portal_url or ''}\n"
        "2. Update your profile sections based on the faculty remarks.\n"
        "3. Review the checklist and submit your updated resume for faculty approval.\n\n"
        "Note: No attachment is included in this email as your resume requires corrections prior to official verification.\n\n"
        "Best regards,\n"
        "IICT Placement & Academic Cell\n"
    )

    return html, text

