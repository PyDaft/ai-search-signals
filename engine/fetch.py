"""Fetch each page once into <run>/raw/. Every layer reads from there."""
import gzip
import json
import urllib.error
import urllib.request
import urllib.robotparser
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urldefrag, urljoin, urlsplit
from xml.etree import ElementTree

from engine import page

USER_AGENT = "ai-search-signals/0.1"
MAX_BYTES = 3_000_000
PROBE_PATH = "/ai-search-signals-404-probe"
ASSETS = (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".ico", ".css", ".js", ".json", ".pdf",
          ".zip", ".xml", ".txt", ".mp4", ".woff", ".woff2")


class FetchError(Exception):
    pass


@dataclass
class Response:
    status: int         # 0 means the request failed
    url: str            # after redirects
    headers: dict       # lower-case names
    body: bytes


def http_get(url):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html,*/*"})
    try:
        try:
            reply = urllib.request.urlopen(request, timeout=20)
        except urllib.error.HTTPError as error:
            reply = error
        with reply:
            body = reply.read(MAX_BYTES)
            headers = {k.lower(): v for k, v in reply.headers.items()}
            if headers.get("content-encoding") == "gzip" or body[:2] == b"\x1f\x8b":
                body = gzip.decompress(body)
            return Response(reply.status, reply.geturl(), headers, body)
    except Exception as error:  # DNS, TLS, timeout, truncated gzip
        return Response(0, url, {"x-error": str(error)}, b"")


def fixture_get(site_dir):
    """Serve a saved site folder, for tests and the offline demo."""
    site = Path(site_dir)
    extra_file = site / "headers.json"
    extra = json.loads(extra_file.read_text(encoding="utf-8")) if extra_file.exists() else {}

    def get(url):
        path = urlsplit(url).path or "/"
        name = path.strip("/") or "index"
        for candidate in (site / name, site / f"{name}.html"):
            if candidate.is_file() and candidate.resolve().is_relative_to(site.resolve()):
                kind = {".xml": "application/xml", ".txt": "text/plain", ".png": "image/png",
                        ".svg": "image/svg+xml"}.get(candidate.suffix, "text/html")
                headers = {"content-type": kind, **extra.get(path, {})}
                return Response(200, url, headers, candidate.read_bytes())
        return Response(404, url, {"content-type": "text/html"}, b"<h1>Not found</h1>")

    return get


def _host(url):
    return urlsplit(url).netloc.lower().removeprefix("www.")


def _clean(url):
    url = urldefrag(url)[0]
    parts = urlsplit(url)
    return parts._replace(netloc=parts.netloc.lower(), path=parts.path or "/", query="").geturl()


def _decode(response):
    content_type = response.headers.get("content-type", "")
    charset = content_type.partition("charset=")[2].split(";")[0].strip(' "') or "utf-8"
    try:
        return response.body.decode(charset, errors="replace")
    except LookupError:
        return response.body.decode("utf-8", errors="replace")


def _read_sitemaps(urls, get, limit=10):
    pages, files, queue = [], [], list(urls)
    while queue and len(files) < limit:
        url = queue.pop(0)
        if url in files:
            continue
        response = get(url)
        files.append(url)
        if response.status != 200 or b"<!ENTITY" in response.body:
            continue
        try:
            root = ElementTree.fromstring(response.body)
        except ElementTree.ParseError:
            continue
        locs = [el.text.strip() for el in root.iter() if el.tag.rsplit("}", 1)[-1] == "loc" and el.text]
        if root.tag.rsplit("}", 1)[-1] == "sitemapindex":
            queue.extend(locs)
        else:
            pages.extend(_clean(u) for u in locs)
    return {"files": files, "urls": list(dict.fromkeys(pages))}


def read_body(run_dir, entry):
    return (Path(run_dir) / "raw" / entry["file"]).read_text(encoding="utf-8")


def crawl(config, run_dir, get=http_get):
    """Crawl config['domain'] and write raw/manifest.json. A second call only reads it."""
    raw = Path(run_dir) / "raw"
    manifest_file = raw / "manifest.json"
    if manifest_file.exists():
        return json.loads(manifest_file.read_text(encoding="utf-8"))
    raw.mkdir(parents=True, exist_ok=True)

    home = f"https://{config['domain']}/"
    first = get(home)
    if first.status != 200:
        reason = first.headers.get("x-error", f"HTTP {first.status}")
        raise FetchError(f"Could not fetch {home}: {reason}")
    base = _clean(first.url)

    robots_response = get(urljoin(base, "/robots.txt"))
    robots_text = _decode(robots_response) if robots_response.status == 200 else ""
    robots = urllib.robotparser.RobotFileParser()
    robots.parse(robots_text.splitlines())
    declared = [line.split(":", 1)[1].strip() for line in robots_text.splitlines()
                if line.lower().startswith("sitemap:")]
    sitemap = _read_sitemaps(declared or [urljoin(base, "/sitemap.xml")], get)

    def wanted(url):
        return (url.startswith(("http://", "https://")) and _host(url) == _host(base)
                and not urlsplit(url).path.lower().endswith(ASSETS)
                and robots.can_fetch(USER_AGENT, url))

    pages, seen = [], {_clean(home), base}
    queue = [(base, first)]
    pending_sitemap = list(sitemap["urls"])
    while len(pages) < config.get("max_pages", 25):
        if not queue:
            # then anything the sitemap lists that no page links to
            url = next((u for u in pending_sitemap if u not in seen), None)
            if url is None:
                break
            seen.add(url)
            if not wanted(url):
                continue
            queue.append((url, None))
        url, response = queue.pop(0)
        response = response or get(url)
        final = _clean(response.url)
        if final != url:
            if final in seen or _host(final) != _host(base):
                continue
            seen.add(final)
        if "html" not in response.headers.get("content-type", "html") and response.status == 200:
            continue
        name = f"{len(pages) + 1:03d}.html"
        text = _decode(response)
        (raw / name).write_text(text, encoding="utf-8")
        pages.append({"url": final, "status": response.status, "headers": response.headers, "file": name})
        if response.status != 200:
            continue
        for link in page.parse(text).links:
            target = _clean(urljoin(final, link))
            if target not in seen and wanted(target):
                seen.add(target)
                queue.append((target, None))

    probe = get(urljoin(base, PROBE_PATH))
    llms = get(urljoin(base, "/llms.txt"))
    has_llms = llms.status == 200 and "html" not in llms.headers.get("content-type", "")
    manifest = {
        "domain": config["domain"],
        "base": base,
        "pages": pages,
        "robots": {"status": robots_response.status, "text": robots_text},
        "sitemap": sitemap,
        "llms_txt": {"status": 200 if has_llms else 404, "text": _decode(llms) if has_llms else ""},
        "probe_404": {"url": urljoin(base, PROBE_PATH), "status": probe.status},
    }
    manifest_file.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest
