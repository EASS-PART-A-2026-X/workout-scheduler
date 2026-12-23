import * as api from "./api.js";
import { startAnalytics, track } from "./analytics.js";

document.documentElement.classList.add("js"); // turns on the gentle reveal animations

const $ = (id) => document.getElementById(id);
const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

// Text from the backend, the AI or the user is shown as text, never as HTML.
const esc = (value) =>
  String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

// Dates: "2026-12-22" is a local calendar day, so never parse it as UTC.
const localDate = (iso) => {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(y, m - 1, d);
};
const isoToday = () => {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
};
const niceDay = (iso) => localDate(iso).toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short" });
const hhmm = (time) => String(time).slice(0, 5);

let workouts = [];
let editingId = null;

// ---------- messages ----------
let toastTimer;
function toast(message) {
  const box = $("toast");
  box.textContent = message;
  box.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (box.hidden = true), 4000);
}
function banner(message) {
  $("banner-text").textContent = message;
  $("banner").hidden = !message;
}

// ---------- summary cards ----------
function renderStats() {
  const today = localDate(isoToday());
  const monday = new Date(today);
  monday.setDate(today.getDate() - ((today.getDay() + 6) % 7));
  const sunday = new Date(monday);
  sunday.setDate(monday.getDate() + 6);
  const week = workouts
    .filter((w) => localDate(w.date) >= monday && localDate(w.date) <= sunday)
    .reduce((sum, w) => sum + w.duration_minutes, 0);
  const now = new Date();
  const upcoming = workouts
    .map((w) => ({ w, at: new Date(`${w.date}T${hhmm(w.start_time)}`) }))
    .filter((x) => x.at >= now)
    .sort((a, b) => a.at - b.at)[0];
  $("stat-total").textContent = workouts.length;
  $("stat-week").textContent = week;
  $("stat-next").textContent = upcoming ? `${niceDay(upcoming.w.date)}, ${hhmm(upcoming.w.start_time)}` : "None yet";
}

// ---------- my schedule ----------
// The week shown in the calendar: 0 = this week, -1 = last week, 1 = next week.
let weekOffset = 0;

function mondayOf(offset) {
  const today = localDate(isoToday());
  const monday = new Date(today);
  monday.setDate(today.getDate() - ((today.getDay() + 6) % 7) + offset * 7);
  return monday;
}
const isoOf = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;

function renderSchedule() {
  const monday = mondayOf(weekOffset);
  const days = Array.from({ length: 7 }, (_, i) => {
    const d = new Date(monday);
    d.setDate(monday.getDate() + i);
    return d;
  });
  const fmt = (d) => d.toLocaleDateString("en-GB", { day: "numeric", month: "short" });
  $("week-label").textContent = weekOffset === 0 ? `This week · ${fmt(days[0])} – ${fmt(days[6])}` : `${fmt(days[0])} – ${fmt(days[6])}`;
  $("week-today").hidden = weekOffset === 0;

  const today = isoToday();
  const byDay = new Map(days.map((d) => [isoOf(d), []]));
  for (const w of workouts) if (byDay.has(w.date)) byDay.get(w.date).push(w);
  const planned = [...byDay.values()].reduce((n, items) => n + items.length, 0);

  $("sched-list").innerHTML =
    days
      .map((d) => {
        const iso = isoOf(d);
        const items = byDay.get(iso).sort((a, b) => a.start_time.localeCompare(b.start_time));
        return `
        <div class="cal-day ${iso === today ? "today" : ""} ${iso < today ? "past" : ""}">
          <div class="cal-head"><span>${esc(DAYS[(d.getDay() + 6) % 7].slice(0, 3))}${iso === today ? " · today" : ""}</span><b>${d.getDate()}</b></div>
          ${items
            .map(
              (w) => `
            <button type="button" class="cal-item ${esc(w.intensity)}" data-edit="${esc(w.id)}" title="Edit this workout">
              <b>${esc(hhmm(w.start_time))} ${esc(w.sport)}</b>${esc(w.duration_minutes)} min${w.notes ? ` · ${esc(w.notes)}` : ""}
            </button>`,
            )
            .join("")}
          ${items.length ? "" : '<span class="cal-rest">Rest day</span>'}
        </div>`;
      })
      .join("") +
    (planned ? "" : '<div class="empty cal-empty">Nothing planned this week. Find a class above, or add your own workout.</div>');
}

