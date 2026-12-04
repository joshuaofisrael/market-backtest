"""The browser engine matches the Python engine on a synthetic series."""

import json
import os
import subprocess
from datetime import date
from pathlib import Path

from pipeline.engine import Study, run_study
from pipeline.series import Calendars, Series

ROOT = Path(__file__).resolve().parents[1]


def test_browser_engine_matches_python_counts_and_mean():
    dates = [
        date(2024, 1, 4), date(2024, 1, 5), date(2024, 1, 8),
        date(2024, 1, 11), date(2024, 1, 12), date(2024, 1, 15),
        date(2024, 1, 18), date(2024, 1, 19), date(2024, 1, 22),
    ]
    close = [100, 97, 100, 100, 110, 110, 100, 90, 95]
    opens = [100, 100, 99, 100, 100, 110, 100, 100, 90]
    series = Series("T", "Test", "Test", dates, close, opens)
    study = Study(
        slug="t", title="t", question="t", instrument="T",
        window="forward_close", category="weekend", require_next_weekday=0,
        conditions=[
            {"type": "weekday", "weekday": 4},
            {"type": "return", "lookback": 1, "op": "<", "threshold": 0},
        ],
    )
    py = run_study(series, Calendars(nfp=[date(2024, 1, 5)]), study)
    payload = {
        "series": {
            "dates": [d.isoformat() for d in dates],
            "close": close,
            "open": opens,
        },
        "spec": {
            "window": "forward_close",
            "require_next_weekday": 0,
            "conditions": study.conditions,
        },
        "calendars": {"nfp": ["2024-01-05"], "cpi": [], "fomc": [], "holiday": []},
    }
    script = r"""
const engine = require(process.env.ENGINE_PATH);
const fs = require("fs");
const payload = JSON.parse(fs.readFileSync(0, "utf8"));
const result = engine.runStudy(payload.series, payload.calendars, payload.spec);
process.stdout.write(JSON.stringify({
  n: result.summary.n,
  mean: result.summary.mean,
  dates: result.dates.map(d => d.date)
}));
"""
    proc = subprocess.run(
        ["node", "-e", script],
        input=json.dumps(payload),
        text=True,
        capture_output=True,
        check=True,
        cwd=ROOT,
        env={**os.environ, "ENGINE_PATH": str(ROOT / "static" / "engine.js")},
    )
    js = json.loads(proc.stdout)
    assert js["dates"] == [d.isoformat() for d in py.anchors]
    assert abs(js["mean"] - py.event_summary["mean"]) < 1e-9
    assert js["n"] == py.event_summary["n"]


def test_welch_p_is_close_to_scipy():
    script = r"""
const engine = require(process.env.ENGINE_PATH);
const w = engine.welch([10,11,12,13,14],[0,1,2,3,4]);
process.stdout.write(JSON.stringify(w));
"""
    proc = subprocess.run(
        ["node", "-e", script],
        text=True,
        capture_output=True,
        check=True,
        cwd=ROOT,
        env={**os.environ, "ENGINE_PATH": str(ROOT / "static" / "engine.js")},
    )
    js = json.loads(proc.stdout)
    from pipeline.stats import welch_ttest
    py = welch_ttest([10, 11, 12, 13, 14], [0, 1, 2, 3, 4])
    assert abs(js["p"] - py["p"]) < 1e-3
    assert abs(js["t"] - py["t"]) < 1e-6
