"""Email notification service using Gmail SMTP SSL."""

import html
import logging
import smtplib
import ssl
from dataclasses import dataclass
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import List, Optional

logger = logging.getLogger(__name__)

SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 465


@dataclass
class AlertItem:
    """Represents a film availability match to be notified."""
    tmdb_id: int
    title: str
    year: Optional[int]
    service: str
    letterboxd_link: Optional[str] = None
    tmdb_watch_link: Optional[str] = None
    logo_url: Optional[str] = None


def _group_alerts_by_film(items: List[AlertItem]) -> List[tuple[str, Optional[int], List[str]]]:
    """Group alert items by film, preserving order and deduplicating services."""
    grouped: dict[tuple[int, str, Optional[int]], List[str]] = {}
    for item in items:
        key = (item.tmdb_id, item.title, item.year)
        services = grouped.setdefault(key, [])
        if item.service not in services:
            services.append(item.service)
    return [(title, year, services) for (_, title, year), services in grouped.items()]


def generate_email_content(
    alerts: List[AlertItem],
    username: str,
    still_streaming: Optional[List[AlertItem]] = None,
) -> tuple[str, str]:
    """Generate both plain text and rich HTML email content for alerts."""
    still_streaming = still_streaming or []
    grouped_existing = _group_alerts_by_film(still_streaming)

    # Plain text version
    lines = [
        f"Letterboxd Watchlist Alert for @{username}",
        "=" * 40,
        f"New on Streaming ({len(alerts)}):\n",
    ]

    for item in alerts:
        year_str = f" ({item.year})" if item.year else ""
        link_str = f" | Letterboxd: {item.letterboxd_link}" if item.letterboxd_link else ""
        lines.append(f"• {item.title}{year_str} — {item.service}{link_str}")

    if grouped_existing:
        lines.append("")
        lines.append(f"Still on Streaming ({len(grouped_existing)}):")
        for title, year, services in grouped_existing:
            year_str = f" ({year})" if year else ""
            lines.append(f"• {title}{year_str} — {', '.join(services)}")

    lines.append("")
    lines.append("-" * 40)
    lines.append(f"Watchlist: https://letterboxd.com/{username}/watchlist/")
    text_content = "\n".join(lines)

    # HTML version - compact cards for new arrivals (Letterboxd link only)
    card_htmls = []
    for item in alerts:
        year_badge = f"<span class='year'>({html.escape(str(item.year))})</span>" if item.year else ""
        safe_title = html.escape(item.title)
        safe_service = html.escape(item.service)

        lb_link_html = (
            f"<a href='{html.escape(item.letterboxd_link)}' class='btn-lb' target='_blank'>Letterboxd</a>"
            if item.letterboxd_link
            else ""
        )

        card_htmls.append(
            f"""
            <div class="card">
                <table width="100%" cellpadding="0" cellspacing="0" border="0">
                    <tr>
                        <td class="card-left">
                            <div class="film-header">
                                <span class="film-title">{safe_title}</span> {year_badge}
                            </div>
                            <div class="platform-badge">
                                <span class="pulse-dot"></span> <strong>{safe_service}</strong>
                            </div>
                        </td>
                        <td class="card-right" align="right" valign="middle">
                            {lb_link_html}
                        </td>
                    </tr>
                </table>
            </div>
            """
        )

    existing_section_html = ""
    if grouped_existing:
        existing_rows = []
        for idx, (title, year, services) in enumerate(grouped_existing):
            year_str = f" <span class='existing-year'>({html.escape(str(year))})</span>" if year else ""
            safe_title = html.escape(title)
            safe_services = html.escape(", ".join(services))
            border_cls = "existing-row" if idx == 0 else "existing-row existing-row-border"
            existing_rows.append(
                f"<div class='{border_cls}'>"
                f"<span class='existing-title'>{safe_title}</span>{year_str}"
                f" <span class='existing-sep'>&mdash;</span> "
                f"<span class='existing-service'>{safe_services}</span>"
                f"</div>"
            )

        existing_section_html = f"""
      <div class="section-divider"></div>
      <div class="section-heading">Still on Streaming ({len(grouped_existing)})</div>
      <div class="existing-list">
        {''.join(existing_rows)}
      </div>
        """

    html_content = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Letterboxd Watchlist Alert</title>
