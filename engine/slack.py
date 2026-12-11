"""Ask for a health check in a Slack channel; the PDF comes back in the same thread.

    python -m engine.slack

Runs on this machine and polls one channel, so it needs no server. Put SLACK_BOT_TOKEN and
SLACK_CHANNEL_ID in .env. Type: health check humantic.ai vs regie.ai, gong.io
"""
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from engine import actions, cli, dashboard

API = "https://slack.com/api/"
DOMAIN = re.compile(r"\b(?:[a-z0-9-]+\.)+[a-z]{2,}\b")
DEMO_RUN = Path("runs/demo/adaptionlabs.ai/2026-12-10")
POLL_SECONDS = 4
ASK = "health check humantic.ai vs regie.ai, gong.io"


def parse(text, demo):
    """(site, rivals) for a request, or None for other chatter. No domain means the demo site."""
    text = re.sub(r"<[^>|]*\|([^>]*)>", r"\1", text)       # Slack's <url|label>
    text = re.sub(r"<(https?://[^>]*)>", r"\1", text)
    text = re.sub(r"<[^>]*>", " ", text).lower()             # mentions
    if not re.search(r"\bhealth[ -]?check\b", text):
        return None
    found = list(dict.fromkeys(d.removeprefix("www.") for d in DOMAIN.findall(text)))
    return (found[0], found[1:]) if found else (demo, [])


def _send(url, data, headers):
    request = urllib.request.Request(url, data=data, headers=headers)
    while True:
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                body = response.read().decode("utf-8", errors="replace")
            break
        except urllib.error.HTTPError as error:
            if error.code != 429:
                raise RuntimeError(f"Slack answered HTTP {error.code}") from None
            time.sleep(int(error.headers.get("Retry-After", "5")))
    try:
        return json.loads(body)
    except ValueError:
        return {"ok": True}  # the upload address answers in plain text


class Slack:
    def __init__(self, token, channel, send=_send):
        self.token, self.channel, self.send = token, channel, send

    def call(self, method, payload=None, query=None, form=None):
        headers = {"Authorization": f"Bearer {self.token}"}
        data, url = None, API + method
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json; charset=utf-8"
        elif form is not None:
            data = urllib.parse.urlencode(form).encode("ascii")
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        if query:
            url += "?" + urllib.parse.urlencode(query)
        answer = self.send(url, data, headers)
        if not answer.get("ok"):
            raise RuntimeError(f"Slack refused {method}: {answer.get('error', 'unknown error')}")
        return answer

    def say(self, text, thread=None):
        self.call("chat.postMessage", {"channel": self.channel, "text": text,
                                       **({"thread_ts": thread} if thread else {})})

    def upload(self, path, comment, thread):
        path = Path(path)
        body = path.read_bytes()
        slot = self.call("files.getUploadURLExternal", form={"filename": path.name, "length": len(body)})
        # the upload address carries its own permission, so the token stays behind
        self.send(slot["upload_url"], body, {"Content-Type": "application/octet-stream"})
        self.call("files.completeUploadExternal",
                  {"files": [{"id": slot["file_id"], "title": path.name}], "channel_id": self.channel,
                   "thread_ts": thread, "initial_comment": comment})

    def messages(self, after):
        answer = self.call("conversations.history",
                           query={"channel": self.channel, "oldest": after, "limit": 20})
        return sorted(answer.get("messages", []), key=lambda m: float(m["ts"]))


def handle(chat, message, check, demo):
    """check(site, rivals) returns (pdf path, comment). Bots' and edited messages are ignored."""
    if message.get("bot_id") or message.get("subtype"):
        return
    asked = parse(message.get("text", ""), demo)
    if not asked:
        return
    site, rivals = asked
    thread = message["ts"]
    against = f" against {', '.join(rivals)}" if rivals else ""
    chat.say(f"Checking {site}{against}. A new site takes about a minute.", thread)
    try:
        path, comment = check(site, rivals)
        chat.upload(path, comment, thread)
    except Exception as error:  # the person asking should hear about any failure
        reason = type(error).__name__ if isinstance(error, OSError) else str(error)
        chat.say(f"The check failed: {reason}", thread)
        print(f"{site}: failed ({type(error).__name__})")


def _summary(data, note):
    return f"{dashboard.verdict_line(data)} {dashboard._checklist_summary(data)} {note}"


def check(site, rivals):
    base = json.loads(Path("config.example.json").read_text(encoding="utf-8"))
    if site == base["domain"] and not rivals:  # the finished four-layer report, already published
        data = json.loads((DEMO_RUN / "aggregates.json").read_text(encoding="utf-8"))
        return DEMO_RUN / dashboard.pdf_name(data), _summary(data, f"Full report, run {data['date']}.")
    config = actions.config_for(site, ",".join(rivals), {"domain": ""})
    path = Path("runs/slack-config.json")
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(config), encoding="utf-8")
    run_dir = cli.run(str(path))
    data = json.loads((run_dir / "aggregates.json").read_text(encoding="utf-8"))
    pdf = cli.keep_report(run_dir, data)
    if not pdf:
        raise RuntimeError("the run finished but no PDF was written (is Chrome or Edge installed?)")
    return pdf, _summary(data, "Automatic checks only: GEO and LLMO need the full run.")


def _setting(name):
    value = os.environ.get(name, "")
    if not value and Path(".env").is_file():
        for line in Path(".env").read_text(encoding="utf-8-sig").splitlines():
            key, _, found = line.partition("=")
            if key.strip() == name:
                value = found.strip().strip("\"'")
    if not value:
        sys.exit(f"Add {name} to .env first")
    return value


def main():
    chat = Slack(_setting("SLACK_BOT_TOKEN"), _setting("SLACK_CHANNEL_ID"))
    demo = json.loads(Path("config.example.json").read_text(encoding="utf-8"))["domain"]
    seen = f"{time.time():.6f}"
    try:
        chat.say(f"Ready. Ask me for a health check, for example: {ASK}")
    except RuntimeError as error:
        sys.exit(str(error))
    print("Listening. Press Ctrl+C to stop.")
    while True:
        try:
            for message in chat.messages(seen):
                seen = message["ts"]
                handle(chat, message, check, demo)
        except (RuntimeError, OSError) as error:
            print(f"Slack: {error}")
        time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("Stopped.")
