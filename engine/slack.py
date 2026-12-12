"""A Slack bot that does one job: AI search health checks, asked for in everyday words.

    python -m engine.slack

Runs on this machine and polls one channel, so it needs no server. Put SLACK_BOT_TOKEN and
SLACK_CHANNEL_ID in .env. It asks which sites to compare, and says so when asked for anything else.
No model reads the messages: plain word matching, so a company it has not checked before is asked
for its website rather than guessed. "watch humantic.ai" reruns it every 15 days while this runs.
"""
import datetime
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from engine import actions, cli, dashboard

API = "https://slack.com/api/"
DOMAIN = re.compile(r"\b(?:[a-z0-9-]+\.)+[a-z]{2,}\b")
DEMO_RUN = Path("runs/demo/adaptionlabs.ai/2026-12-10")
POLL_SECONDS = 4
EXAMPLE = "health check humantic.ai vs regie.ai, gong.io"
HELP = ("I run AI search health checks (SEO, AEO, GEO): how findable a website is, compared with up to "
        f"3 others, as a PDF. Try: {EXAMPLE}. Say \"watch humantic.ai\" and I'll rerun it every 15 days.")
SORRY = f"Sorry, I can't do that. {HELP}"

WANTS = re.compile(r"\b(health[ -]?check|check|re-?run|run|test|audit|report|analy[sz]e|scan)\b")
TOPIC = re.compile(r"\b(health|vitals?|seo|aeo|geo|llmo|visibility|audit|report|test|website|site)\b")
SEARCH = re.compile(r"\b(health|vitals?|seo|aeo|geo|llmo|visibility)\b")
OTHER = re.compile(r"\b(competitors?|competitive|market|pricing|sales|financial)\s+(analysis|research|report)\b")
WATCH = re.compile(r"\b(watch|observe|monitor|track|schedule|keep an eye on)\b|\bevery (\d+ )?(day|week|month|fortnight)")
IT = re.compile(r"\b(watch|observe|monitor|track|schedule|keep an eye on) (it|this|that)\b")
UNWATCH = re.compile(r"\b(unwatch|stop (watching|tracking|monitoring|observing))\b")
WATCHLIST = re.compile(r"\bwhat (are|do) you (watching|tracking|monitoring)|\bwatch ?list\b|\bwhat'?s scheduled\b")
EVERY = re.compile(r"\bevery (\d+)? ?(day|week|fortnight|month)")
PERIODS = {"day": 1, "week": 7, "fortnight": 14, "month": 30}
DEFAULT_DAYS = 15
NAMED = re.compile(r"\b(?:for|on|of)\s+([a-z0-9][a-z0-9&-]*(?: (?:corp|inc|ltd|labs|ai|io))?)")
NOT_A_NAME = {"a", "an", "the", "my", "our", "your", "their", "this", "that", "it", "me", "us", "seo", "aeo", "geo",
              "llmo", "ai", "site", "website", "health", "vitals", "visibility", "search", "report", "test"}
GREETING = re.compile(r"(hi|hello|hey|help|what can you do)\b[^a-z]*(there)?[^a-z]*")
THANKS = re.compile(r"(thanks|thank you|thankyou|cheers|great|perfect|ok|okay)\b[^a-z]*(so much|a lot)?[^a-z]*")
CANCEL = re.compile(r"\b(cancel|never ?mind|stop|forget it)\b")
SAME = re.compile(r"\b(same|yes|yeah|yep|last time|previous)\b")
NONE = re.compile(r"\b(none|no|nope|skip|nobody|just (it|them|that))\b")


def _plain(text):
    text = re.sub(r"<[^>|]*\|([^>]*)>", r"\1", text)        # Slack's <url|label>
    text = re.sub(r"<(https?://[^>]*)>", r"\1", text)
    return re.sub(r"<[^>]*>", " ", text).lower().strip()      # mentions


def _key(name):
    return re.sub(r"[^a-z0-9]", "", name.lower())