<style>
  body {{
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
    background-color: #14181c;
    color: #9ab;
    margin: 0;
    padding: 20px 12px;
  }}
  .container {{
    max-width: 580px;
    margin: 0 auto;
    background-color: #1f252d;
    border-radius: 10px;
    overflow: hidden;
    box-shadow: 0 4px 20px rgba(0,0,0,0.4);
    border: 1px solid #2c3440;
  }}
  .header {{
    background: linear-gradient(135deg, #00e054 0%, #00b040 100%);
    padding: 18px 24px;
    text-align: left;
  }}
  .header h1 {{
    color: #14181c;
    margin: 0 0 2px 0;
    font-size: 20px;
    font-weight: 800;
    letter-spacing: -0.5px;
  }}
  .header p {{
    color: #1a3824;
    margin: 0;
    font-size: 13px;
    font-weight: 500;
  }}
  .content {{
    padding: 18px 22px 16px 22px;
  }}
  .subtitle {{
    color: #c7d1db;
    font-size: 14px;
    margin-bottom: 12px;
    line-height: 1.4;
  }}
  .card {{
    background-color: #14181c;
    border: 1px solid #2c3440;
    border-radius: 7px;
    margin-bottom: 8px;
    padding: 10px 14px;
  }}
  .card-left {{
    vertical-align: middle;
  }}
  .card-right {{
    white-space: nowrap;
    padding-left: 12px;
  }}
  .film-header {{
    margin-bottom: 4px;
  }}
  .film-title {{
    color: #ffffff;
    font-size: 15px;
    font-weight: 700;
  }}
  .year {{
    color: #89a;
    font-size: 13px;
    font-weight: 400;
  }}
  .platform-badge {{
    display: inline-block;
    background-color: rgba(0, 224, 84, 0.12);
    color: #00e054;
    padding: 2px 8px;
    border-radius: 4px;
    font-size: 12px;
  }}
  .pulse-dot {{
    display: inline-block;
    width: 6px;
    height: 6px;
    background-color: #00e054;
    border-radius: 50%;
    margin-right: 4px;
    vertical-align: middle;
  }}
  .btn-lb {{
    display: inline-block;
    padding: 5px 11px;
    border-radius: 5px;
    font-size: 12px;
    font-weight: 600;
    text-decoration: none;
    background-color: #2c3440;
    color: #bcd !important;
  }}
  .section-divider {{
    border-top: 1px solid #2c3440;
    margin: 16px 0 12px 0;
  }}
  .section-heading {{
    color: #9ab;
    font-size: 12px;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.6px;
    margin-bottom: 8px;
  }}
  .existing-list {{
    background-color: #14181c;
    border: 1px solid #2c3440;
    border-radius: 7px;
    padding: 4px 12px;
  }}
  .existing-row {{
    padding: 5px 0;
    font-size: 12px;
    line-height: 1.4;
  }}
  .existing-row-border {{
    border-top: 1px solid #222933;
  }}
  .existing-title {{
    color: #d8e0e8;
    font-weight: 600;
  }}
  .existing-year {{
    color: #789;
  }}
  .existing-sep {{
    color: #567;
  }}
  .existing-service {{
    color: #8ab89b;
  }}
  .footer {{
    background-color: #181d23;
    padding: 14px 22px;
    border-top: 1px solid #2c3440;
    font-size: 12px;
    color: #678;
    text-align: center;
  }}
  .footer a {{
    color: #00e054;
    text-decoration: none;
  }}
</style>
</head>
<body>
  <div class="container">
    <div class="header">
      <h1>🎬 Watchlist Streaming Alert</h1>
      <p>Letterboxd watchlist updates for @{html.escape(username)}</p>
    </div>
    <div class="content">
      <div class="subtitle">
        <strong>{len(alerts)}</strong> new film(s) from your Letterboxd watchlist are now streaming on your active subscriptions:
      </div>
      {''.join(card_htmls)}
      {existing_section_html}
    </div>
    <div class="footer">
      Automated alert generated by <a href="https://github.com">Letterboxd Streaming Alert</a>.<br>
      View your full watchlist at <a href="https://letterboxd.com/{html.escape(username)}/watchlist/">letterboxd.com/{html.escape(username)}/watchlist</a>.
    </div>
  </div>
</body>
</html>
"""
    return text_content, html_content


class EmailNotifier:
    """Delivers alerts using Gmail SMTP with SSL."""

    def __init__(
        self,
        sender_email: Optional[str],
        sender_app_password: Optional[str],
        recipient_email: Optional[str],
    ):
        self.sender_email = sender_email
        self.sender_app_password = sender_app_password
        self.recipient_email = recipient_email

    def send_alert(
        self,
        alerts: List[AlertItem],
        username: str = "kclyde",
        dry_run: bool = False,
        still_streaming: Optional[List[AlertItem]] = None,
    ) -> bool:
        """
        Send an HTML email alert with the matched films.

        Returns True if successful, False otherwise.
        """
        if not alerts:
            logger.info("No alerts to send.")
            return True

        still_streaming = still_streaming or []

        if dry_run:
            logger.info(
                "[DRY RUN] Would send alert email for %d new film(s) (and %d still streaming) to %s",
                len(alerts),
                len(_group_alerts_by_film(still_streaming)),
                self.recipient_email,
            )
            for a in alerts:
                logger.info("  -> [NEW] %s (%s) on %s", a.title, a.year or "N/A", a.service)
            for title, year, services in _group_alerts_by_film(still_streaming):
                logger.info("  -> [STILL] %s (%s) on %s", title, year or "N/A", ", ".join(services))
            return True

        if not self.sender_email or not self.sender_app_password or not self.recipient_email:
            logger.error("Missing email configuration: SENDER_EMAIL, SENDER_APP_PASSWORD, and RECIPIENT_EMAIL must all be set.")
            return False

        subject = f"🎬 Letterboxd Alert: {len(alerts)} Film{'s' if len(alerts) != 1 else ''} Now Streaming!"
        text_body, html_body = generate_email_content(
            alerts, username=username, still_streaming=still_streaming
        )

        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = f"Letterboxd Alerts <{self.sender_email}>"
        msg["To"] = self.recipient_email

        # Attach text then HTML
        msg.attach(MIMEText(text_body, "plain", "utf-8"))
        msg.attach(MIMEText(html_body, "html", "utf-8"))

        logger.info("Connecting to %s:%d via SSL...", SMTP_HOST, SMTP_PORT)
        context = ssl.create_default_context()

        try:
            with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, context=context) as server:
                server.login(self.sender_email, self.sender_app_password)
                server.sendmail(self.sender_email, [self.recipient_email], msg.as_string())
            logger.info("Successfully delivered alert email to %s for %d film(s).", self.recipient_email, len(alerts))
            return True
        except smtplib.SMTPAuthenticationError as e:
            logger.error("Gmail SMTP Authentication failed: %s. Please verify SENDER_EMAIL and SENDER_APP_PASSWORD (16-character App Password).", e)
            return False
        except Exception as e:
            logger.error("Failed to send alert email via SMTP: %s", e)
            return False

