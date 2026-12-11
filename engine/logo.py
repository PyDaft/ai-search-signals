"""The analysed site's own icon, embedded in the dashboard so the report looks made for that company."""
import base64
import json
from pathlib import Path
from urllib.parse import urljoin

from engine import page

MAX_BYTES = 200_000
TYPES = ("image/png", "image/svg+xml", "image/jpeg", "image/webp", "image/x-icon", "image/vnd.microsoft.icon")


def data_uri(manifest, run_dir, get):
    """The home page's icon as a data: URI, or "" when there is none. Fetched once."""
    cache = Path(run_dir) / "raw" / "logo.json"
    if cache.is_file():
        return json.loads(cache.read_text(encoding="utf-8"))
    home = next((p for p in manifest["pages"] if p["status"] == 200), None)
    found = ""
    if home:
        doc = page.parse((Path(run_dir) / "raw" / home["file"]).read_text(encoding="utf-8"))
        for link in [*doc.icons, "/favicon.ico"]:
            url = urljoin(home["url"], link)
            if not url.startswith("https://"):
                continue
            response = get(url)
            kind = response.headers.get("content-type", "").split(";")[0].strip().lower()
            if response.status == 200 and kind in TYPES and 0 < len(response.body) <= MAX_BYTES:
                found = f"data:{kind};base64,{base64.b64encode(response.body).decode('ascii')}"
                break
    cache.write_text(json.dumps(found), encoding="utf-8")
    return found