def _sites(text, known):
    """Websites typed in full, plus companies already checked, in the order they appear."""
    found = [(m.start(), m.group().removeprefix("www.")) for m in DOMAIN.finditer(text)]
    words = list(re.finditer(r"[a-z0-9]+", DOMAIN.sub(lambda m: " " * len(m.group()), text)))
    i = 0
    while i < len(words):
        for size in (3, 2, 1):
            site = known.get("".join(w.group() for w in words[i:i + size]))
            if site and i + size <= len(words):
                found.append((words[i].start(), site))
                i += size - 1
                break
        i += 1
    return list(dict.fromkeys(site for _, site in sorted(found)))


def parse(text, demo, known=None):
    """(site, rivals) for a health check request, else None. site is None when we still need to ask."""
    text = _plain(text)
    if OTHER.search(text) and not SEARCH.search(text):
        return None
    found = _sites(text, known or {})
    health = re.search(r"\bhealth[ -]?check\b", text)
    if found:
        return (found[0], found[1:]) if WANTS.search(text) else None
    words = {m.group() for m in WANTS.finditer(text)}
    topics = {m.group() for m in TOPIC.finditer(text)}
    if not health and not (words and topics and len(words | topics) > 1):
        return None
    if re.search(r"\b(my|our)\b", text) or (health and not _name(text) and not re.search(r"\b(their|a)\b", text)):
        return demo, []
    return None, []


def _name(text):
    """A company that was named but that we have no website for."""
    for match in NAMED.finditer(_plain(text)):
        if match.group(1).split()[0] not in NOT_A_NAME:
            return match.group(1).title()
    return None


class Memory:
    """What the bot knows from earlier runs, and the questions it is waiting on."""

    def __init__(self, known=None, last=None, file=None):
        self.known, self.last, self.pending = dict(known or {}), dict(last or {}), {}
        self.checked, self.watches, self.file = {}, {}, file
        if file and Path(file).is_file():
            self.watches = json.loads(Path(file).read_text(encoding="utf-8"))
        self.jobs_file = Path(file).with_name("jobs.json") if file else None  # checks not yet delivered
        self.jobs = []
        if self.jobs_file and self.jobs_file.is_file():
            self.jobs = json.loads(self.jobs_file.read_text(encoding="utf-8"))

    def save(self):
        if self.file:
            Path(self.file).write_text(json.dumps(self.watches, indent=2), encoding="utf-8")

    def queue(self, **job):
        self.jobs.append(job)
        self._save_jobs()
        return job

    def done(self, job):
        if job in self.jobs:
            self.jobs.remove(job)
            self._save_jobs()

    def _save_jobs(self):
        if self.jobs_file:
            self.jobs_file.write_text(json.dumps(self.jobs, indent=2), encoding="utf-8")

    def learn(self, site, label=None):
        for name in (site, site.split(".")[0], label or ""):
            if _key(name):
                self.known[_key(name)] = site

    @classmethod
    def from_runs(cls, root=Path("runs")):
        memory = cls(file=root / "watch.json")
        for site in memory.watches:
            memory.learn(site)
        for path in sorted(root.glob("*/*/aggregates.json"), key=lambda p: p.parent.name):
            data = json.loads(path.read_text(encoding="utf-8"))
            if data["domain"].endswith(".test"):
                continue
            for site, label in data.get("names", {}).items():
                memory.learn(site, label)
            table = (data.get("benchmark") or {}).get("table")
            if table:
                memory.last[data["domain"]] = list(table[0]["rivals"])
        return memory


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
        """In a thread and, so nobody misses it, in the channel too."""
        where = {"thread_ts": thread, "reply_broadcast": True} if thread else {}
        return self.call("chat.postMessage", {"channel": self.channel, "text": text, **where}).get("ts")

    def upload(self, path, comment, thread):
        path = Path(path)
        body = path.read_bytes()
        slot = self.call("files.getUploadURLExternal", form={"filename": path.name, "length": len(body)})
        # the upload address carries its own permission, so the token stays behind
        self.send(slot["upload_url"], body, {"Content-Type": "application/octet-stream"})
        self.call("files.completeUploadExternal",
                  {"files": [{"id": slot["file_id"], "title": path.name}], "channel_id": self.channel,
                   "initial_comment": comment, **({"thread_ts": thread} if thread else {})})

    def messages(self, after):
        answer = self.call("conversations.history",
                           query={"channel": self.channel, "oldest": after, "limit": 20})
        return sorted(answer.get("messages", []), key=lambda m: float(m["ts"]))

    def replies(self, thread, after):
        answer = self.call("conversations.replies",
                           query={"channel": self.channel, "ts": thread, "oldest": after, "limit": 20})
        return [m for m in answer.get("messages", []) if m["ts"] != thread and float(m["ts"]) > float(after)]


