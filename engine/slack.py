"""A Slack bot that does one job: AI search health checks, asked for in everyday words.

    python -m engine.slack

Runs on this machine and polls one channel, so it needs no server. Put SLACK_BOT_TOKEN and
SLACK_CHANNEL_ID in .env. It asks which sites to compare, and says so when asked for anything else.
No model reads the messages: plain word matching, so a company it has not checked before is asked
for its website rather than guessed. "watch humantic.ai" reruns it every 15 days while this runs.
"""
import csv
import datetime
import html
import json
import os
import re
import shutil
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from engine import actions, cli, dashboard, fetch

API = "https://slack.com/api/"
DOMAIN = re.compile(r"\b(?:[a-z0-9-]+\.)+[a-z]{2,}\b")
DEMO_RUN = Path("runs/demo/adaptionlabs.ai/2026-12-10")
POLL_SECONDS = 4
EXAMPLE = "health check humantic.ai vs regie.ai, gong.io"
HELP = ("I run AI search health checks (SEO, AEO, GEO): how findable a website is, compared with up to "
        f"3 others, as a PDF. Try: {EXAMPLE}. Say \"watch humantic.ai\" and I'll rerun it every 15 days.")
SORRY = f"Sorry, I can't do that. {HELP}"

WANTS = re.compile(r"\b(health[ -]?check|check|re-?run|run|test|audit|report|analy[sz]e|scan|look at|how visible|how findable|score)\b")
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
LOCAL = re.compile(r"\blocalhost\b|\b\d{1,3}(?:\.\d{1,3}){3}\b")
NAMED = re.compile(r"\b(?:for|on|of)\s+([a-z0-9][a-z0-9&-]*(?: (?:corp|inc|ltd|labs|ai|io))?)")
FRESH = re.compile(r"\b(re-?run|re-?test|re-?check|again|fresh|new|latest)\b")
LIST = re.compile(r"\b(?:with|vs|versus|against|compared? to)\b\.?\s*(.*)")
BETWEEN = re.compile(r",|;|&|/|\+|\band\b|\bor\b|\bvs\b|\bversus\b")
FILLER = re.compile(r"\b(please|pls|thanks|too|as well|again|now|also|instead|this time|compare|with|against|vs)\b")
AGREE = re.compile(r"\b(yes|yeah|yep|ok|okay|correct|right|go|run|confirm|proceed|sure)\b")
DISAGREE = re.compile(r"\b(no|not|wrong)\b")
SEND = re.compile(r"\b(send|that one|same report|last one|previous|old one|existing|as is)\b")
NOT_COMPANY = {"big", "ones", "team", "up", "to", "sites", "websites", "competitors", "them", "those", "same",
               "others", "rivals", "none", "yes", "no", "ok", "okay", "run", "go", "sure", "nope", "skip",
               "last", "time", "usual", "nobody", "just", "cancel", "never", "mind", "stop", "forget"}
ENDINGS = ("com", "ai", "io")
NOT_A_NAME = {"a", "an", "the", "my", "our", "your", "their", "this", "that", "it", "me", "us", "seo", "aeo", "geo",
              "llmo", "ai", "site", "website", "health", "vitals", "visibility", "search", "report", "test"}
GREETING = re.compile(r"(hi|hello|hey|help|what can you do)\b[^a-z]*(there)?[^a-z]*")
# a message made only of these words is small talk, to be acknowledged and not refused
PLEASANTRIES = set("thanks thank you thankyou cheers cool great awesome nice perfect good brilliant super amazing "
                   "lovely sweet neat wow excellent fantastic ok okay kk noted got it job work done well looks that "
                   "that's thats this is was so much very a lot all for now bye goodbye mate helpful the report".split())
CANCEL = re.compile(r"\b(cancel|never ?mind|stop|forget it)\b")
SAME = re.compile(r"\b(same|yes|yeah|yep|last time|previous)\b")
NONE = re.compile(r"\b(none|no|nope|skip|nobody|just (it|them|that))\b")


