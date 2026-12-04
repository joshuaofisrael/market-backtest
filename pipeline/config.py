"""Site configuration. Brand, analytics hooks, and deploy settings live here."""

from __future__ import annotations

import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config" / "site.json"

# Environment variables override the file so tokens can be set in CI without a commit.
_ENV = {
    "site_url": "SITE_URL",
    "cloudflare_pages_project": "CLOUDFLARE_PAGES_PROJECT",
    "ga4_measurement_id": "GA4_MEASUREMENT_ID",
    "cloudflare_analytics_token": "CLOUDFLARE_ANALYTICS_TOKEN",
    "turnstile_site_key": "TURNSTILE_SITE_KEY",
    "contact_endpoint": "CONTACT_ENDPOINT",
    "indexnow_key": "INDEXNOW_KEY",
}


def load_config() -> dict:
    with CONFIG_PATH.open(encoding="utf-8") as fh:
        cfg = json.load(fh)
    for key, env_name in _ENV.items():
        value = os.environ.get(env_name, "").strip()
        if value:
            cfg[key] = value
    cfg["site_url"] = cfg["site_url"].rstrip("/")
    cfg["root"] = ROOT
    return cfg