def _question(job, memory):
    if job["site"] is None:
        if job["name"]:
            return f"Sure. What is {job['name']}'s website? Reply like acme.com."
        return "Sure. Which website should I check? Reply like humantic.ai."
    again = memory.last.get(job["site"])
    again = f' Last time it was {", ".join(again)}: reply "same" to use those.' if again else ""
    return (f'Sure. Which sites should I compare {job["site"]} with? Reply with up to 3 websites, '
            f'or "none".{again}')


def _answer(text, job, memory):
    """Fill in what the open question asked for. False if the reply did not answer it."""
    found = _sites(text, memory.known)
    if job["site"] is None:
        if not found:
            return False
        job["site"] = found[0]
        if found[1:]:
            job["rivals"] = found[1:]
        return True
    rivals = [site for site in found if site != job["site"]]
    if rivals:
        job["rivals"] = rivals
    elif SAME.search(text) and memory.last.get(job["site"]):
        job["rivals"] = memory.last[job["site"]]
    elif NONE.search(text):
        job["rivals"] = []
    else:
        return False
    return True


def _later(job):
    job()


def deliver(chat, check, site, rivals, memory, thread=None, user=None, fresh=False):
    """Run one check and hand over the PDF, in the thread and in the channel. False if it failed."""
    try:
        path, comment = check(site, rivals, fresh=True) if fresh else check(site, rivals)
        chat.upload(path, comment, thread)
        if thread:
            chat.upload(path, comment, None)
        memory.learn(site)
        for rival in rivals:
            memory.learn(rival)
        if rivals:
            memory.last[site] = rivals
        offer = "" if site in memory.watches else f' Reply "watch it" and I\'ll rerun this every {DEFAULT_DAYS} days.'
        ping = f"<@{user}> " if user else ""
        chat.say(f"{ping}Your {site} report is ready.{offer}", thread)
        return True
    except Exception as error:  # the person asking should hear about any failure
        reason = type(error).__name__ if isinstance(error, OSError) else str(error)
        print(f"{site}: failed ({type(error).__name__})")
        chat.say(f"The {site} check failed: {reason}", thread)
        return False


def _start(chat, check, memory, job, run):
    """Run a queued check in the background, and cross it off once it has been answered."""
    def work():
        ok = deliver(chat, check, job["site"], job["rivals"], memory, job["thread"], job["user"], job["fresh"])
        memory.done(job)
        watch = memory.watches.get(job["site"])
        if not ok and job["fresh"] and watch:  # a scheduled run that failed tries again tomorrow
            watch["next"] = (datetime.date.fromisoformat(job["on"]) + datetime.timedelta(1)).isoformat()
            memory.save()

    run(work)


def resume(chat, check, memory, run=_later):
    """Run again whatever was still unfinished when the listener last stopped."""
    for job in list(memory.jobs):
        chat.say(f"I was restarted before finishing the {job['site']} check, so I'm running it again. "
                 "I'll ping you when it's ready.", job["thread"])
        _start(chat, check, memory, job, run)


def _watching(memory):
    if not memory.watches:
        return "I'm not watching any site. Say: watch humantic.ai"
    lines = [f"{site} every {w['days']} days, next on {w['next']}"
             + (f", against {', '.join(w['rivals'])}" if w["rivals"] else "")
             for site, w in memory.watches.items()]
    return "I'm watching:\n" + "\n".join(lines)


