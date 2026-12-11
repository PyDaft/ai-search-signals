"""Build the config for the GitHub run from what was typed: python -m engine.actions"""
import json
import os
import re
import sys
from pathlib import Path

DOMAIN = re.compile(r"([a-z0-9-]+\.)+[a-z]{2,}")  # a name, never an IP address
MAX_RIVALS = 3


def _domain(text):
    """'https://www.example.com/pricing' -> 'example.com'. Anything else odd is refused."""
    found = text.strip().lower().removeprefix("https://").removeprefix("http://").removeprefix("www.")
    found = found.split("/")[0]
    if not DOMAIN.fullmatch(found):
        raise ValueError(f"Give a bare domain, such as example.com, not '{text.strip()}'")
    return found


def config_for(domain, competitors, base):
    """base is config.example.json; its prompts and facts only fit its own site."""
    domain = _domain(domain)
    rivals = [_domain(item) for item in competitors.split(",") if item.strip()]
    if len(rivals) > MAX_RIVALS or domain in rivals:
        raise ValueError(f"List up to {MAX_RIVALS} competitors, not including the site itself")
    config = dict(base) if domain == base["domain"] else {"domain": domain, "max_pages": 25}
    if rivals:
        config["competitors"] = rivals
    return config


def main():
    base = json.loads(Path("config.example.json").read_text(encoding="utf-8"))
    try:
        config = config_for(os.environ.get("DOMAIN", ""), os.environ.get("COMPETITORS", ""), base)
    except ValueError as error:
        sys.exit(str(error))
    Path("actions-config.json").write_text(json.dumps(config, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
