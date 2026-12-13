"""Persist an ntfy topic and send optional scan status notifications."""

from contextlib import closing
from http.client import HTTPException, HTTPSConnection
from pathlib import Path
import re
import secrets
import sys

TOPIC_FILE = Path("ntfy-topic")
TOPIC_PREFIX = "fconroy_slide_scanner_notifications_"


def load_notification_topic() -> str:
    try:
        topic = TOPIC_FILE.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        topic = TOPIC_PREFIX + secrets.token_hex(3)
        try:
            with TOPIC_FILE.open("x", encoding="utf-8") as file:
                file.write(topic + "\n")
        except FileExistsError:
            topic = TOPIC_FILE.read_text(encoding="utf-8").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", topic):
        raise ValueError(f"Invalid ntfy topic in {TOPIC_FILE}")
    return topic


def notify(topic: str, message: str) -> None:
    try:
        with closing(HTTPSConnection("ntfy.sh", timeout=5)) as client:
            client.request(
                "POST", f"/{topic}", body=message.encode("utf-8"),
                headers={"Content-Type": "text/plain; charset=utf-8"},
            )
            with client.getresponse() as response:
                if not 200 <= response.status < 300:
                    print(f"Notification failed (HTTP {response.status}).", file=sys.stderr)
    except (OSError, HTTPException) as error:
        print(f"Notification failed: {error}", file=sys.stderr)