def _plain(text):
    text = re.sub(r"<[^>|]*\|([^>]*)>", r"\1", text)        # Slack's <url|label>
    text = re.sub(r"<(https?://[^>]*)>", r"\1", text)
    text = re.sub(r"<[^>]*>", " ", text).lower()              # mentions
    return re.sub(r"https?://(?:www\.)?([^/\s]+)\S*", r"\1", text).strip()   # a pasted address is its website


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


def _name(text, known=None):
    """A company that was named but that we have no website for."""
    text = DOMAIN.sub(" ", _plain(text))
    for match in NAMED.finditer(text):
        first = match.group(1).split()[0]
        if first not in NOT_A_NAME and not (known or {}).get(_key(first)):
            return match.group(1).title()
    return None


def _unknown(text, known, whole=False):
    """Company names in a list of rivals that we have no website for. whole: the text is only a list."""
    listed = LIST.search(text)
    if listed:
        text = listed.group(1)
    elif not whole:
        return []
    names = []
    for chunk in BETWEEN.split(DOMAIN.sub(" ", text)):
        chunk = FILLER.sub(" ", chunk).strip(" .!?:\"'()-")
        words = chunk.split()
        if (1 <= len(words) <= 2 and re.fullmatch(r"[a-z0-9][a-z0-9 -]*", chunk)
                and not set(words) & (NOT_A_NAME | NOT_COMPANY) and not known.get(_key(chunk))):
            names.append(chunk)
    return list(dict.fromkeys(names))


def find_sites(name, get=fetch.http_get):
    """[(domain, page title)] that answer for a company name, likeliest first. A guess to be confirmed."""
    found = {}
    for ending in ENDINGS:
        reply = get(f"https://{_key(name)}.{ending}/")
        if reply.status != 200:
            continue
        host = reply.url.split("//", 1)[-1].split("/")[0].split(":")[0].lower().removeprefix("www.")
        title = re.search(rb"<title[^>]*>(.*?)</title>", reply.body, re.S | re.I)
        title = " ".join(html.unescape(title.group(1).decode("utf-8", errors="replace")).split()) if title else ""
        if not DOMAIN.fullmatch(host) or re.search(r"for sale|parked|buy this domain", title, re.I):
            continue
        entry = found.setdefault(host, [0, title])
        entry[0] += 1
    # several addresses leading to one site is the best sign, then .com, then the name in the title
    ranked = sorted(found, key=lambda h: (-found[h][0], not h.endswith(".com"), _key(name) not in _key(found[h][1])))
    return [(host, found[host][1]) for host in ranked]


class Memory:
    """What the bot knows from earlier runs, and the questions it is waiting on."""

    def __init__(self, known=None, last=None, file=None):
        self.known, self.last, self.pending = dict(known or {}), dict(last or {}), {}
        self.checked, self.watches, self.file = {}, {}, file
        self.lookup = lambda name: []  # company name to [(domain, title)]
        self.blocked = lambda site: None  # website to the reason it cannot be read
        self.ran = {}  # website to its last report: date, rivals, pdf, comment
        self.log = lambda *row: None  # (event, user, detail)
        if file and Path(file).is_file():
            self.watches = json.loads(Path(file).read_text(encoding="utf-8"))
        self.jobs_file = Path(file).with_name("jobs.json") if file else None  # checks not yet delivered
        self.jobs = []
        if self.jobs_file and self.jobs_file.is_file():
            self.jobs = json.loads(self.jobs_file.read_text(encoding="utf-8"))

    def save(self):
        if self.file:
            Path(self.file).write_text(json.dumps(self.watches, indent=2), encoding="utf-8")

    def remember(self, run_dir, data):
        """Note a finished report on disk, so it can be offered again."""
        pdf = run_dir / dashboard.pdf_name(data) if "date" in data else None
        if pdf and pdf.is_file():
            table = (data.get("benchmark") or {}).get("table")
            self.ran[data["domain"]] = {"date": data["date"], "rivals": list(table[0]["rivals"]) if table else [],
                                        "pdf": str(pdf), "comment": _summary(data, f"The run from {data['date']}.")}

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
        runs = [*root.glob("*/*/aggregates.json"), *root.glob("bot/*/*/aggregates.json")]
        for path in sorted(runs, key=lambda p: p.parent.name):
            data = json.loads(path.read_text(encoding="utf-8"))
            if data["domain"].endswith(".test"):
                continue
            for site, label in data.get("names", {}).items():
                memory.learn(site, label)
            table = (data.get("benchmark") or {}).get("table")
            if table:
                memory.last[data["domain"]] = list(table[0]["rivals"])
            memory.remember(path.parent, data)
        return memory


