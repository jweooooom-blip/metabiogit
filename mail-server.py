import json
import re
import smtplib
import sys
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def get_base_dir():
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


BASE_DIR = get_base_dir()
CONFIG_FILE = BASE_DIR / "server-config.json"
TEMPLATE_FILE = BASE_DIR / "email-template.html"
LOG_FILE = BASE_DIR / "mail-send-log.jsonl"


def load_config():
    with open(CONFIG_FILE, "r", encoding="utf-8") as file:
        return json.load(file)


def get_required_config(config, key):
    value = config.get(key)
    if value in (None, ""):
        raise KeyError(f"Missing config value: {key}")
    return value


def load_template():
    with open(TEMPLATE_FILE, "r", encoding="utf-8") as file:
        return file.read()


def render_placeholders(template_text, row):
    rendered = template_text
    for key, value in row.items():
        rendered = rendered.replace(f"#{key}#", str(value))
    return rendered


def html_to_plain_text(html):
    text = re.sub(r"<br\s*/?>", "\n", html, flags=re.IGNORECASE)
    text = re.sub(r"</p\s*>", "\n\n", text, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", "", text)
    return text.strip()


def create_smtp_server(config):
    smtp_host = config.get("smtp_host", "smtp.gmail.com")
    smtp_port = int(config.get("smtp_port", 587))
    smtp_security = str(config.get("smtp_security", "starttls")).lower()

    if smtp_security == "ssl":
        return smtplib.SMTP_SSL(smtp_host, smtp_port)

    server = smtplib.SMTP(smtp_host, smtp_port)
    if smtp_security == "starttls":
        server.starttls()
    return server


def log_result(result):
    with open(LOG_FILE, "a", encoding="utf-8") as file:
        file.write(json.dumps(result, ensure_ascii=False) + "\n")


def send_emails_via_smtp(rows, request_info):
    config = load_config()
    sender_email = get_required_config(config, "sender_email")
    sender_password = get_required_config(config, "sender_password")
    sender_name = config.get("sender_name", "")
    smtp_username = config.get("smtp_username", sender_email)
    template_html = load_template()

    sent_count = 0
    failed = []

    with create_smtp_server(config) as server:
        server.login(smtp_username, sender_password)

        for index, row in enumerate(rows, start=1):
            receiver_email = row.get("Email")
            if not receiver_email:
                failed.append({"row": index, "error": "Missing Email"})
                continue

            subject_value = row.get("Subject")
            if not subject_value:
                failed.append({"row": index, "email": receiver_email, "error": "Missing Subject"})
                continue

            try:
                subject = render_placeholders(str(subject_value), row)
                body_html = render_placeholders(template_html, row)
                body_text = html_to_plain_text(body_html)

                msg = MIMEMultipart("alternative")
                msg["From"] = formataddr((sender_name, sender_email))
                msg["To"] = receiver_email
                msg["Subject"] = subject
                msg.attach(MIMEText(body_text, "plain", "utf-8"))
                msg.attach(MIMEText(body_html, "html", "utf-8"))

                server.sendmail(sender_email, receiver_email, msg.as_string())
                sent_count += 1
            except Exception as error:
                failed.append({"row": index, "email": receiver_email, "error": str(error)})

    result = {
        "requested_at": datetime.now().isoformat(timespec="seconds"),
        "requested_by": request_info.get("requested_by", ""),
        "source_file": request_info.get("source_file", ""),
        "sent_count": sent_count,
        "failed_count": len(failed),
        "failed": failed,
    }
    log_result(result)
    return result


class MailRequestHandler(BaseHTTPRequestHandler):
    def send_json(self, status_code, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if self.path != "/send-emails":
            self.send_json(404, {"error": "Not found"})
            return

        try:
            config = load_config()
            expected_token = get_required_config(config, "api_token")
            request_token = self.headers.get("X-API-Token", "")
            if request_token != expected_token:
                self.send_json(401, {"error": "Invalid API token"})
                return

            content_length = int(self.headers.get("Content-Length", "0"))
            raw_body = self.rfile.read(content_length)
            payload = json.loads(raw_body.decode("utf-8"))
            rows = payload.get("rows", [])
            if not isinstance(rows, list) or not rows:
                self.send_json(400, {"error": "rows must be a non-empty list"})
                return

            result = send_emails_via_smtp(rows, payload)
            self.send_json(200, result)
        except Exception as error:
            self.send_json(500, {"error": str(error)})

    def log_message(self, format, *args):
        return


def main():
    config = load_config()
    host = config.get("listen_host", "0.0.0.0")
    port = int(config.get("listen_port", 8000))
    server = ThreadingHTTPServer((host, port), MailRequestHandler)
    print(f"Mail server listening on http://{host}:{port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