async function loadWorkouts() {
  try {
    workouts = await api.listWorkouts();
    banner("");
  } catch (err) {
    banner(err.message);
    $("sched-list").innerHTML = '<div class="empty">Your schedule could not be loaded.</div>';
    return;
  }
  renderSchedule();
  renderStats();
}

// ---------- find a class ----------
function showUnderstood(query) {
  const box = $("understood");
  if (!query) {
    box.innerHTML = "";
    return;
  }
  const parts = [query.sport, query.city];
  if (query.weekday !== null && query.weekday !== undefined) parts.push(DAYS[query.weekday]);
  if (query.time_from || query.time_to) parts.push(`${query.time_from ? hhmm(query.time_from) : "any time"}–${query.time_to ? hhmm(query.time_to) : "any time"}`);
  parts.push(query.level);
  const shown = parts.filter(Boolean);
  box.innerHTML = "Understood: " + (shown.length ? shown.map((p) => `<b>${esc(p)}</b>`).join("") : "<b>any class</b>");
}

function showClasses(options, query) {
  $("results").hidden = false;
  showUnderstood(query);
  $("results-title").textContent = options.length ? `${options.length} class${options.length === 1 ? "" : "es"} for you` : "No classes found";
  $("cards").innerHTML = options.length
    ? options.map((o) => `
        <article class="card">
          <div class="when">${esc(o.day)} · ${esc(hhmm(o.start_time))}</div>
          <div class="studio">${esc(o.studio)}</div>
          <div class="addr">${esc(o.address)}, ${esc(o.city)} · ${esc(niceDay(o.date))}</div>
          <div class="tags">
            <span class="tag">${esc(o.sport)}</span>
            <span class="tag ${esc(o.intensity)}">${esc(o.intensity)}</span>
            <span class="tag">${esc(o.level)}</span>
            <span class="tag">${esc(o.duration_minutes)} min</span>
          </div>
          <div class="spots ${o.spots_left <= 3 ? "few" : ""}">${esc(o.spots_left)} spot${o.spots_left === 1 ? "" : "s"} left ${o.spots_left <= 3 ? '<span class="badge-fast">Filling fast</span>' : ""}</div>
          <button type="button" class="btn" data-book="${esc(o.class_id)}" data-studio="${esc(o.studio)}">Sign me up</button>
        </article>`).join("")
    : '<div class="empty">No classes with free spots match. Try another day, time or city, or search with filters.</div>';
  $("results").scrollIntoView({ block: "start" });
}

async function runFind(text, from = "search_box") {
  const go = $("ask-go");
  if (!text.trim()) {
    $("ask-note").textContent = "Write what you are looking for first, for example: reformer tomorrow morning in haifa.";
    $("ask-text").focus();
    return;
  }
  go.disabled = true;
  go.textContent = "Thinking...";
  try {
    const found = await api.findClasses(text);
    $("ask-note").textContent = "An AI turns your words into search filters. Only real classes are shown.";
    showClasses(found.options, found.query);
    track("class_search", { method: "ai", from, ...found.query, results: found.options.length });
  } catch (err) {
    $("ask-note").textContent = err.message;
    track("search_failed", { method: "ai", from, status: err.status });
    if (err.status === 503) {
      $("filters").hidden = false;
      $("toggle-filters").setAttribute("aria-expanded", "true");
    }
  } finally {
    go.disabled = false;
    go.textContent = "Find classes";
  }
}

async function runFilters() {
  const [from, to] = ($("f-time").value || "-").split("-");
  const filters = { sport: $("f-sport").value, city: $("f-city").value, weekday: $("f-day").value, time_from: from, time_to: to };
  try {
    const options = await api.searchClasses(filters);
    showClasses(options, null);
    track("class_search", { method: "filters", from: "filters", ...filters, results: options.length });
  } catch (err) {
    $("ask-note").textContent = err.message;
  }
}