def why_blocked(site):
    reply = fetch.http_get(f"https://{site}/")
    return cli.why_unreadable(reply.status, reply.body)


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


def _safe(title):
    """A title comes from a stranger's web page: keep it short and unable to mention anyone in Slack."""
    return title[:60].replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _warnings(sites, memory):
    reasons = {site: memory.blocked(site) for site in sites}
    return "".join(f"\n:warning: {site} can't be compared: {why}." for site, why in reasons.items() if why)


def _confirmation(job, memory):
    """Look up the companies given by name and say what will be run."""
    lines, missing, rivals = [], [], []
    for site in job["rivals"]:
        rivals.append(site)
        lines.append(f"\u2022 {site}")
    for name in job["names"]:
        found = memory.lookup(name)
        if not found:
            missing.append(name)
            continue
        rivals.append(found[0][0])
        others = ", ".join(f'{d} "{_safe(t)}"' if t else d for d, t in found[1:])
        lines.append(f"\u2022 {name}: {found[0][0]}" + (f" (also found {others})" if others else ""))
    job["rivals"], job["missing"], job["names"] = rivals[:actions.MAX_RIVALS], missing, []
    text = f"Just to check before I run it: {job['site']} against\n" + "\n".join(lines[:actions.MAX_RIVALS])
    if len(rivals) > actions.MAX_RIVALS:
        text += f"\nI can compare up to {actions.MAX_RIVALS}, so I'll leave out {', '.join(rivals[actions.MAX_RIVALS:])}."
    if missing:
        text += f"\nI couldn't find a website for {', '.join(missing)}. Send it like {_key(missing[0])}.com."
    warned = _warnings(job["rivals"], memory)
    if warned:
        text += warned + " Send another website to compare instead, or reply \"yes\" to run without it."
    return (text + "\nReply \"yes\" to run, or send the right website. It's a fresh run of SEO, AEO and the "
            "checklist; GEO and LLMO aren't included.")


def _confirmed(text, job, memory):
    """The reply to a confirmation. True means run it now."""
    sent = [site for site in _sites(text, memory.known) if site != job["site"]]
    if sent:
        rivals = list(job["rivals"])
        labels = [site.split(".")[0] for site in rivals]
        expected = [_key(name) for name in job["missing"]]
        if any(s.split(".")[0] in labels + expected for s in sent):  # corrections to the list
            for site in sent:
                label = site.split(".")[0]
                if label in labels:
                    rivals[labels.index(label)] = site
                else:
                    rivals.append(site)
        else:
            rivals = sent
        job["rivals"] = rivals[:actions.MAX_RIVALS]
        return True
    return bool(AGREE.search(text) and not DISAGREE.search(text) and job["rivals"])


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
    names = _unknown(text, memory.known, whole=True)
    typed = DOMAIN.findall(text)
    if rivals or names:
        job["rivals"], job["names"] = rivals, names
        job["by_name"] = bool(names) or any(site not in typed for site in rivals)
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
        if Path(path).parent != DEMO_RUN:
            memory.ran[site] = {"date": datetime.date.today().isoformat(), "rivals": rivals, "pdf": str(path),
                                "comment": comment}
        memory.log("delivered", user, f"{site} vs {', '.join(rivals) or 'no rivals'}: {Path(path).name}")
        offer = "" if site in memory.watches else f' Reply "watch it" and I\'ll rerun this every {DEFAULT_DAYS} days.'
        ping = f"<@{user}> " if user else ""
        chat.say(f"{ping}Your {site} report is ready.{offer}", thread)
        return True
    except Exception as error:  # the person asking should hear about any failure
        reason = type(error).__name__ if isinstance(error, OSError) else str(error)
        print(f"{site}: failed ({type(error).__name__})")
        memory.log("failed", user, f"{site}: {reason}")
        chat.say(f"The {site} check failed: {reason}", thread)
        return False


