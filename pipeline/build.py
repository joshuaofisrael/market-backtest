"""Build the static site into dist/."""

from __future__ import annotations

import json
import re
import shutil
from datetime import date, datetime, timezone
from html import escape
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from pipeline.charts import histogram_svg
from pipeline.config import ROOT, load_config
from pipeline.engine import run_study
from pipeline.instruments import INSTRUMENT_ORDER, INSTRUMENTS
from pipeline.narrate import (
    histogram,
    narrative,
    pack_result,
    pct_table,
    p_words,
    signed_number,
    WINDOW_TEXT,
)
from pipeline.prosecheck import problems
from pipeline.questions import all_studies
from pipeline.series import load_calendars, load_prices

DIST = ROOT / "dist"
TEMPLATES = ROOT / "templates"

GUIDES = [
    {
        "slug": "how-to-read-an-event-study",
        "title": "How to read an event study, and why sample size matters",
        "description": "What a condition, a window, a baseline, and a p-value mean on this site, with the live sample sizes from the Monday and jobs report studies.",
        "template": "guides/event-study.html",
        "slot": "guide-event-study",
    },
    {
        "slug": "jobs-report-days",
        "title": "What jobs report days look like for stocks, historically",
        "description": "Employment Situation days, the session before them, and the session after, measured on the public TSP share prices.",
        "template": "guides/jobs.html",
        "slot": "guide-jobs",
    },
    {
        "slug": "monday-after-a-down-friday",
        "title": "Weekend effects and the Monday after a down Friday",
        "description": "Friday to Monday results after down Fridays, including the 0.5 percent, 1 percent, and 2 percent cuts.",
        "template": "guides/weekend.html",
        "slot": "guide-weekend",
    },
]

PAGES = [
    {"slug": "about", "title": "About", "template": "pages/about.html", "legal": False, "nav": True},
    {"slug": "instruments", "title": "Data and instruments", "template": "pages/instruments.html", "legal": False, "nav": True},
    {"slug": "editorial-policy", "title": "Editorial policy", "template": "pages/editorial.html", "legal": False, "nav": False},
    {"slug": "contact", "title": "Contact us", "template": "pages/contact.html", "legal": False, "nav": True},
    {"slug": "terms", "title": "Terms of use", "template": "pages/terms.html", "legal": True, "nav": False},
    {"slug": "privacy", "title": "Privacy", "template": "pages/privacy.html", "legal": True, "nav": False},
    {"slug": "disclaimer", "title": "Disclaimer", "template": "pages/disclaimer.html", "legal": True, "nav": False},
    {"slug": "copyright", "title": "Copyright and DMCA", "template": "pages/copyright.html", "legal": True, "nav": False},
    {"slug": "advertising", "title": "Advertising disclosure", "template": "pages/advertising.html", "legal": True, "nav": False},
]

CATEGORY_LABELS = {
    "weekend": "Mondays after Friday",
    "jobs": "Jobs report",
    "cpi": "CPI",
    "fomc": "Fed decision days",
    "holiday": "Market holidays",
    "moves": "After a large move",
    "weekday": "Weekdays",
}

WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def _env() -> Environment:
    env = Environment(
        loader=FileSystemLoader(TEMPLATES),
        autoescape=select_autoescape(["html", "xml"]),
    )

    def _tojson(value) -> str:
        return json.dumps(value, ensure_ascii=False).replace("<", "\\u003c")

    env.filters["tojson"] = _tojson
    env.globals["pformat"] = p_words
    env.globals["signed"] = signed_number
    return env


