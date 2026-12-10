"""Gemini generateContent over REST. The key travels in a header and never appears in messages."""
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

BASE = "https://generativelanguage.googleapis.com/v1beta/models"
DEFAULT_MODEL = "gemini-3.5-flash"
RETRY = (429, 500, 503)
DELAYS = (5, 20, 45)


class ApiError(Exception):
    pass


class QuotaError(ApiError):
    pass


def load_key(env_file=".env"):
    key = os.environ.get("GEMINI_API_KEY", "")
    path = Path(env_file)
    if not key and path.is_file():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            name, _, value = line.partition("=")
            if name.strip() == "GEMINI_API_KEY":
                key = value.strip().strip("\"'")
    return key or None


def http_post(url, body, headers):
    request = urllib.request.Request(url, data=json.dumps(body).encode(), headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=120) as reply:
            return reply.status, json.load(reply)
    except urllib.error.HTTPError as error:
        try:
            return error.code, json.load(error)
        except ValueError:
            return error.code, {}
    except Exception as error:  # DNS, TLS, timeout
        return 503, {"error": {"message": type(error).__name__}}


def client(key, model=DEFAULT_MODEL, post=http_post, sleep=time.sleep, pause=0):
    """Return ask(prompt, grounded). grounded=True turns Google Search on, False is browsing off."""
    url = f"{BASE}/{model}:generateContent"
    headers = {"x-goog-api-key": key, "Content-Type": "application/json"}

    def ask(prompt, grounded):
        body = {"contents": [{"parts": [{"text": prompt}]}]}
        if grounded:
            body["tools"] = [{"google_search": {}}]
        for attempt in range(len(DELAYS) + 1):
            status, data = post(url, body, headers)
            if status == 200:
                sleep(pause)
                return data
            if status not in RETRY or attempt == len(DELAYS):
                break
            sleep(DELAYS[attempt])
        message = str(data.get("error", {}).get("message", "")).replace(key, "***")[:200]
        error = QuotaError if status == 429 else ApiError
        raise error(f"Gemini HTTP {status}: {message}")

    return ask


def bare_domain(text):
    text = text.strip().lower()
    text = text.split("://", 1)[-1].split("/", 1)[0]
    return text.removeprefix("www.")


def parse_reply(raw):
    candidate = (raw.get("candidates") or [{}])[0]
    parts = candidate.get("content", {}).get("parts", [])
    metadata = candidate.get("groundingMetadata") or {}
    sources = [{"domain": bare_domain(c["web"].get("title", "")), "uri": c["web"].get("uri", "")}
               for c in metadata.get("groundingChunks", []) if c.get("web")]
    return {"text": "".join(p.get("text", "") for p in parts if not p.get("thought")),
            "grounded": bool(metadata), "sources": sources,
            "queries": metadata.get("webSearchQueries", [])}