def _start(chat, check, memory, job, run):
    """Run a queued check in the background, and cross it off once it has been answered."""
    def work():
        ok = deliver(chat, check, job["site"], job["rivals"], memory, job["thread"], job["user"], job["fresh"])
        memory.done(job)
        watch = memory.watches.get(job["site"])
        if not ok and job.get("scheduled") and watch:  # a scheduled run that failed tries again tomorrow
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
    unknown = _unknown(text, memory.known)
    if unknown:
        return (f"I don't know the website for {', '.join(unknown)}. Say it with the website, "
                f"like: watch {site} vs {_key(unknown[0])}.com")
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
                           scheduled=True, on=today.isoformat())
        _start(chat, check, memory, job, run)


def _when(date, today):
    day = datetime.date.fromisoformat(date)
    age = (today - day).days
    return "earlier today" if age <= 0 else "yesterday" if age == 1 else f"on {day.day} {day:%B}"


def _worth_offering(job, demo, memory):
    """True when a recent report would answer this request as asked."""
    prior = memory.ran.get(job["site"])
    if not prior or job.get("fresh") or job.get("asked") or job.get("by_name"):
        return False
    rivals = job["rivals"]
    return rivals is None or (job["site"] == demo and not rivals) or set(rivals) == set(prior["rivals"])


def _offer(job, memory, today):
    prior = memory.ran[job["site"]]
    against = f", against {', '.join(prior['rivals'])}" if prior["rivals"] else ""
    return (f"We ran {job['site']} {_when(prior['date'], today)}{against}. Do you want a fresh run, or shall I "
            'send that report again? Reply "rerun" or "send it", or name other websites to compare.')


def _small_talk(text):
    words = re.findall(r"[a-z']+", re.sub(r":[a-z0-9_+-]+:", " ", text))  # without Slack's :emoji:
    if not words:
        return bool(re.search(r":(\+1|thumbsup|clap|raised_hands|pray|tada):|[\U0001F44D\U0001F64F\U0001F389]", text))
    return set(words) <= PLEASANTRIES