async function book(button) {
  button.disabled = true;
  button.textContent = "Signing you up...";
  try {
    const w = await api.bookClass(button.dataset.book);
    track("class_booked", { sport: w.sport, studio: button.dataset.studio });
    toast(`You're signed up: ${w.sport} at ${button.dataset.studio}, ${niceDay(w.date)} at ${hhmm(w.start_time)}.`);
    button.textContent = "Signed up ✓";
    button.classList.add("done");
    await loadWorkouts();
  } catch (err) {
    track("booking_failed", { status: err.status });
    toast(err.message);
    button.disabled = false;
    button.textContent = "Sign me up";
  }
}

// ---------- add / edit dialog ----------
function openEditor(workout) {
  editingId = workout ? workout.id : null;
  $("editor-title").textContent = workout ? "Edit workout" : "Add a workout";
  $("e-sport").value = workout ? workout.sport : "";
  $("e-date").value = workout ? workout.date : isoToday();
  $("e-time").value = workout ? hhmm(workout.start_time) : "18:00";
  $("e-minutes").value = workout ? workout.duration_minutes : 45;
  $("e-intensity").value = workout ? workout.intensity : "medium";
  $("e-notes").value = workout ? workout.notes || "" : "";
  $("e-delete").hidden = !workout;
  $("e-error").hidden = true;
  $("editor").showModal();
  $("e-sport").focus();
}

function formError(message) {
  $("e-error").textContent = message;
  $("e-error").hidden = false;
}

async function saveEditor(event) {
  event.preventDefault();
  const body = {
    sport: $("e-sport").value.trim(),
    date: $("e-date").value,
    start_time: $("e-time").value,
    duration_minutes: Number($("e-minutes").value),
    intensity: $("e-intensity").value,
    notes: $("e-notes").value.trim() || null,
  };
  // Quick checks here; the backend still checks everything.
  if (!body.sport) return formError("Give the workout a sport.");
  if (!body.date || !body.start_time) return formError("Choose a date and a start time.");
  try {
    if (editingId === null) await api.createWorkout(body);
    else await api.updateWorkout(editingId, body);
  } catch (err) {
    return formError(err.message);
  }
  $("editor").close();
  track(editingId === null ? "workout_created" : "workout_updated", { sport: body.sport, intensity: body.intensity });
  toast(editingId === null ? `Added ${body.sport}.` : `Saved ${body.sport}.`);
  await loadWorkouts();
}

async function deleteFromEditor() {
  const button = $("e-delete");
  if (button.dataset.sure !== "1") {
    button.dataset.sure = "1";
    button.textContent = "Click again to delete";
    return;
  }
  try {
    await api.deleteWorkout(editingId);
  } catch (err) {
    return formError(err.message);
  } finally {
    button.dataset.sure = "";
    button.textContent = "Delete";
  }
  $("editor").close();
  track("workout_deleted");
  toast("Workout deleted.");
  await loadWorkouts();
}

// ---------- wiring ----------
$("ask").addEventListener("submit", (e) => {
  e.preventDefault();
  runFind($("ask-text").value);
});
$("examples").addEventListener("click", (e) => {
  const chip = e.target.closest(".chip");
  if (!chip) return;
  $("ask-text").value = chip.textContent;
  runFind(chip.textContent, "example");
});
$("toggle-filters").addEventListener("click", () => {
  const form = $("filters");
  form.hidden = !form.hidden;
  $("toggle-filters").setAttribute("aria-expanded", String(!form.hidden));
});
$("filters").addEventListener("submit", (e) => {
  e.preventDefault();
  runFilters();
});
$("cards").addEventListener("click", (e) => {
  const button = e.target.closest("[data-book]");
  if (button) book(button);
});
$("sched-list").addEventListener("click", (e) => {
  const button = e.target.closest("[data-edit]");
  if (button) openEditor(workouts.find((w) => String(w.id) === button.dataset.edit));
});
$("add").addEventListener("click", () => openEditor(null));
$("editor-form").addEventListener("submit", saveEditor);
$("e-cancel").addEventListener("click", () => $("editor").close());
$("e-delete").addEventListener("click", deleteFromEditor);
$("banner-retry").addEventListener("click", loadWorkouts);
// "Find the class that fits your day": ask the AI in words, like a person would.
document.querySelectorAll(".kind").forEach((kind) =>
  kind.addEventListener("click", () => {
    $("ask-text").value = kind.dataset.ask;
    runFind(kind.dataset.ask, "class_card");
  }),
);
// City cards: a plain search, no AI needed. The map flies to that city too.
const CITY_VIEW = { "Tel Aviv": [32.072, 34.776, 14], Jerusalem: [31.776, 35.222, 13], Haifa: [32.802, 34.995, 13] };
let map = null;

