"""HTML layout for notification e-mails, in the portal's colours.

Mail apps ignore stylesheets, SVG and web fonts, so this uses tables and inline styles only.
The plain-text body is still sent alongside for apps that do not show HTML.
"""
from html import escape

INK, COBALT, PAPER, MUTED, LINE, HI = "#101535", "#2f45ff", "#f2f4fa", "#566086", "#d6dbee", "#ffe14d"
MINT, MINT_BG, CORAL, CORAL_BG, INFO_BG, AMBER_BG = "#0f8f66", "#dff5ec", "#b3262f", "#fde6e7", "#e6eaff", "#fff6c9"
FONT = "'Instrument Sans',-apple-system,'Segoe UI',Arial,sans-serif"

# event -> (label, text colour, background)
LABELS = {
    "application_submitted": ("APPLICATION", COBALT, INFO_BG),
    "application_status_changed": ("STATUS UPDATE", COBALT, INFO_BG),
    "interview_scheduled": ("INTERVIEW", INK, AMBER_BG),
    "employer_approval_changed": ("COMPANY ACCOUNT", COBALT, INFO_BG),
    "internship_posted": ("LISTING LIVE", MINT, MINT_BG),
    "internship_status_changed": ("LISTING UPDATE", INK, AMBER_BG),
    "user_active_changed": ("ACCOUNT", COBALT, INFO_BG),
}


def _label(event, body):
    text = body.lower()
    if "is now: offer" in text or "accepted the offer" in text:
        return "GOOD NEWS", MINT, MINT_BG
    if "not selected" in text or "not approved" in text or "deactivated" in text or "withdrew" in text:
        return "UPDATE", CORAL, CORAL_BG
    return LABELS.get(event, ("UPDATE", COBALT, INFO_BG))


def _logo():
    bars = "".join(
        f'<div style="height:3px;width:{width}px;background:{HI};border-radius:3px;margin:{top}px 0 0 0;'
        f'font-size:0;line-height:0">&nbsp;</div>'
        for width, top in ((18, 0), (13, 4), (8, 4)))
    return (f'<table role="presentation" cellpadding="0" cellspacing="0"><tr>'
            f'<td width="34" height="34" bgcolor="{COBALT}" style="border-radius:8px;padding-left:8px;'
            f'vertical-align:middle">{bars}</td>'
            f'<td style="padding-left:10px;font:800 24px {FONT};color:#ffffff;letter-spacing:-1px">ladder</td>'
            f'</tr></table>')


def render(event, subject, body, name="", url=""):
    """Return the HTML version of one e-mail. Every piece of user-typed text is escaped."""
    heading, _, topic = subject.partition(": ")
    label, colour, tint = _label(event, body)

    greeting = f"Hi {escape(name.split()[0])}," if name.strip() else "Hi,"
    paragraphs = "".join(
        f'<p style="margin:0 0 14px;font:400 16px/1.6 {FONT};color:{INK}">{escape(part).replace(chr(10), "<br>")}</p>'
        for part in body.split("\n\n"))

    card = ""
    if topic:
        card = (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin:0 0 22px">'
                f'<tr><td style="border:2px solid {INK};border-left:8px solid {COBALT};border-radius:12px;'
                f'padding:14px 18px;font:700 19px/1.35 {FONT};color:{INK}">{escape(topic)}</td></tr></table>')

    button = ""
    if url:
        button = (f'<table role="presentation" cellpadding="0" cellspacing="0" style="margin:10px 0 6px"><tr>'
                  f'<td bgcolor="{COBALT}" style="border-radius:10px">'
                  f'<a href="{escape(url)}" style="display:inline-block;padding:13px 26px;font:700 15px {FONT};'
                  f'color:#ffffff;text-decoration:none">Open Ladder &rarr;</a></td></tr></table>')

    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(subject)}</title></head>
<body style="margin:0;padding:0;background:{PAPER}">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" bgcolor="{PAPER}">
<tr><td align="center" style="padding:28px 14px">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:560px">
    <tr><td bgcolor="{INK}" style="border-radius:16px 16px 0 0;padding:22px 28px">{_logo()}</td></tr>
    <tr><td height="6" bgcolor="{HI}" style="font-size:0;line-height:0">&nbsp;</td></tr>
    <tr><td bgcolor="#ffffff" style="padding:30px 28px 26px;border:1px solid {LINE};border-top:0;border-radius:0 0 16px 16px">
      <span style="display:inline-block;padding:5px 11px;border-radius:999px;background:{tint};font:700 11px {FONT};letter-spacing:1px;color:{colour}">{label}</span>
      <h1 style="margin:14px 0 16px;font:800 28px/1.2 {FONT};letter-spacing:-0.5px;color:{INK}">{escape(heading)}</h1>
      {card}
      <p style="margin:0 0 14px;font:600 16px/1.6 {FONT};color:{INK}">{greeting}</p>
      {paragraphs}
      {button}
    </td></tr>
    <tr><td align="center" style="padding:18px 20px;font:400 12px/1.6 {FONT};color:{MUTED}">
      Ladder &middot; Student career &amp; internship portal<br>
      You get this e-mail because you have a Ladder account.
    </td></tr>
  </table>
</td></tr></table>
</body></html>"""