def _words(html: str) -> int:
    text = re.sub(r"<script[\s\S]*?</script>", " ", html, flags=re.I)
    text = re.sub(r"<style[\s\S]*?</style>", " ", text, flags=re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    return len(re.sub(r"\s+", " ", text).strip().split())


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _row(anchor: date, value: float) -> dict:
    return {
        "date": anchor.isoformat(),
        "pretty": f"{WEEKDAYS[anchor.weekday()]}, {anchor.strftime('%B')} {anchor.day}, {anchor.year}",
        "value": pct_table(value),
    }


def build_builder_payload(prices, calendars) -> dict:
    series = {}
    for sid in INSTRUMENT_ORDER:
        item = prices[sid]
        series[sid] = {
            "id": sid,
            "name": item.name,
            "short": item.short,
            "dates": [d.isoformat() for d in item.dates],
            "close": [round(v, 6) for v in item.close],
        }
    return {
        "series": series,
        "calendars": {
            "nfp": [d.isoformat() for d in calendars.nfp],
            "cpi": [d.isoformat() for d in calendars.cpi],
            "fomc": [d.isoformat() for d in calendars.fomc],
            "holiday": [d.isoformat() for d in calendars.holidays],
        },
        "windows": [
            {"id": "forward_close", "label": "Next session, close to close"},
            {"id": "forward_gap", "label": "Next open gap (needs an open)"},
            {"id": "forward_intraday", "label": "Next session, open to close (needs an open)"},
            {"id": "forward_week", "label": "Next five sessions"},
            {"id": "event_close", "label": "Anchor session, prior close to close"},
            {"id": "event_intraday", "label": "Anchor session, open to close (needs an open)"},
            {"id": "prior_close", "label": "Session before the anchor"},
        ],
    }


def render_all() -> None:
    cfg = load_config()
    prices = load_prices()
    calendars = load_calendars()
    studies = all_studies()
    if len(studies) < 25:
        raise SystemExit(f"Expected at least 25 questions, found {len(studies)}")
    computed = [run_study(prices[study.instrument], calendars, study) for study in studies]
    if any(not item.anchors for item in computed):
        missing = [item.study.slug for item in computed if not item.anchors]
        raise SystemExit(f"Questions with no matches: {missing}")

    if DIST.exists():
        shutil.rmtree(DIST)
    DIST.mkdir(parents=True)
    shutil.copytree(ROOT / "static", DIST / "static")

    env = _env()
    data_through = prices["C"].dates[-1]
    built = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    packed = {item.study.slug: pack_result(item) for item in computed}
    cards = []
    for item in computed:
        story = narrative(item)
        cards.append({
            "slug": item.study.slug,
            "title": item.study.title,
            "category": item.study.category,
            "category_label": CATEGORY_LABELS.get(item.study.category, item.study.category),
            "answer": story["answer"],
            "n": item.event_summary["n"],
            "mean": pct_table(item.event_summary["mean"]),
            "small": item.small,
            "noisy": item.noisy,
            "instrument": INSTRUMENTS[item.study.instrument]["short"],
        })

    base = {
        "cfg": cfg,
        "brand": cfg["brand"],
        "data_through": f"{data_through.strftime('%B')} {data_through.day}, {data_through.year}",
        "built": built,
        "nav": [
            ("/questions/", "Questions"),
            ("/builder/", "Builder"),
            ("/guides/how-to-read-an-event-study/", "Guides"),
            ("/instruments/", "Data"),
            ("/about/", "About"),
            ("/contact/", "Contact"),
        ],
        "slots": {
            "hero": (ROOT / "static" / "images" / "hero.webp").exists(),
            "guides": {
                guide["slug"]: (ROOT / "static" / "images" / "guides" / f"{guide['slug']}.webp").exists()
                for guide in GUIDES
            },
        },
        "footer_links": [
            ("/about/", "About"),
            ("/editorial-policy/", "Editorial policy"),
            ("/contact/", "Contact"),
            ("/privacy/", "Privacy"),
            ("/terms/", "Terms"),
            ("/disclaimer/", "Disclaimer"),
            ("/copyright/", "Copyright"),
            ("/advertising/", "Advertising"),
        ],
    }

    def page_url(path: str) -> str:
        return cfg["site_url"] + path

    urls = []

    def finish(rel: str, html: str, title: str, description: str, kind: str) -> None:
        urls.append({
            "loc": page_url(rel),
            "title": title,
            "description": description,
            "kind": kind,
        })
        _write(DIST / rel.lstrip("/") / "index.html" if rel != "/" else DIST / "index.html", html)

    home = env.get_template("home.html").render(
        **base,
        title=f"{cfg['brand']}: historical answers to specific market questions",
        description=cfg["tagline"],
        path="/",
        canonical=page_url("/"),
        cards=cards,
        groups=_groups(cards),
        guides=GUIDES,
        featured=cards[0],
        featured_1=next(c for c in cards if c["slug"] == "spy-monday-after-friday-down-1"),
        featured_jobs=next(c for c in cards if c["slug"] == "spy-jobs-day"),
    )
    finish("/", home, base["brand"], cfg["tagline"], "home")

    qindex = env.get_template("questions.html").render(
        **base,
        title=f"Questions | {cfg['brand']}",
        description="Every precomputed market question on the site, with the sample size and the average.",
        path="/questions/",
        canonical=page_url("/questions/"),
        groups=_groups(cards),
    )
    finish("/questions/", qindex, "Questions", "Every precomputed market question.", "page")

    for item, card in zip(computed, cards):
        story = narrative(item)
        bins = histogram(item.event, 16)
        chart = histogram_svg(
            bins,
            item.event_summary["mean"],
            item.baseline_summary["mean"],
            f"Distribution of results for {item.study.title}",
        )
        rows = [_row(d, v) for d, v in zip(item.anchors, item.event)]
        related = [c for c in cards if c["slug"] in item.study.related]
        path = f"/questions/{item.study.slug}/"
        html = env.get_template("question.html").render(
            **base,
            title=item.study.title,
            description=story["answer"],
            path=path,
            canonical=page_url(path),
            study=item,
            card=card,
            story=story,
            chart=chart,
            rows=rows,
            related=related,
            instrument=INSTRUMENTS[item.study.instrument],
            window_text=WINDOW_TEXT[item.study.window],
            event=item.event_summary,
            baseline=item.baseline_summary,
            tests=item.tests,
            regimes=item.regimes,
            pct=pct_table,
        )
        finish(path, html, item.study.title, story["answer"], "question")

    for guide in GUIDES:
        path = f"/guides/{guide['slug']}/"
        html = env.get_template("guide.html").render(
            **base,
            title=guide["title"],
            description=guide["description"],
            path=path,
            canonical=page_url(path),
            guide=guide,
            body=env.get_template(guide["template"]).render(S=packed, brand=cfg["brand"]),
            S=packed,
        )
        finish(path, html, guide["title"], guide["description"], "guide")

    for page in PAGES:
        path = f"/{page['slug']}/"
        html = env.get_template("page.html").render(
            **base,
            title=page["title"],
            description=f"{page['title']} for {cfg['brand']}.",
            path=path,
            canonical=page_url(path),
            page=page,
            body=env.get_template(page["template"]).render(**base, S=packed),
        )
        finish(path, html, page["title"], f"{page['title']} for {cfg['brand']}.", "page")

    builder = env.get_template("builder.html").render(
        **base,
        title=f"Build a market question | {cfg['brand']}",
        description="Filter historical sessions in the browser by weekday, return, and event calendar, then compare the result with the baseline.",
        path="/builder/",
        canonical=page_url("/builder/"),
        instruments=[INSTRUMENTS[sid] for sid in INSTRUMENT_ORDER],
    )
    finish("/builder/", builder, "Question builder", "Interactive event study builder.", "builder")

    _write(DIST / "static" / "builder-data.json", json.dumps(build_builder_payload(prices, calendars), separators=(",", ":")))
    _write_feeds(cfg, urls, built)
    _write_meta(cfg, urls)
    _check_output(cfg)
    print(f"Built {len(urls)} URLs in {DIST}")


def _groups(cards: list[dict]) -> list[dict]:
    order = list(CATEGORY_LABELS)
    groups = []
    for key in order:
        items = [c for c in cards if c["category"] == key]
        if items:
            groups.append({"label": CATEGORY_LABELS[key], "cards": items})
    return groups


def _write_feeds(cfg: dict, urls: list[dict], built: str) -> None:
    items = [u for u in urls if u["kind"] in {"question", "guide"}]
    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<rss version="2.0">',
        "<channel>",
        f"<title>{escape(cfg['brand'])}</title>",
        f"<link>{escape(cfg['site_url'])}/</link>",
        f"<description>{escape(cfg['tagline'])}</description>",
        f"<lastBuildDate>{built}</lastBuildDate>",
    ]
    for item in items:
        parts.extend([
            "<item>",
            f"<title>{escape(item['title'])}</title>",
            f"<link>{escape(item['loc'])}</link>",
            f"<guid>{escape(item['loc'])}</guid>",
            f"<description>{escape(item['description'])}</description>",
            "</item>",
        ])
    parts.extend(["</channel>", "</rss>"])
    _write(DIST / "feed.xml", "\n".join(parts) + "\n")

    sm = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    for item in urls:
        sm.append("  <url>")
        sm.append(f"    <loc>{escape(item['loc'])}</loc>")
        sm.append("  </url>")
    sm.append("</urlset>")
    _write(DIST / "sitemap.xml", "\n".join(sm) + "\n")


