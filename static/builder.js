(function () {
  "use strict";
  var engine = window.MarketEngine;
  var payload = null;
  var form = document.getElementById("builder-form");
  if (!form || !engine) return;

  var conditionBox = document.getElementById("conditions");
  var results = document.getElementById("builder-results");
  var started = Date.now();

  function option(value, label) {
    return '<option value="' + value + '">' + label + "</option>";
  }

  function conditionRow() {
    var row = document.createElement("fieldset");
    row.className = "cond-row";
    row.innerHTML =
      '<legend class="visually-hidden">Condition</legend>' +
      '<label>Type <select class="cond-type">' +
      option("return", "Price move") +
      option("weekday", "Weekday") +
      option("event", "Calendar") +
      option("streak", "Down streak") +
      "</select></label>" +
      '<div class="cond-fields"></div>' +
      '<button type="button" class="text-button remove-cond">Remove</button>';
    conditionBox.appendChild(row);
    var type = row.querySelector(".cond-type");
    type.addEventListener("change", function () { paint(row); });
    row.querySelector(".remove-cond").addEventListener("click", function () {
      if (conditionBox.children.length > 1) row.remove();
    });
    paint(row);
    return row;
  }

  function paint(row) {
    var type = row.querySelector(".cond-type").value;
    var box = row.querySelector(".cond-fields");
    if (type === "return") {
      box.innerHTML =
        '<label>Lookback <select class="lookback">' +
        option("1", "That session") +
        option("5", "Prior five sessions") +
        "</select></label>" +
        '<label>Comparison <select class="op">' +
        option("<=", "at or below") +
        option("<", "below") +
        option(">=", "at or above") +
        option(">", "above") +
        "</select></label>" +
        '<label>Threshold percent <input class="threshold" type="number" step="0.1" value="-1"></label>';
    } else if (type === "weekday") {
      box.innerHTML =
        '<label>Day <select class="weekday">' +
        option("0", "Monday") + option("1", "Tuesday") + option("2", "Wednesday") +
        option("3", "Thursday") + option("4", "Friday") +
        "</select></label>";
    } else if (type === "event") {
      box.innerHTML =
        '<label>Event <select class="which">' +
        option("nfp", "Jobs report") + option("cpi", "CPI") +
        option("fomc", "FOMC decision") + option("holiday", "NYSE holiday") +
        "</select></label>" +
        '<label>When <select class="when">' +
        option("on", "On that session") +
        option("before", "Last session before") +
        option("after", "First session after") +
        "</select></label>";
    } else {
      box.innerHTML = '<label>Length <input class="streak" type="number" min="2" max="10" value="3"></label>';
    }
  }

  function readConditions() {
    var rows = conditionBox.querySelectorAll(".cond-row");
    var out = [];
    rows.forEach(function (row) {
      var type = row.querySelector(".cond-type").value;
      if (type === "return") {
        out.push({
          type: "return",
          lookback: +row.querySelector(".lookback").value,
          op: row.querySelector(".op").value,
          threshold: (+row.querySelector(".threshold").value) / 100
        });
      } else if (type === "weekday") {
        out.push({ type: "weekday", weekday: +row.querySelector(".weekday").value });
      } else if (type === "event") {
        out.push({
          type: "event",
          which: row.querySelector(".which").value,
          when: row.querySelector(".when").value
        });
      } else {
        out.push({ type: "streak", length: +row.querySelector(".streak").value, direction: "down" });
      }
    });
    return out;
  }

  function fmt(value) {
    if (!isFinite(value)) return "n/a";
    var scaled = Math.abs(value * 100).toFixed(2);
    if (value < 0) return "\u2212" + scaled + "%";
    if (value > 0) return "+" + scaled + "%";
    return "0.00%";
  }

  function fmtP(value) {
    if (!isFinite(value)) return "n/a";
    if (value < 0.001) return "below 0.001";
    return value.toFixed(3);
  }

  function render(result) {
    if (result.unavailable) {
      results.innerHTML = '<p class="warning">' + result.unavailable + "</p>";
      return;
    }
    var s = result.summary;
    var b = result.baseline;
    var small = s.n < 30;
    var noisy = small || (isFinite(result.bootstrap_p) && result.bootstrap_p > 0.1) || (isFinite(result.welch_p) && result.welch_p > 0.1);
    var warning = "";
    if (small) warning += '<p class="warning">This sample has ' + s.n + " sessions. A count under 30 is small.</p>";
    if (noisy && !small) warning += '<p class="warning">A significance test is above 0.10. Treat the average as a description of this sample, not as a stable difference.</p>';
    var dateRows = result.dates.map(function (row) {
      return "<tr><td>" + row.date + "</td><td>" + fmt(row.value) + "</td></tr>";
    }).join("");
    results.innerHTML =
      '<p class="answer">Across ' + s.n + " matching sessions the average was " + fmt(s.mean) +
      ", against " + fmt(b.mean) + " for ordinary sessions in the same span. " +
      (s.pct_up * 100).toFixed(1) + " percent finished up.</p>" +
      '<p class="sample-flag">Sample size <strong>' + s.n + "</strong></p>" +
      warning +
      '<p class="disclaimer box">Hypothetical historical results, not investment advice.</p>' +
      '<div class="table-scroll"><table><caption>Builder result versus baseline</caption><thead><tr><th>Measure</th><th>This situation</th><th>Baseline</th></tr></thead><tbody>' +
      row("Sessions", String(s.n), String(b.n)) +
      row("Average", fmt(s.mean), fmt(b.mean)) +
      row("Median", fmt(s.median), fmt(b.median)) +
      row("Share up", (s.pct_up * 100).toFixed(1) + "%", (b.pct_up * 100).toFixed(1) + "%") +
      row("5th percentile", fmt(s.p05), fmt(b.p05)) +
      row("95th percentile", fmt(s.p95), fmt(b.p95)) +
      row("Standard deviation", fmt(s.std), fmt(b.std)) +
      "</tbody></table></div>" +
      '<p class="meta">Welch p-value ' + fmtP(result.welch_p) + ". Bootstrap p-value " + fmtP(result.bootstrap_p) +
      ". Binomial p-value " + fmtP(result.binomial_p) + ".</p>" +
      '<h2>Matching dates</h2><div class="date-scroll"><table><thead><tr><th>Session</th><th>Result</th></tr></thead><tbody>' +
      dateRows + "</tbody></table></div>";
  }

  function row(label, a, b) {
    return "<tr><th scope=\"row\">" + label + "</th><td>" + a + "</td><td>" + b + "</td></tr>";
  }

  form.addEventListener("submit", function (event) {
    event.preventDefault();
    var honey = document.getElementById("company_website");
    if (honey && honey.value) return;
    if (!payload) {
      results.innerHTML = "<p class=\"warning\">Price data has not loaded yet.</p>";
      return;
    }
    var sid = document.getElementById("instrument").value;
    var series = payload.series[sid];
    var spec = {
      window: document.getElementById("window").value,
      conditions: readConditions(),
      require_next_weekday: document.getElementById("monday-next").checked ? 0 : null
    };
    var t0 = performance.now();
    var result = engine.runStudy(series, payload.calendars, spec);
    render(result);
    var note = document.getElementById("timing");
    if (note) note.textContent = "Computed in the browser in " + Math.round(performance.now() - t0) + " ms.";
  });

  document.getElementById("add-cond").addEventListener("click", function () {
    conditionRow();
  });

  // Default to the priority Monday question so the first view is a real result.
  var first = conditionRow();
  first.querySelector(".cond-type").value = "weekday";
  paint(first);
  first.querySelector(".weekday").value = "4";
  var second = conditionRow();
  second.querySelector(".cond-type").value = "return";
  paint(second);
  second.querySelector(".op").value = "<";
  second.querySelector(".threshold").value = "0";
  document.getElementById("monday-next").checked = true;
  document.getElementById("window").value = "forward_close";

  fetch("/static/builder-data.json")
    .then(function (res) { return res.json(); })
    .then(function (data) {
      payload = data;
      if (Date.now() - started >= 0) form.requestSubmit ? form.requestSubmit() : form.dispatchEvent(new Event("submit"));
    })
    .catch(function () {
      results.innerHTML = "<p class=\"warning\">The price file did not load.</p>";
    });
})();