def handle(chat, message, check, demo, memory=None, run=_later, today=None):
    """One incoming message. check(site, rivals) returns (pdf path, comment); run(job) does the slow part."""
    if message.get("bot_id") or message.get("subtype") not in (None, "thread_broadcast"):
        return
    memory = memory or Memory()
    today = today or datetime.date.today()
    text = _plain(message.get("text", ""))
    if not text:
        return
    memory.log("asked", message.get("user"), text)
    user = message.get("user")
    thread = message.get("thread_ts") or message["ts"]
    job = memory.pending.get(user)

    def ask(words):
        job["asked"] = True
        sent = chat.say(words, job["thread"])
        job["seen"] = sent or message["ts"]
        memory.pending[user] = job

    if LOCAL.search(text):
        chat.say("Sorry, I can't check IP addresses or addresses on a local machine. Send a public website, "
                 "like humantic.ai.", thread)
        return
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
    if job and _small_talk(text) and not AGREE.search(text):
        chat.say("You're welcome. My question above is still open.", job["thread"])
        return
    confirming = job and job.get("confirm")
    if job and job.get("offer") and not (asked and asked[0] and asked[0] != job["site"]):
        prior = memory.ran[job["site"]]
        others = [site for site in _sites(text, memory.known) if site != job["site"]]
        names = _unknown(text, memory.known, whole=True) if LIST.search(text) else []
        if OTHER.search(text):
            ask(f'{SORRY}\nReply "rerun", "send it" or "cancel".')
            return
        if others or names:
            job.update(rivals=others, names=names, by_name=bool(names), fresh=True)
        elif SEND.search(text) and Path(prior["pdf"]).suffix == ".pdf":
            del memory.pending[user]
            thread = job["thread"]
            chat.upload(prior["pdf"], prior["comment"], thread)
            if thread:
                chat.upload(prior["pdf"], prior["comment"], None)
            memory.log("delivered", user, f"{job['site']}: {Path(prior['pdf']).name} sent again")
            return
        elif FRESH.search(text) or AGREE.search(text) or SAME.search(text) or re.search(r"\bfresh\b", text):
            job.update(rivals=prior["rivals"], fresh=True)
        elif re.search(r"\bnone\b", text):
            job.update(rivals=[], fresh=True)
        else:
            ask('Sorry, I didn\'t get that. Reply "rerun", "send it" or "cancel".')
            return
        job["offer"] = False
        thread = job["thread"]
    elif job and (confirming and not WANTS.search(text.replace("run", "")) or not (asked and asked[0])):
        if OTHER.search(text):
            ask(f"{SORRY}\nReply \"yes\", send websites, or say \"cancel\".")
            return
        if confirming:
            if not _confirmed(text, job, memory):
                ask('Which websites should I use instead? Or say "yes" or "cancel".')
                return
            job["names"], job["by_name"] = [], False
        elif not _answer(text, job, memory):
            trouble = SORRY if text.endswith("?") else "Sorry, I didn't get that."
            ask(f'{trouble}\n{_question(job, memory)} Or say "cancel".')
            return
        thread = job["thread"] = message.get("thread_ts") or job["thread"]
    elif asked:
        site, found = asked
        if _name(text, memory.known) and site and site != demo and site not in DOMAIN.findall(text):
            site, found = None, [site, *found]  # the company asked about is one we don't know yet
        names = _unknown(text, memory.known)
        fresh = bool(FRESH.search(text))
        rivals = found if found or names else ([] if site == demo and not fresh else None)
        typed = DOMAIN.findall(text)
        job = {"site": site, "name": _name(text, memory.known), "rivals": rivals, "names": names,
               "by_name": bool(names) or any(r not in typed for r in found), "fresh": fresh, "thread": thread}
    elif GREETING.fullmatch(text):
        chat.say(f"Hello. {HELP}", thread)
        return
    elif _small_talk(text):
        chat.say("You're welcome.", thread)
        return
    else:
        chat.say(SORRY, thread)
        return
    if job["site"] is not None and _worth_offering(job, demo, memory):
        words = _offer(job, memory, today)
        job["offer"] = True
        ask(words)
        return
    if job["site"] is None or job["rivals"] is None:
        ask(_question(job, memory))
        return
    if job.get("by_name"):
        words = _confirmation(job, memory)
        job["confirm"], job["by_name"] = True, False
        ask(words)
        return
    memory.pending.pop(user, None)
    site, rivals, thread = job["site"], job["rivals"], job["thread"]
    if len(rivals) > actions.MAX_RIVALS:
        chat.say(f"I can compare up to {actions.MAX_RIVALS} websites, so I'll leave out "
                 f"{', '.join(rivals[actions.MAX_RIVALS:])}.", thread)
        rivals = rivals[:actions.MAX_RIVALS]
    memory.checked[user] = site
    against = f" against {', '.join(rivals)}" if rivals else ""
    chat.say(f"Checking {site}{against}. It's running in the background and may take some time. "
             "I'll ping you when it's ready. You can go grab a coffee \u2615" + _warnings(rivals, memory), thread)
    fresh = site == demo and (job["fresh"] or bool(rivals))
    job = memory.queue(site=site, rivals=rivals, thread=thread, user=user, fresh=fresh, on=today.isoformat())
    _start(chat, check, memory, job, run)