def _write_meta(cfg: dict, urls: list[dict]) -> None:
    bots = [
        "Googlebot", "Bingbot", "OAI-SearchBot", "GPTBot", "PerplexityBot",
        "ClaudeBot", "Google-Extended", "Applebot-Extended",
    ]
    lines = ["User-agent: *", "Allow: /", ""]
    for bot in bots:
        lines.extend([f"User-agent: {bot}", "Allow: /", ""])
    lines.append(f"Sitemap: {cfg['site_url']}/sitemap.xml")
    _write(DIST / "robots.txt", "\n".join(lines) + "\n")

    llms = [
        f"# {cfg['brand']}",
        "",
        f"> {cfg['tagline']}",
        "",
        "This site publishes hypothetical historical event studies. It is not investment advice.",
        "",
        "## Guides",
    ]
    for item in urls:
        if item["kind"] == "guide":
            llms.append(f"- [{item['title']}]({item['loc']}): {item['description']}")
    llms.append("")
    llms.append("## Questions")
    for item in urls:
        if item["kind"] == "question":
            llms.append(f"- [{item['title']}]({item['loc']}): {item['description']}")
    llms.append("")
    llms.append("## Site")
    for item in urls:
        if item["kind"] in {"home", "page", "builder"}:
            llms.append(f"- [{item['title']}]({item['loc']})")
    _write(DIST / "llms.txt", "\n".join(llms) + "\n")

    key = (cfg.get("indexnow_key") or "").strip()
    if key and not key.lower().startswith("placeholder"):
        _write(DIST / f"{key}.txt", key + "\n")


