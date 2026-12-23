// Dashboard: load a log, filter it, and draw the results.
const $ = (id) => document.getElementById(id);
const css = getComputedStyle(document.documentElement);
const color = (name) => css.getPropertyValue(`--${name}`).trim();
const number = new Intl.NumberFormat("en-GB");
const percent = new Intl.NumberFormat("en-GB", { style: "percent", maximumFractionDigits: 0 });
const csrfToken = document.querySelector('meta[name="csrf-token"]').content;

const SERIES = [["Man", "man"], ["Woman", "woman"], ["Neutral", "neutral"]];
const segments = [...document.querySelectorAll(".segments button")];
const pickers = [...document.querySelectorAll("[data-pick]")];

let range = null; // { min, max } of the loaded log
let points = [];
let chart = null;
let latestRequest = 0;

/* ---------- Server ---------- */

function setStatus(message, kind = "") {
  $("status").textContent = message;
  $("status").className = `status ${kind}`;
}

async function request(url, options) {
  let response;
  try {
    response = await fetch(url, options);
  } catch {
    throw new Error("Could not reach the server");
  }
  const isJson = response.headers.get("content-type")?.includes("application/json");
  const data = isJson ? await response.json() : { ok: false };
  if (!data.ok) throw new Error(data.error || `Something went wrong (${response.status})`);
  return data;
}

async function sendLog(url, file) {
  const buttons = [...pickers, $("sampleBtn")];
  let body;
  if (file) {
    body = new FormData();
    body.append("file", file);
  }
  buttons.forEach((button) => { button.disabled = true; });
  setStatus("Uploading…");
  try {
    const log = await request(url, { method: "POST", body, headers: { "X-CSRFToken": csrfToken } });
    setStatus("");
    await useLog(log);
  } catch (error) {
    setStatus(error.message, "error");
  } finally {
    buttons.forEach((button) => { button.disabled = false; });
  }
}

async function loadSummary() {
  const id = ++latestRequest;
  try {
    const data = await request(`/api/summary?${query()}`);
    if (id !== latestRequest) return; // an older answer that arrived late
    if ($("status").classList.contains("error")) setStatus("");
    render(data);
  } catch (error) {
    if (id === latestRequest) setStatus(error.message, "error");
  }
}

/* ---------- Dates: log times have no zone, so they stay local wall-clock time ---------- */

