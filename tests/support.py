import json
import tempfile
from pathlib import Path

from engine import fetch

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "samples" / "site"
FACTS = json.loads((ROOT / "samples" / "facts.json").read_text(encoding="utf-8"))
BASE = "https://sample.test"


def sample_crawl(test):
    tmp = tempfile.TemporaryDirectory()
    test.addCleanup(tmp.cleanup)
    run_dir = Path(tmp.name)
    manifest = fetch.crawl({"domain": "sample.test"}, run_dir, fetch.fixture_get(SITE))
    return run_dir, manifest