def _check_output(cfg: dict) -> None:
    html_files = list(DIST.rglob("*.html"))
    legal_markers = ("/terms/", "/privacy/", "/disclaimer/", "/copyright/", "/advertising/")
    for path in html_files:
        text = path.read_text(encoding="utf-8")
        rel = "/" + str(path.relative_to(DIST))
        visible = re.sub(r"<script[\s\S]*?</script>", " ", text, flags=re.I)
        visible = re.sub(r"<style[\s\S]*?</style>", " ", visible, flags=re.I)
        hits = problems(visible)
        if hits:
            raise SystemExit(f"Dash punctuation in {rel}: {hits[:2]}")
        if "noindex" in text.lower():
            raise SystemExit(f"noindex found in {rel}")
        if "adsbygoogle" in text.lower() or "pagead2.googlesyndication" in text.lower():
            raise SystemExit(f"AdSense snippet found in {rel}")
        if "googletagmanager.com/gtag" not in text or "data-cf-beacon" not in text:
            raise SystemExit(f"Analytics hooks missing in {rel}")
        if cfg["disclaimer_short"] not in text:
            raise SystemExit(f"Disclaimer missing in {rel}")
        legal = any(marker in ("/" + str(path.relative_to(DIST).parent) + "/") for marker in legal_markers)
        # path is dist/terms/index.html -> parent name terms
        parent = path.parent.name
        is_legal = parent in {"terms", "privacy", "disclaimer", "copyright", "advertising"}
        if is_legal != legal:
            legal = is_legal
        if "Joshua Israel" in text and not is_legal:
            raise SystemExit(f"Personal or LLC name leaked into {rel}")
        if is_legal and "Joshua Israel Ventures LLC" not in text:
            raise SystemExit(f"Legal notice missing in {rel}")
    about = (DIST / "about" / "index.html").read_text(encoding="utf-8")
    if _words(about) < 600:
        raise SystemExit(f"About page is short: {_words(about)} words")
    for guide in GUIDES:
        page = (DIST / "guides" / guide["slug"] / "index.html").read_text(encoding="utf-8")
        count = _words(page)
        if count < 900:
            raise SystemExit(f"Guide {guide['slug']} is {count} words, need at least 900")
    questions = list((DIST / "questions").glob("*/index.html"))
    if len(questions) < 25:
        raise SystemExit(f"Only {len(questions)} question pages")
    if not (DIST / "sitemap.xml").exists() or not (DIST / "robots.txt").exists():
        raise SystemExit("sitemap or robots missing")
    if not (DIST / "feed.xml").exists() or not (DIST / "llms.txt").exists():
        raise SystemExit("feed or llms.txt missing")
    if (DIST / "ads.txt").exists():
        raise SystemExit("ads.txt should not be added yet")
    if (DIST / "CNAME").exists():
        raise SystemExit("CNAME should not be added yet")


def main() -> None:
    render_all()


if __name__ == "__main__":
    main()