def _summary(data, note):
    return f"{dashboard.verdict_line(data)} {dashboard._checklist_summary(data)} {note}"


def _change(run_dir, data):
    """Scores against the last earlier run of the same site, only where both were measured the same way."""
    folders = (run_dir.parent, Path("runs") / data["domain"])
    earlier = sorted((p for folder in folders for p in folder.glob("*/aggregates.json")
                      if p.parent.name < run_dir.name), key=lambda p: p.parent.name)
    if not earlier:
        return ""
    before = json.loads(earlier[-1].read_text(encoding="utf-8"))
    moved = [f"{layer.upper()} {before[layer]['score']} to {data[layer]['score']}" for layer in ("seo", "aeo")
             if before[layer].get("basis") == data[layer].get("basis")]
    return f" Since {earlier[-1].parent.name}: {', '.join(moved)}." if moved else ""


def _caveat(data):
    """What a reader must know before trusting the comparison."""
    bench = data.get("benchmark") or {}
    failed = list(bench.get("failed", {}))
    said = f" I couldn't read {', '.join(failed)}, so it is left out." if failed else ""
    if data.get("unreadable"):
        said += (" Warning: this site shows no text without JavaScript, or turned the check away, "
                 "so its scores say little about the content.")
    if bench.get("page_types") == ["home"]:
        said += (" Only home pages could be compared, so read the overall score and rank with care. "
                 f"Across the pages checked: SEO {data['seo']['score']}, AEO {data['aeo']['score']}.")
    return said


def check(site, rivals, fresh=False):
    base = json.loads(Path("config.example.json").read_text(encoding="utf-8"))
    if site == base["domain"] and not rivals and not fresh:  # the finished four-layer report, already published
        data = json.loads((DEMO_RUN / "aggregates.json").read_text(encoding="utf-8"))
        note = f'This is the saved full report from {data["date"]}. Say "rerun Adaption" for a fresh run.'
        return DEMO_RUN / dashboard.pdf_name(data), _summary(data, note)
    config = actions.config_for(site, ",".join(rivals), {"domain": ""})
    config["runs_dir"] = "runs/bot"
    if site == base["domain"]:
        config["name"] = "Adaption"
    shutil.rmtree(Path("runs/bot") / site / datetime.date.today().isoformat(), ignore_errors=True)  # fetch anew
    path = Path("runs/slack-config.json")
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(config), encoding="utf-8")
    run_dir = cli.run(str(path))
    data = json.loads((run_dir / "aggregates.json").read_text(encoding="utf-8"))
    pdf = cli.keep_report(run_dir, data)
    if not pdf:
        raise RuntimeError("the run finished but no PDF was written (is Chrome or Edge installed?)")
    return pdf, _summary(data, f"Automatic checks only: GEO and LLMO need the full run.{_caveat(data)}{_change(run_dir, data)}")


def _write_log(event, user, detail, file=Path("runs/bot-log.csv")):
    """What was asked and what was sent, kept on this machine only."""
    new = not file.is_file()
    file.parent.mkdir(exist_ok=True)
    with open(file, "a", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        if new:
            writer.writerow(("time", "event", "user", "detail"))
        writer.writerow((datetime.datetime.now().isoformat(timespec="seconds"), event, user or "", detail))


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
    memory.lookup = find_sites
    memory.blocked = why_blocked
    memory.log = _write_log
    memory.learn(demo, "Adaption")
    published = DEMO_RUN / "aggregates.json"
    if published.is_file():
        data = json.loads(published.read_text(encoding="utf-8"))
        memory.remember(DEMO_RUN, data)  # the full four-layer report is the one to offer for the demo site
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
