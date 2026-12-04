"""Ping IndexNow with every URL in the built sitemap.

The key file must already be deployed at https://HOST/<key>.txt
and must contain the key. Set INDEXNOW_KEY (or site config indexnow_key)
before running. A blank key skips the ping.
"""

from __future__ import annotations

import json
import sys
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import urlparse

from pipeline.config import load_config


def main() -> None:
    cfg = load_config()
    key = (cfg.get("indexnow_key") or "").strip()
    if not key or key.lower().startswith("placeholder"):
        print("IndexNow key is not set. Skipping the ping.")
        return
    root = Path(cfg["root"])
    sitemap = root / "dist" / "sitemap.xml"
    if not sitemap.exists():
        raise SystemExit("dist/sitemap.xml is missing. Build the site first.")
    urls = []
    tree = ET.parse(sitemap)
    ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    for loc in tree.findall(".//sm:loc", ns):
        if loc.text:
            urls.append(loc.text.strip())
    if not urls:
        raise SystemExit("Sitemap has no URLs.")
    host = urlparse(cfg["site_url"]).netloc
    payload = {
        "host": host,
        "key": key,
        "keyLocation": f"{cfg['site_url']}/{key}.txt",
        "urlList": urls[:10000],
    }
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        "https://api.indexnow.org/indexnow",
        data=data,
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        body = resp.read().decode("utf-8", errors="replace")
        print(f"IndexNow HTTP {resp.status} for {len(payload['urlList'])} URLs")
        if body.strip():
            print(body[:500])


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001
        print(f"IndexNow ping failed: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