def _watch_command(text, user, demo, memory, today):
    """The reply to a message about watching a site, or None if it is about something else."""
    if WATCHLIST.search(text):
        return _watching(memory)
    found = _sites(text, memory.known)
    site = found[0] if found else memory.checked.get(user)
    if UNWATCH.search(text):
        if memory.watches.pop(site, None) is None:
            return _watching(memory)
        memory.save()
        return f"Okay, I've stopped watching {site}."
    if not WATCH.search(text) or (OTHER.search(text) and not SEARCH.search(text)):
        return None
    if not (found or IT.search(text) or SEARCH.search(text)):
        return None
    if not site:
        return "Which website should I watch? Say: watch humantic.ai"
    every = EVERY.search(text)
    days = DEFAULT_DAYS
    if every:
        days = int(every.group(1) or 1) * PERIODS[every.group(2)]
    elif re.search(r"\b(daily|weekly|fortnightly|monthly)\b", text):
        word = re.search(r"\b(daily|weekly|fortnightly|monthly)\b", text).group(1)
        days = {"daily": 1, "weekly": 7, "fortnightly": 14, "monthly": 30}[word]
    days = max(days, 1)
    rivals = found[1:] or memory.last.get(site, [])
    upcoming = (today + datetime.timedelta(days)).isoformat()
    memory.watches[site] = {"rivals": rivals[:actions.MAX_RIVALS], "days": days, "next": upcoming}
    memory.learn(site)
    memory.save()
    against = f" against {', '.join(rivals)}" if rivals else ""
    return (f"Watching {site}{against}, every {days} days. The first scheduled report comes on {upcoming}, "
            f"as long as I'm running. Say \"stop watching {site}\" to end it.")


def run_due(chat, check, memory, today, run=_later):
    """Start a fresh run for every watched site whose day has come."""
    for site, watch in list(memory.watches.items()):
        if watch["next"] > today.isoformat():
            continue
        watch["next"] = (today + datetime.timedelta(watch["days"])).isoformat()  # booked before it runs
        memory.save()

        chat.say(f"Scheduled check of {site}, running in the background.")
        job = memory.queue(site=site, rivals=watch["rivals"], thread=None, user=None, fresh=True,
                           on=today.isoformat())
        _start(chat, check, memory, job, run)


def handle(chat, message, check, demo, memory=None, run=_later, today=None):
    """One incoming message. check(site, rivals) returns (pdf path, comment); run(job) does the slow part."""
    if message.get("bot_id") or message.get("subtype") not in (None, "thread_broadcast"):
        return
    memory = memory or Memory()
    today = today or datetime.date.today()
    text = _plain(message.get("text", ""))
    if not text:
        return
    user = message.get("user")
    thread = message.get("thread_ts") or message["ts"]
    job = memory.pending.get(user)

    def ask(words):
        sent = chat.say(words, job["thread"])
        job["seen"] = sent or message["ts"]
        memory.pending[user] = job

    watching = _watch_command(text, user, demo, memory, today)
    if watching:
        memory.pending.pop(user, None)
        chat.say(watching, thread)
        return
    asked = parse(text, demo, memory.known)
    if job and CANCEL.search(text):
        del memory.pending[user]
        chat.say("Okay, cancelled.", job["thread"])
        return
    if job and not (asked and asked[0]):
        if OTHER.search(text) or not _answer(text, job, memory):
            trouble = SORRY if OTHER.search(text) or text.endswith("?") else "Sorry, I didn't get that."
            ask(f'{trouble}\n{_question(job, memory)} Or say "cancel".')
            return
        thread = job["thread"] = message.get("thread_ts") or job["thread"]
    elif asked:
        site, rivals = asked
        job = {"site": site, "name": _name(text), "rivals": rivals or ([] if site == demo else None),
               "thread": thread}
    elif GREETING.fullmatch(text):
        chat.say(f"Hello. {HELP}", thread)
        return
    elif THANKS.fullmatch(text):
        chat.say("You're welcome.", thread)
        return
    else:
        chat.say(SORRY, thread)
        return
    if job["site"] is None or job["rivals"] is None:
        ask(_question(job, memory))
        return
    memory.pending.pop(user, None)
    site, rivals, thread = job["site"], job["rivals"], job["thread"]
    memory.checked[user] = site
    against = f" against {', '.join(rivals)}" if rivals else ""
    chat.say(f"Checking {site}{against}. It's running in the background and may take some time. "
             "I'll ping you when it's ready. You can go grab a coffee \u2615", thread)
    job = memory.queue(site=site, rivals=rivals, thread=thread, user=user, fresh=False, on=today.isoformat())
    _start(chat, check, memory, job, run)