let latestCity = 0; // only the newest click may show its results

async function showCity(city, studio) {
  const mine = ++latestCity;
  try {
    let options = await api.searchClasses({ city });
    if (mine !== latestCity) return;
    if (studio) options = options.filter((o) => o.studio === studio);
    showClasses(options, { city });
    track("class_search", { method: "city", from: studio ? "map_pin" : "city_card", city, results: options.length });
    if (studio) $("results-title").textContent = `Classes at ${studio}`;
  } catch (err) {
    toast(err.message);
  }
}

document.querySelectorAll(".city").forEach((city) =>
  city.addEventListener("click", () => {
    const view = CITY_VIEW[city.dataset.city];
    if (map && view) map.flyTo([view[0], view[1]], view[2]);
    showCity(city.dataset.city);
  }),
);

$("week-prev").addEventListener("click", () => { weekOffset -= 1; renderSchedule(); });
$("week-next").addEventListener("click", () => { weekOffset += 1; renderSchedule(); });
$("week-today").addEventListener("click", () => { weekOffset = 0; renderSchedule(); });

// Photos: each [data-photo] uses its image only if the file exists in static/img/.
// Without it, the page keeps its illustration and colours.
document.querySelectorAll("[data-photo]").forEach((el) => {
  const img = new Image();
  img.onload = () => {
    el.style.backgroundImage = `url("${el.dataset.photo}")`;
    (el.closest(".art, .kind") || el).classList.add("has-photo");
  };
  img.src = el.dataset.photo;
});

// Sections fade in as you scroll to them.
const revealer = new IntersectionObserver(
  (entries) => entries.forEach((e) => e.isIntersecting && e.target.classList.add("in")),
  { threshold: 0, rootMargin: "0px 0px -8% 0px" }, // any part on screen is enough, even for tall sections
);
document.querySelectorAll(".reveal").forEach((el) => revealer.observe(el));

// The studio map (Leaflet + OpenStreetMap). Each pin opens that studio's classes.
async function initMap() {
  if (!window.L) return;
  let studios = [];
  try {
    studios = await api.loadStudios();
  } catch {
    return;
  }
  map = window.L.map("map", { scrollWheelZoom: false }).setView([32.35, 34.95], 8);
  window.L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 18,
    attribution: "&copy; OpenStreetMap contributors",
  }).addTo(map);
  for (const st of studios) {
    const pin = window.L.divIcon({ className: `pin ${st.city.replace(" ", "")}`, html: "<span></span>", iconSize: [26, 26], iconAnchor: [13, 26], popupAnchor: [0, -26] });
    const box = document.createElement("div");
    const name = document.createElement("strong");
    name.textContent = st.name;
    const where = document.createElement("div");
    where.textContent = `${st.address}, ${st.city}`;
    const go = document.createElement("button");
    go.type = "button";
    go.className = "btn small";
    go.textContent = "See classes";
    go.addEventListener("click", () => showCity(st.city, st.name));
    box.append(name, where, go);
    window.L.marker([st.lat, st.lon], { icon: pin, title: st.name, alt: st.name }).addTo(map).bindPopup(box);
  }
}
initMap();

loadWorkouts();

startAnalytics();