function toInput(date) {
  const pad = (value) => String(value).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}` +
    `T${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`;
}
// Bounds are rounded outwards to whole seconds to keep the first and last row.
const floorSecond = (date) => new Date(Math.floor(date / 1000) * 1000);
const ceilSecond = (date) => new Date(Math.ceil(date / 1000) * 1000);

const formatDay = (date, year) =>
  date.toLocaleDateString("en-GB", { day: "numeric", month: "short", ...(year && { year: "numeric" }) });
const formatClock = (date) => date.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });

function formatRange(start, end) {
  if (start.toDateString() === end.toDateString()) {
    return `${formatDay(start, true)}, ${formatClock(start)} – ${formatClock(end)}`;
  }
  return `${formatDay(start, true)}, ${formatClock(start)} – ${formatDay(end, true)}, ${formatClock(end)}`;
}

/** Labels leave out what every point shares: the date on a one-day chart. */
function timeLabeller(bin) {
  if (bin === "day" || bin === "week") return (iso) => formatDay(new Date(iso));
  const days = new Set(points.map((point) => point.t.slice(0, 10)));
  if (days.size === 1) return (iso) => formatClock(new Date(iso));
  return (iso) => `${formatDay(new Date(iso))}, ${formatClock(new Date(iso))}`;
}

/* ---------- Filters ---------- */

function query() {
  const params = new URLSearchParams({ bin: $("bin").value });
  if ($("start").value) params.set("start", $("start").value);
  if ($("end").value) params.set("end", $("end").value);
  if ($("ad").value) params.set("ad", $("ad").value);
  return params;
}

function selectSegment(selected) {
  segments.forEach((button) => button.setAttribute("aria-pressed", String(button === selected)));
}

function setRange(start) {
  $("start").value = toInput(start < range.min ? range.min : start);
  $("end").value = toInput(range.max);
}

function useLog(log) {
  $("source").textContent = log.sample ? "Sample data, simulated" : log.name;
  range = { min: floorSecond(new Date(log.ts_min)), max: ceilSecond(new Date(log.ts_max)) };
  setRange(range.min);
  selectSegment(segments[0]);
  $("bin").value = "auto";
  $("ad").replaceChildren(new Option("All ads", ""), ...log.ads.map((ad) => new Option(adName(ad), ad)));
  $("welcome").hidden = true;
  $("results").hidden = $("actions").hidden = false;
  return loadSummary();
}

/* ---------- Results ---------- */

const adName = (file) => file.replace(/\.mp4/gi, "").replaceAll("_", " ");
const faces = (counts) => counts.Man + counts.Woman + counts.Neutral;

function render(data) {
  $("none").hidden = !data.empty;
  $("data").hidden = data.empty;
  $("download").setAttribute("aria-disabled", String(data.empty));
  if (data.empty) {
    $("subtitle").textContent = "Nothing to show";
    return;
  }
  points = data.gender_timeseries;
  $("download").href = `/download/aggregated.csv?${query()}`;
  $("subtitle").textContent = formatRange(new Date(data.ts_min), new Date(data.ts_max));
  const label = timeLabeller(data.bin);
  renderSummary(data, label);
  renderAds(data.ads, data.kpi.row_count);
  $("chartTitle").textContent = `Faces per ${data.bin}`;
  if ($("tableToggle").open) renderTable(label);
  $("tableToggle").ontoggle = () => { if ($("tableToggle").open) renderTable(label); };
  renderChart(label);
}

function renderSummary({ kpi, bin }, label) {
  const mix = kpi.gender_mix;
  const total = faces(mix);
  $("total").textContent = number.format(total);
  for (const [name, tone] of SERIES) {
    const share = total ? mix[name] / total : 0;
    $(name).textContent = number.format(mix[name]);
    $(`${name}Share`).textContent = total ? percent.format(share) : "";
    const part = $("split").querySelector(`.${tone}`);
    part.style.flexGrow = share;
    part.hidden = share === 0;
  }
  const busiest = points.reduce((best, point) => (faces(point) > faces(best) ? point : best));
  $("peakLabel").textContent = `Busiest ${bin}`;
  $("peak").textContent = total ? `${label(busiest.t)} (${number.format(faces(busiest))} faces)` : "—";
  $("rows").textContent = number.format(kpi.row_count);
  $("fps").textContent = kpi.avg_fps == null ? "—" : `${kpi.avg_fps.toFixed(1)} FPS`;
}

function fillRow(row, values) {
  for (const value of values) {
    row.insertCell().textContent = typeof value === "number" ? number.format(value) : value;
  }
  return row;
}

function renderAds(ads, rowCount) {
  $("adsSection").hidden = ads.length === 0;
  $("adsBody").replaceChildren(...ads.map((ad) => {
    const row = document.createElement("tr");
    const name = row.insertCell();
    name.textContent = adName(ad.ad);
    name.title = ad.ad;
    const share = ad.records / rowCount;
    const cell = row.insertCell();
    const meter = document.createElement("div");
    const bar = document.createElement("i");
    const value = document.createElement("span");
    meter.className = "meter";
    bar.style.setProperty("--share", share);
    value.textContent = percent.format(share);
    meter.append(bar, value);
    cell.append(meter);
    return fillRow(row, [ad.Man, ad.Woman, ad.Neutral]);
  }));
}

function renderTable(label) {
  $("seriesBody").replaceChildren(...points.map((point) =>
    fillRow(document.createElement("tr"), [label(point.t), point.Man, point.Woman, point.Neutral])));
}

const crosshair = {
  id: "crosshair",
  beforeDatasetsDraw({ ctx, chartArea, tooltip }) {
    if (!tooltip?.opacity) return;
    ctx.save();
    ctx.strokeStyle = color("line-strong");
    ctx.beginPath();
    ctx.moveTo(tooltip.caretX, chartArea.top);
    ctx.lineTo(tooltip.caretX, chartArea.bottom);
    ctx.stroke();
    ctx.restore();
  },
};

function renderChart(label) {
  chart?.destroy();
  chart = null;
  if (!window.Chart) {
    setStatus("Chart.js could not be loaded. Check your internet connection (the figures still work)", "error");
    return;
  }
  Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
  Chart.defaults.font.size = 13;
  chart = new Chart($("chart"), {
    type: "line",
    plugins: [crosshair],
    data: {
      labels: points.map((point) => label(point.t)),
      datasets: SERIES.map(([name, tone]) => ({
        label: name,
        data: points.map((point) => point[name]),
        borderColor: color(tone),
        backgroundColor: color(tone),
        borderWidth: 2,
        borderJoinStyle: "round",
        borderDash: name === "Neutral" ? [4, 4] : [],
        pointRadius: points.length === 1 ? 4 : 0,
        pointHoverRadius: 5,
        pointHoverBorderWidth: 2,
        pointHoverBorderColor: color("bg"),
      })),
    },
    options: {
      maintainAspectRatio: false,
      animation: matchMedia("(prefers-reduced-motion: reduce)").matches ? false : { duration: 300 },
      interaction: { mode: "index", intersect: false },
      scales: {
        y: {
          beginAtZero: true,
          border: { display: false },
          ticks: { precision: 0, maxTicksLimit: 5, padding: 10, color: color("muted") },
          grid: { color: color("line"), drawTicks: false },
        },
        x: {
          border: { color: color("line-strong") },
          ticks: { maxRotation: 0, autoSkipPadding: 28, padding: 6, color: color("muted") },
          grid: { display: false },
        },
      },
      plugins: {
        legend: { display: false },
        tooltip: {
          backgroundColor: color("inset"),
          borderColor: color("line-strong"),
          borderWidth: 1,
          padding: 12,
          caretSize: 0,
          caretPadding: 12,
          boxHeight: 2,
          boxWidth: 12,
          bodySpacing: 6,
          titleColor: color("muted"),
          titleFont: { weight: 400 },
          bodyColor: color("fg"),
          callbacks: { label: (item) => ` ${number.format(item.raw)}  ${item.dataset.label}` },
        },
      },
    },
  });
}

/* ---------- Events ---------- */

pickers.forEach((button) => button.addEventListener("click", () => $("file").click()));
$("file").addEventListener("change", () => {
  const [file] = $("file").files;
  if (file) sendLog("/upload", file);
  $("file").value = ""; // lets the same file be chosen again
});
$("sampleBtn").addEventListener("click", () => sendLog("/upload/sample"));

for (const name of ["dragover", "dragleave", "drop"]) {
  $("welcome").addEventListener(name, (event) => {
    event.preventDefault();
    $("welcome").classList.toggle("over", name === "dragover");
    const file = name === "drop" && event.dataTransfer.files[0];
    if (file) sendLog("/upload", file);
  });
}

segments.forEach((button) => button.addEventListener("click", () => {
  const minutes = Number(button.dataset.minutes);
  setRange(minutes ? new Date(range.max.getTime() - minutes * 60_000) : range.min);
  selectSegment(button);
  loadSummary();
}));
for (const id of ["start", "end"]) {
  $(id).addEventListener("change", () => { selectSegment(null); loadSummary(); });
}
for (const id of ["bin", "ad"]) $(id).addEventListener("change", loadSummary);

// After a page refresh, carry on with the log that is already on the server.
request("/api/log")
  .then((log) => { if (log.loaded) return useLog(log); $("welcome").hidden = false; })
  .catch((error) => { $("welcome").hidden = false; setStatus(error.message, "error"); });