def _summary(data, note):
    return f"{dashboard.verdict_line(data)} {dashboard._checklist_summary(data)} {note}"


def _change(run_dir, data):
    """Scores against the last earlier run of the same site, only where both were measured the same way."""
    earlier = sorted(p for p in run_dir.parent.glob("*/aggregates.json") if p.parent.name < run_dir.name)
    if not earlier:
        return ""
    before = json.loads(earlier[-1].read_text(encoding="utf-8"))
    moved = [f"{layer.upper()} {before[layer]['score']} to {data[layer]['score']}" for layer in ("seo", "aeo")
             if before[layer].get("basis") == data[layer].get("basis")]
    return f" Since {earlier[-1].parent.name}: {', '.join(moved)}." if moved else ""


def check(site, rivals, fresh=False):
    base = json.loads(Path("config.example.json").read_text(encoding="utf-8"))
    if site == base["domain"] and not rivals and not fresh:  # the finished four-layer report, already published
        data = json.loads((DEMO_RUN / "aggregates.json").read_text(encoding="utf-8"))
        return DEMO_RUN / dashboard.pdf_name(data), _summary(data, f"Full report, run {data['date']}.")
    config = actions.config_for(site, ",".join(rivals), {"domain": ""})
    path = Path("runs/slack-config.json")
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(config), encoding="utf-8")
    finished = Path("runs") / site / datetime.date.today().isoformat() / "aggregates.json"
    reused = " Pages fetched earlier today were reused." if finished.is_file() else ""
    run_dir = cli.run(str(path))
    data = json.loads((run_dir / "aggregates.json").read_text(encoding="utf-8"))
    pdf = cli.keep_report(run_dir, data)
    if not pdf:
        raise RuntimeError("the run finished but no PDF was written (is Chrome or Edge installed?)")
    return pdf, _summary(data, f"Automatic checks only: GEO and LLMO need the full run.{reused}{_change(run_dir, data)}")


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
    memory = Memory.from_runs()
    memory.learn(demo, "Adaption")
    published = DEMO_RUN / "aggregates.json"
    if published.is_file():
        data = json.loads(published.read_text(encoding="utf-8"))
        for site, label in data.get("names", {}).items():
            memory.learn(site, label)
    seen = f"{time.time():.6f}"
    try:
        chat.messages(seen)  # a bad token or channel should stop us here, without posting anything
    except RuntimeError as error:
        sys.exit(str(error))
    print("Listening. Press Ctrl+C to stop.")

    worker = ThreadPoolExecutor(max_workers=1)  # checks queue up; the bot keeps listening
    heard = set()

    def run(job):
        def safely():
            try:
                job()
            except Exception as error:  # a thread would otherwise swallow it
                print(f"Background check: {type(error).__name__}")

        worker.submit(safely)

    def hear(message):
        if message["ts"] in heard:
            return
        heard.add(message["ts"])
        try:
            handle(chat, message, check, demo, memory, run)
        except (RuntimeError, OSError) as error:
            print(f"Slack: {error}")

    try:
        resume(chat, check, memory, run)
    except (RuntimeError, OSError) as error:
        print(f"Slack: {error}")

    while True:
        try:
            for message in chat.messages(seen):
                seen = message["ts"]
                hear(message)
            run_due(chat, check, memory, datetime.date.today(), run)
        except (RuntimeError, OSError) as error:
            print(f"Slack: {error}")
        for user, job in list(memory.pending.items()):  # answers typed as thread replies
            try:
                replies = chat.replies(job["thread"], job["seen"])
            except (RuntimeError, OSError) as error:
                print(f"Slack: {error}")
                continue
            for message in replies:
                if message.get("user") == user and not message.get("bot_id"):
                    job["seen"] = message["ts"]
                    hear({**message, "thread_ts": job["thread"]})
        time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("Stopped.")
