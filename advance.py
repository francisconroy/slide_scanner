import logging
from contextlib import closing
from http.client import HTTPConnection, HTTPException, HTTPSConnection
from urllib.parse import urlsplit

DEFAULT_ADVANCE_URL = "http://slidescanner.lan:8080/advance"


def advance_slide(url: str) -> None:
    try:
        endpoint = urlsplit(url)
        if endpoint.scheme not in ("http", "https") or not endpoint.hostname:
            raise ValueError("advance URL must be an absolute HTTP or HTTPS URL")

        connection = HTTPSConnection if endpoint.scheme == "https" else HTTPConnection
        target = endpoint.path or "/"
        if endpoint.query:
            target += f"?{endpoint.query}"
        with closing(connection(endpoint.hostname, endpoint.port, timeout=30)) as client:
            client.request("GET", target)
            with client.getresponse() as response:
                status = response.status
    except (OSError, HTTPException, ValueError) as exc:
        raise RuntimeError(
            f"Advance failed ({exc}). Check the slide position before restarting."
        ) from exc
    if status != 200:
        raise RuntimeError(f"Advance failed (HTTP {status}). Check the slide position before restarting.")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    logging.info("Advancing slide")
    advance_slide(DEFAULT_ADVANCE_URL)