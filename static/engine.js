/* Browser event-study engine. Mirrors pipeline/engine.py for the funds on this site. */
(function (root, factory) {
  if (typeof module === "object" && module.exports) {
    module.exports = factory();
  } else {
    root.MarketEngine = factory();
  }
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";

  var OPS = {
    "<": function (a, b) { return a < b; },
    "<=": function (a, b) { return a <= b; },
    ">": function (a, b) { return a > b; },
    ">=": function (a, b) { return a >= b; }
  };

  function weekdayMon(iso) {
    var p = iso.split("-");
    var utc = Date.UTC(+p[0], +p[1] - 1, +p[2]);
    var sun0 = new Date(utc).getUTCDay();
    return (sun0 + 6) % 7;
  }

  function ret(close, iFrom, iTo) {
    if (iFrom < 0 || iTo >= close.length || iFrom >= iTo) return null;
    var base = close[iFrom];
    if (!base) return null;
    return close[iTo] / base - 1;
  }

  function openRet(opens, close, iFrom, iTo, mode) {
    if (!opens || iTo < 0 || iTo >= opens.length || iFrom < 0) return null;
    var base = mode === "gap" ? close[iFrom] : opens[iTo];
    var px = mode === "gap" ? opens[iTo] : close[iTo];
    if (!base || px === null || px === undefined) return null;
    return px / base - 1;
  }

  function outcome(series, i, windowName) {
    var c = series.close;
    if (windowName === "forward_close") return ret(c, i, i + 1);
    if (windowName === "forward_week") return ret(c, i, i + 5);
    if (windowName === "forward_gap") return openRet(series.open, c, i, i + 1, "gap");
    if (windowName === "forward_intraday") return openRet(series.open, c, i, i + 1, "intraday");
    if (windowName === "event_close") return ret(c, i - 1, i);
    if (windowName === "event_gap") return openRet(series.open, c, i - 1, i, "gap");
    if (windowName === "event_intraday") return openRet(series.open, c, i - 1, i, "intraday");
    if (windowName === "prior_close") return ret(c, i - 2, i - 1);
    return null;
  }

  function prepare(dates, eventDates) {
    var index = {};
    for (var i = 0; i < dates.length; i++) index[dates[i]] = i;
    var on = {};
    var before = {};
    var after = {};
    var sortedEvents = eventDates.slice().sort();
    var cursor = 0;
    for (var e = 0; e < sortedEvents.length; e++) {
      var eventDate = sortedEvents[e];
      if (index[eventDate] !== undefined) on[index[eventDate]] = true;
      while (cursor < dates.length && dates[cursor] < eventDate) cursor++;
      if (cursor > 0) before[cursor - 1] = true;
      var nxt = cursor;
      if (dates[nxt] === eventDate) nxt++;
      if (nxt < dates.length) after[nxt] = true;
    }
    return { on: on, before: before, after: after };
  }

  function matches(series, i, conditions, prepared) {
    for (var c = 0; c < conditions.length; c++) {
      var cond = conditions[c];
      if (cond.type === "weekday") {
        if (weekdayMon(series.dates[i]) !== cond.weekday) return false;
      } else if (cond.type === "return") {
        var lookback = cond.lookback || 1;
        var value = ret(series.close, i - lookback, i);
        if (value === null || !OPS[cond.op](value, cond.threshold)) return false;
      } else if (cond.type === "streak") {
        var length = cond.length;
        for (var step = 0; step < length; step++) {
          var stepValue = ret(series.close, i - step - 1, i - step);
          if (stepValue === null) return false;
          if (cond.direction !== "up" && !(stepValue < 0)) return false;
          if (cond.direction === "up" && !(stepValue > 0)) return false;
        }
      } else if (cond.type === "event") {
        var when = cond.when || "on";
        var bag = prepared[cond.which];
        if (!bag || !bag[when][i]) return false;
      }
    }
    return true;
  }

  function mean(arr) {
    if (!arr.length) return NaN;
    var s = 0;
    for (var i = 0; i < arr.length; i++) s += arr[i];
    return s / arr.length;
  }

  function median(arr) {
    if (!arr.length) return NaN;
    var a = arr.slice().sort(function (x, y) { return x - y; });
    var mid = Math.floor(a.length / 2);
    if (a.length % 2) return a[mid];
    return (a[mid - 1] + a[mid]) / 2;
  }

  function percentile(arr, q) {
    if (!arr.length) return NaN;
    var a = arr.slice().sort(function (x, y) { return x - y; });
    var pos = (q / 100) * (a.length - 1);
    var lo = Math.floor(pos);
    var hi = Math.ceil(pos);
    if (lo === hi) return a[lo];
    return a[lo] * (hi - pos) + a[hi] * (pos - lo);
  }

  function sampleStd(arr) {
    if (arr.length < 2) return NaN;
    var m = mean(arr);
    var s = 0;
    for (var i = 0; i < arr.length; i++) {
      var d = arr[i] - m;
      s += d * d;
    }
    return Math.sqrt(s / (arr.length - 1));
  }

  function pctUp(arr) {
    if (!arr.length) return NaN;
    var k = 0;
    for (var i = 0; i < arr.length; i++) if (arr[i] > 0) k++;
    return k / arr.length;
  }

  function gammaln(x) {
    var p = [
      676.5203681218851, -1259.1392167224028, 771.32342877765313,
      -176.61502916214059, 12.507343278686905, -0.13857109526572012,
      9.9843695780195716e-6, 1.5056327351493116e-7
    ];
    if (x < 0.5) return Math.log(Math.PI / Math.sin(Math.PI * x)) - gammaln(1 - x);
    x -= 1;
    var a = 0.99999999999980993;
    var t = x + p.length - 0.5;
    for (var i = 0; i < p.length; i++) a += p[i] / (x + i + 1);
    return 0.5 * Math.log(2 * Math.PI) + (x + 0.5) * Math.log(t) - t + Math.log(a);
  }

  function betacf(a, b, x) {
    var max = 200;
    var qab = a + b;
    var qap = a + 1;
    var qam = a - 1;
    var c = 1;
    var d = 1 - qab * x / qap;
    if (Math.abs(d) < 1e-30) d = 1e-30;
    d = 1 / d;
    var h = d;
    for (var m = 1; m <= max; m++) {
      var m2 = 2 * m;
      var aa = m * (b - m) * x / ((qam + m2) * (a + m2));
      d = 1 + aa * d;
      if (Math.abs(d) < 1e-30) d = 1e-30;
      c = 1 + aa / c;
      if (Math.abs(c) < 1e-30) c = 1e-30;
      d = 1 / d;
      h *= d * c;
      aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2));
      d = 1 + aa * d;
      if (Math.abs(d) < 1e-30) d = 1e-30;
      c = 1 + aa / c;
      if (Math.abs(c) < 1e-30) c = 1e-30;
      d = 1 / d;
      var del = d * c;
      h *= del;
      if (Math.abs(del - 1) < 3e-7) break;
    }
    return h;
  }

  function betai(a, b, x) {
    if (x <= 0) return 0;
    if (x >= 1) return 1;
    var bt = Math.exp(gammaln(a + b) - gammaln(a) - gammaln(b) + a * Math.log(x) + b * Math.log(1 - x));
    if (x < (a + 1) / (a + b + 2)) return bt * betacf(a, b, x) / a;
    return 1 - bt * betacf(b, a, 1 - x) / b;
  }

  function welch(a, b) {
    if (a.length < 2 || b.length < 2) return { t: NaN, p: NaN };
    var ma = mean(a);
    var mb = mean(b);
    var va = sampleStd(a) * sampleStd(a);
    var vb = sampleStd(b) * sampleStd(b);
    var se2 = va / a.length + vb / b.length;
    if (se2 === 0) return { t: ma === mb ? 0 : Infinity, p: ma === mb ? 1 : 0 };
    var t = (ma - mb) / Math.sqrt(se2);
    var df = (se2 * se2) / ((va * va) / (a.length * a.length * (a.length - 1)) + (vb * vb) / (b.length * b.length * (b.length - 1)));
    var x = df / (df + t * t);
    var p = betai(df / 2, 0.5, x);
    return { t: t, p: p };
  }

  function bootstrapP(values, mu0) {
    var n = values.length;
    if (n < 2 || !isFinite(mu0)) return NaN;
    var obs = mean(values);
    if (obs === mu0) return 1;
    var centered = values.map(function (v) { return v - obs + mu0; });
    var seed = 42;
    function rnd() {
      seed = (seed * 1664525 + 1013904223) % 4294967296;
      return seed / 4294967296;
    }
    var reps = 2000;
    var hits = 0;
    var dist = Math.abs(obs - mu0);
    for (var r = 0; r < reps; r++) {
      var s = 0;
      for (var i = 0; i < n; i++) s += centered[Math.floor(rnd() * n)];
      if (Math.abs(s / n - mu0) >= dist) hits++;
    }
    return (hits + 1) / (reps + 1);
  }

  function binomP(values, p0) {
    var n = values.length;
    if (!n || !(p0 > 0 && p0 < 1)) return NaN;
    var k = 0;
    for (var i = 0; i < n; i++) if (values[i] > 0) k++;
    if (n > 4000) return NaN;
    var logp = [];
    var maxLog = -Infinity;
    for (var j = 0; j <= n; j++) {
      var lp = logChoose(n, j) + j * Math.log(p0) + (n - j) * Math.log(1 - p0);
      logp[j] = lp;
      if (lp > maxLog) maxLog = lp;
    }
    var obs = logp[k];
    var total = 0;
    for (j = 0; j <= n; j++) {
      if (logp[j] <= obs + 1e-12) total += Math.exp(logp[j] - maxLog);
    }
    var z = 0;
    for (j = 0; j <= n; j++) z += Math.exp(logp[j] - maxLog);
    return Math.min(1, total / z);
  }

  function logChoose(n, k) {
    if (k < 0 || k > n) return -Infinity;
    var kk = Math.min(k, n - k);
    var s = 0;
    for (var i = 1; i <= kk; i++) s += Math.log(n - kk + i) - Math.log(i);
    return s;
  }

  function summarize(arr) {
    return {
      n: arr.length,
      mean: mean(arr),
      median: median(arr),
      pct_up: pctUp(arr),
      p05: percentile(arr, 5),
      p95: percentile(arr, 95),
      std: sampleStd(arr)
    };
  }

  function runStudy(series, calendars, spec) {
    var openWindows = { forward_gap: 1, forward_intraday: 1, event_gap: 1, event_intraday: 1 };
    if (openWindows[spec.window] && !series.open) {
      return {
        unavailable: "This window needs an opening price. This series publishes one share price per session.",
        summary: summarize([]),
        baseline: summarize([]),
        dates: []
      };
    }
    var names = ["nfp", "cpi", "fomc", "holiday"];
    var prepared = {};
    for (var n = 0; n < names.length; n++) {
      var key = names[n];
      var dates = (calendars && calendars[key]) || [];
      var bags = prepare(series.dates, dates);
      prepared[key] = bags;
    }
    var matched = [];
    var valid = [];
    for (var i = 0; i < series.dates.length; i++) {
      var value = outcome(series, i, spec.window);
      if (value === null || !isFinite(value)) continue;
      valid.push([i, value]);
      if (spec.require_next_weekday !== undefined && spec.require_next_weekday !== null) {
        var nxt = i + 1;
        if (nxt >= series.dates.length || weekdayMon(series.dates[nxt]) !== spec.require_next_weekday) continue;
      }
      if (matches(series, i, spec.conditions || [], prepared)) matched.push([i, value]);
    }
    if (!matched.length) {
      return { unavailable: "No sessions matched.", summary: summarize([]), baseline: summarize([]), dates: [] };
    }
    var first = series.dates[matched[0][0]];
    var last = series.dates[matched[matched.length - 1][0]];
    var eventVals = matched.map(function (pair) { return pair[1]; });
    var baseVals = [];
    var comp = [];
    var matchSet = {};
    matched.forEach(function (pair) { matchSet[pair[0]] = true; });
    valid.forEach(function (pair) {
      var d = series.dates[pair[0]];
      if (d < first || d > last) return;
      baseVals.push(pair[1]);
      if (!matchSet[pair[0]]) comp.push(pair[1]);
    });
    var eventSummary = summarize(eventVals);
    var baseSummary = summarize(baseVals);
    var w = welch(eventVals, comp);
    return {
      unavailable: "",
      summary: eventSummary,
      baseline: baseSummary,
      welch_p: w.p,
      welch_t: w.t,
      bootstrap_p: bootstrapP(eventVals, baseSummary.mean),
      binomial_p: binomP(eventVals, baseSummary.pct_up),
      dates: matched.map(function (pair) {
        return { date: series.dates[pair[0]], value: pair[1] };
      })
    };
  }

  return {
    runStudy: runStudy,
    weekdayMon: weekdayMon,
    outcome: outcome,
    welch: welch,
    betai: betai
  };
});
