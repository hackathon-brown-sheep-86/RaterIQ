/* Dashboard charts (Section 17) rendered with Chart.js from the JSON embedded in the page. */
(() => {
  "use strict";

  const source = document.getElementById("dashboard-data");
  if (!source) return;
  const data = JSON.parse(source.textContent);
  const panels = document.querySelectorAll("[data-chart]");

  if (typeof window.Chart === "undefined") {
    panels.forEach((panel) => {
      panel.querySelector(".chart-box").innerHTML =
        '<p class="chart-fallback">Charts need Chart.js from cdn.jsdelivr.net - check the internet connection.</p>';
    });
    return;
  }

  const NAVY = "#1f2a44";
  const BLUE = "#5b9bd5";
  const LIGHT_BLUE = "#9dc3e6";
  const GREEN = "#70ad47";
  const ORANGE = "#c55a11";
  const GREY = "#a5a5a5";
  const RED = "#c00000";

  const currency = new Intl.NumberFormat("en-GB", { style: "currency", currency: "GBP", maximumFractionDigits: 0 });
  const money = (value) => currency.format(value);
  const signedMoney = (value) => (value > 0 ? "+" : "") + money(value);
  const canvas = (name) => document.querySelector(`[data-chart="${name}"] canvas`);

  Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
  Chart.defaults.color = "#334155";
  Chart.defaults.maintainAspectRatio = false;

  // 1. Book Rating vs Experience Rating
  new Chart(canvas("book-vs-experience"), {
    type: "bar",
    data: {
      labels: data.bookVsExperience.labels,
      datasets: [{ label: "Expected claims", data: data.bookVsExperience.values, backgroundColor: [NAVY, BLUE, GREEN], borderRadius: 6 }],
    },
    options: {
      plugins: { legend: { display: false }, tooltip: { callbacks: { label: (ctx) => money(ctx.parsed.y) } } },
      scales: { y: { beginAtZero: true, ticks: { callback: (value) => money(value) } } },
    },
  });

  // 2. Historical Claims Trend
  const trend = data.claimsTrend;
  new Chart(canvas("claims-trend"), {
    type: "bar",
    data: {
      labels: trend.labels,
      datasets: [
        { label: "Incurred claims", data: trend.incurred, backgroundColor: LIGHT_BLUE, yAxisID: "y", order: 2 },
        { label: "Adjusted ultimate claims", data: trend.ultimate, backgroundColor: NAVY, yAxisID: "y", order: 2 },
        {
          type: "line", label: "Adjusted loss rate", data: trend.lossRate, yAxisID: "y1", order: 1,
          borderColor: ORANGE, backgroundColor: ORANGE, tension: 0.3,
        },
        {
          type: "line", label: "Adjusted book rate", data: trend.labels.map(() => trend.bookRate), yAxisID: "y1", order: 1,
          borderColor: GREY, borderDash: [6, 4], pointRadius: 0,
        },
      ],
    },
    options: {
      interaction: { mode: "index", intersect: false },
      plugins: {
        tooltip: {
          callbacks: {
            label: (ctx) => `${ctx.dataset.label}: ${ctx.dataset.yAxisID === "y1" ? ctx.parsed.y.toFixed(4) : money(ctx.parsed.y)}`,
          },
        },
      },
      scales: {
        y: { beginAtZero: true, ticks: { callback: (value) => money(value) } },
        y1: {
          beginAtZero: true, position: "right", grid: { drawOnChartArea: false },
          title: { display: true, text: "Rate per £1,000 turnover" },
        },
      },
    },
  });

  // 3. Scenario Premium Comparison
  const scenarios = data.scenarios;
  new Chart(canvas("scenarios"), {
    type: "bar",
    data: {
      labels: scenarios.labels,
      datasets: [{
        label: "Quoted premium",
        data: scenarios.values,
        backgroundColor: scenarios.differences.map((diff, i) =>
          scenarios.keys[i] === "base" ? NAVY : diff > 0.005 ? RED : diff < -0.005 ? GREEN : GREY),
        borderRadius: 4,
      }],
    },
    options: {
      indexAxis: "y",
      plugins: {
        legend: { display: false },
        tooltip: {
          callbacks: { label: (ctx) => `${money(ctx.parsed.x)} (${signedMoney(scenarios.differences[ctx.dataIndex])})` },
        },
      },
      scales: { x: { beginAtZero: true, ticks: { callback: (value) => money(value) } } },
    },
  });

  // 4. Premium Component Breakdown (waterfall built from floating bars)
  const parts = data.components;
  const colours = { claims: NAVY, load: BLUE, total: GREY, adjust: ORANGE, final: GREEN };
  new Chart(canvas("components"), {
    type: "bar",
    data: {
      labels: parts.map((part) => part.label.split(" ")),
      datasets: [{
        label: "Premium build-up",
        data: parts.map((part) => [part.start, part.end]),
        backgroundColor: parts.map((part) => colours[part.kind]),
        borderRadius: 4,
        borderSkipped: false,
      }],
    },
    options: {
      plugins: {
        legend: { display: false },
        tooltip: {
          callbacks: {
            label: (ctx) => {
              const part = parts[ctx.dataIndex];
              return ["total", "final"].includes(part.kind) ? money(part.end) : signedMoney(part.end - part.start);
            },
          },
        },
      },
      scales: {
        x: { ticks: { maxRotation: 0, autoSkip: false } },
        y: { beginAtZero: true, ticks: { callback: (value) => money(value) } },
      },
    },
  });
})();
