// ============================================================================
// 1. CONFIG & SHARED HELPERS
// ============================================================================
const _isLocalHost = ["127.0.0.1", "localhost", ""].includes(window.location.hostname);
const API = (window.location.protocol === "file:" || (_isLocalHost && window.location.port !== "8000"))
  ? "http://127.0.0.1:8000"
  : window.location.origin;

const CITIES = [
  "Delhi", "Mumbai", "Bangalore", "Kolkata", "Hyderabad", "Chennai", "Jaipur", "Ahmedabad",
  "Pune", "Lucknow", "Visakhapatnam", "Kochi", "Goa", "Chandigarh", "Bhubaneswar", "Patna",
  "Nagpur", "Coimbatore", "Indore", "Guwahati", "Vijayawada", "Tirupati"
];
const TIMES = ["Early_Morning", "Morning", "Afternoon", "Evening", "Night", "Late_Night"];
const MAX_DAYS = 49;
const STORAGE_KEY = "aerox_travel_decisions";

let currentMode = "tourist";
let editingCarrierId = null;
let managedOwnerPhone = "";
let lastModalTrigger = null;
let trendRun = 0;

const $ = (id) => document.getElementById(id);
const digitsOnly = (val) => String(val || "").replace(/\D/g, "");
const rupee = (v) => "₹" + Math.round(v).toLocaleString("en-IN");

function isoDate(d) {
  return d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0");
}

function daysFromToday(isoString) {
  const [y, m, d] = isoString.split("-").map(Number);
  const now = new Date();
  return Math.round((new Date(y, m - 1, d) - new Date(now.getFullYear(), now.getMonth(), now.getDate())) / 86400000);
}

const formatDate = (iso, opts) => (iso ? new Date(iso + "T00:00:00").toLocaleDateString("en-IN", opts) : "");
const shortDate = (iso) => formatDate(iso, { day: "numeric", month: "short" });
const fullDate = (iso) => formatDate(iso, { weekday: "short", day: "numeric", month: "short" });

function escapeText(val) {
  return String(val ?? "").replace(/[&<>"']/g, (ch) => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;", "'": "&#39;" }[ch]
  ));
}

function showToast(msg) {
  const t = $("toast");
  t.textContent = msg;
  t.style.display = "block";
  setTimeout(() => { t.style.display = "none"; }, 3000);
}

function el(tag, props = {}, children = []) {
  const node = document.createElement(tag);
  Object.entries(props).forEach(([k, v]) => {
    if (k === "text") node.textContent = v;
    else if (k === "on") Object.entries(v).forEach(([ev, fn]) => node.addEventListener(ev, fn));
    else node.setAttribute(k, v);
  });
  children.filter(Boolean).forEach((c) => node.appendChild(c));
  return node;
}

function svgEl(tag, attrs = {}) {
  const n = document.createElementNS("http://www.w3.org/2000/svg", tag);
  Object.entries(attrs).forEach(([k, v]) => n.setAttribute(k, v));
  return n;
}

function svgLabel(text, attrs = {}) {
  const t = svgEl("text", attrs);
  t.textContent = text;
  return t;
}

function bindPhoneInput(input) {
  if (!input) return input;
  input.addEventListener("input", () => { input.value = digitsOnly(input.value).slice(0, 10); });
  return input;
}

async function withLoading(btn, busyContent, fn, asHtml = false) {
  const prev = asHtml ? btn.innerHTML : btn.textContent;
  btn.disabled = true;
  if (asHtml) btn.innerHTML = busyContent;
  else btn.textContent = busyContent;
  try {
    return await fn();
  } finally {
    btn.disabled = false;
    if (asHtml) btn.innerHTML = prev;
    else btn.textContent = prev;
  }
}

async function apiJson(path, { method = "GET", body, fallbackError = "Request failed" } = {}) {
  const opts = { method };
  if (body !== undefined) {
    opts.headers = { "Content-Type": "application/json" };
    opts.body = JSON.stringify(body);
  }
  const res = await fetch(API + path, opts);
  const data = await res.json();
  if (!res.ok) {
    const msg = typeof data.detail === "string" ? data.detail : (data.message || fallbackError);
    const err = new Error(msg);
    err.isHttp = true;
    err.data = data;
    throw err;
  }
  return data;
}

// ============================================================================
// 2. NAVIGATION, PORTALS & INITIAL FORM SETUP
// ============================================================================
function setActiveTab(tabId) {
  document.querySelectorAll(".tab-btn").forEach((b) => {
    b.classList.remove("active");
    b.removeAttribute("aria-current");
  });
  const activeTab = $(tabId);
  if (activeTab) {
    activeTab.classList.add("active");
    activeTab.setAttribute("aria-current", "page");
  }
}

function bindActivate(node, handler) {
  if (!node) return;
  node.addEventListener("click", handler);
  node.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      handler();
    }
  });
}

const PORTAL_SUITES = {
  tourist: {
    tab: "tab-tourist",
    title: "Airfare Intelligence & Tourism Suite",
    desc: "Dynamic dual-stage machine learning fare prediction, live weather forecasts, and route-path sights discovery.",
    icon: "🌴",
    pillText: "Active: Tourist Portal",
    border: "rgba(56, 189, 248, 0.4)",
    color: "var(--primary-glow)",
    tag: "Tourist Mode",
    hideId: "commuter-hub",
  },
  regular: {
    tab: "tab-regular",
    title: "Common Passenger & Commuter Portal",
    desc: "Fast, streamlined fare predictions, live weather alerts, cheapest airline comparisons, and transit pocket-saver tips.",
    icon: "💼",
    pillText: "Active: Common Passenger",
    border: "rgba(16, 185, 129, 0.4)",
    color: "#34d399",
    tag: "Common Passenger Mode",
    hideId: "stay",
  },
};

function openView(view) {
  sessionStorage.setItem("aerox_view", view);
  $("view-dashboard").hidden = view !== "dashboard";
  $("view-flight-suite").hidden = !(view === "tourist" || view === "regular");
  if ($("view-parcel")) $("view-parcel").hidden = view !== "parcel";

  const suite = PORTAL_SUITES[view];
  if (suite) {
    currentMode = view;
    $("suite-title").textContent = suite.title;
    $("suite-desc").textContent = suite.desc;
    $("mode-pill-icon").textContent = suite.icon;
    $("mode-pill-text").textContent = suite.pillText;
    $("mode-indicator-pill").style.borderColor = suite.border;
    $("mode-indicator-pill").style.color = suite.color;
    $("console-mode-tag").textContent = suite.tag;
    $(suite.hideId).hidden = true;
    setActiveTab(suite.tab);
  } else {
    setActiveTab(view === "parcel" ? "tab-parcel" : "tab-home");
  }
  window.scrollTo({ top: 0, behavior: "smooth" });
}

const showDashboard = () => openView("dashboard");
const launchTouristPortal = () => openView("tourist");
const launchRegularPortal = () => openView("regular");
const launchParcelPortal = () => openView("parcel");

(function restoreActiveView() {
  const saved = sessionStorage.getItem("aerox_view");
  if (saved === "tourist" || saved === "regular" || saved === "parcel") openView(saved);
})();

bindActivate($("box-tourist"), launchTouristPortal);
bindActivate($("box-regular"), launchRegularPortal);
bindActivate($("box-parcel"), launchParcelPortal);
bindActivate($("nav-brand"), showDashboard);
$("btn-back").addEventListener("click", showDashboard);
$("btn-back-parcel").addEventListener("click", showDashboard);
$("tab-home").addEventListener("click", showDashboard);
$("tab-tourist").addEventListener("click", launchTouristPortal);
$("tab-regular").addEventListener("click", launchRegularPortal);
$("tab-parcel").addEventListener("click", launchParcelPortal);

function fillSelect(selectEl, values, selected) {
  values.forEach((v) => {
    const o = document.createElement("option");
    o.value = v;
    o.textContent = v.replace(/_/g, " ");
    if (v === selected) o.selected = true;
    selectEl.appendChild(o);
  });
}

fillSelect($("source"), CITIES, "Delhi");
fillSelect($("dest"), CITIES, "Mumbai");
fillSelect($("dep"), TIMES, "Morning");
fillSelect($("arr"), TIMES, "Afternoon");
fillSelect($("parcel-source"), CITIES, "Hyderabad");
fillSelect($("parcel-dest"), CITIES, "Delhi");
fillSelect($("crud-source"), CITIES, "Hyderabad");
fillSelect($("crud-dest"), CITIES, "Delhi");

(function setupDates() {
  const today = new Date();
  const addDays = (n) => { const d = new Date(today); d.setDate(d.getDate() + n); return isoDate(d); };
  const input = $("travel-date");
  input.min = addDays(1);
  input.max = addDays(MAX_DAYS);
  input.value = addDays(15);
  if ($("parcel-date")) $("parcel-date").min = isoDate(today);
  if ($("crud-date")) $("crud-date").min = isoDate(today);
})();

// ============================================================================
// 3. SKYRELAY PARCEL CARRIER PORTAL & CRUD MODAL
// ============================================================================
function ensureOption(selectEl, value) {
  if (!value) return;
  if (!Array.from(selectEl.options).some((o) => o.value === value)) {
    selectEl.appendChild(el("option", { value, text: value.replace(/_/g, " ") }));
  }
  selectEl.value = value;
}

function setParcelNotice({ icon = "", title = "", subtitle = "", tone = "default" }) {
  const box = $("parcel-results");
  if (tone === "error") {
    box.innerHTML = `<div style="text-align:center;padding:30px;background:rgba(239,68,68,0.15);border:1px solid rgba(239,68,68,0.4);border-radius:16px;color:#fca5a5;">${title}</div>`;
    return;
  }
  if (tone === "loading") {
    const border = subtitle ? "rgba(245,158,11,0.2)" : "rgba(56,189,248,0.25)";
    const color = subtitle ? "#fbbf24" : "#7dd3fc";
    box.innerHTML = `<div style="text-align:center;padding:30px;color:var(--text-muted);background:rgba(14,25,44,0.6);border-radius:16px;border:1px solid ${border};"><p style="font-size:1.15rem;color:${color};font-weight:600;margin-bottom:6px;"><span class="air-courier-mini-jet">✈</span> ${title}</p>${subtitle ? `<small style="color:var(--text-muted);">${subtitle}</small>` : ""}</div>`;
    return;
  }
  box.innerHTML = `<div style="text-align:center;padding:40px 20px;background:rgba(14,25,44,0.7);border:1px solid rgba(255,255,255,0.1);border-radius:16px;"><div style="font-size:2.5rem;margin-bottom:12px;">${icon}</div><h4 style="color:#fff;margin-bottom:8px;font-size:1.2rem;">${title}</h4><p style="color:var(--text-muted);font-size:0.95rem;max-width:520px;margin:0 auto;line-height:1.5;">${subtitle}</p></div>`;
}

function openCarrierModal(carrier = null) {
  lastModalTrigger = document.activeElement;
  editingCarrierId = carrier ? carrier.id : null;
  $("carrier-modal-title").textContent = carrier
    ? `✏️ Update Your Carrier Listing (#${carrier.id})`
    : "➕ Offer Baggage Space (Register as Carrier)";
  $("btn-crud-save").textContent = carrier ? "Save Changes" : "Register Carrier";

  $("crud-name").value = carrier ? (carrier.name || "") : "";
  $("crud-phone").value = carrier ? digitsOnly(carrier.phone).slice(0, 10) : managedOwnerPhone;
  ensureOption($("crud-source"), carrier ? carrier.source_city : $("parcel-source").value);
  ensureOption($("crud-dest"), carrier ? carrier.destination_city : $("parcel-dest").value);
  $("crud-date").value = carrier ? (carrier.travel_date || "") : ($("parcel-date").value || isoDate(new Date()));
  ensureOption($("crud-weight"), carrier ? (carrier.max_weight || "2 kg") : "2 kg");
  $("crud-airline").value = carrier ? (carrier.airline || "") : "";
  $("crud-flight").value = carrier ? (carrier.flight || "") : "";

  $("carrier-crud-modal").hidden = false;
  $("crud-name").focus();
}

function closeCarrierModal() {
  $("carrier-crud-modal").hidden = true;
  editingCarrierId = null;
  if (lastModalTrigger && typeof lastModalTrigger.focus === "function") {
    lastModalTrigger.focus();
    lastModalTrigger = null;
  }
}

bindPhoneInput($("crud-phone"));
bindPhoneInput($("manage-phone-input"));
$("btn-crud-close-x").addEventListener("click", closeCarrierModal);
$("btn-crud-cancel").addEventListener("click", closeCarrierModal);
$("carrier-crud-modal").addEventListener("click", (e) => { if (e.target === $("carrier-crud-modal")) closeCarrierModal(); });
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !$("carrier-crud-modal").hidden) closeCarrierModal(); });

async function saveCarrierModal() {
  const name = $("crud-name").value.trim();
  const phone = digitsOnly($("crud-phone").value.trim());
  const source_city = $("crud-source").value;
  const destination_city = $("crud-dest").value;
  const travel_date = $("crud-date").value;
  const max_weight = $("crud-weight").value;
  const airline = $("crud-airline").value.trim() || "N/A";
  const flight = $("crud-flight").value.trim() || "N/A";

  if (!name) { showToast("⚠️ Please enter Traveler Name!"); $("crud-name").focus(); return; }
  if (phone.length !== 10) { showToast("⚠️ Phone number must be exactly 10 digits!"); $("crud-phone").focus(); return; }
  if (source_city === destination_city) { showToast("⚠️ Source and Destination must be different!"); return; }
  if (!travel_date) { showToast("⚠️ Please select a Travel Date!"); $("crud-date").focus(); return; }

  const isEdit = editingCarrierId !== null;
  const endpoint = isEdit
    ? `/update-carrier/${editingCarrierId}?owner_phone=${encodeURIComponent(managedOwnerPhone)}`
    : "/register-carrier";

  await withLoading($("btn-crud-save"), isEdit ? "Updating..." : "Saving...", async () => {
    try {
      await apiJson(endpoint, {
        method: isEdit ? "PUT" : "POST",
        body: { name, phone, source_city, destination_city, travel_date, airline, flight, max_weight },
        fallbackError: "Save failed",
      });
      managedOwnerPhone = phone;
      $("manage-phone-input").value = phone;
      showToast(isEdit ? "✅ Your carrier listing was updated!" : "🎉 Registered as Parcel Carrier!");
      closeCarrierModal();
      $("parcel-manage-box").hidden = false;
      await loadMyListings();
    } catch (err) {
      showToast("❌ " + err.message);
    }
  });
}

async function deleteCarrierById(carrier) {
  if (!confirm(`Cancel and remove your listing (${carrier.source_city} -> ${carrier.destination_city} on ${carrier.travel_date})?`)) return;
  try {
    await apiJson(`/delete-carrier/${carrier.id}?owner_phone=${encodeURIComponent(managedOwnerPhone)}`, {
      method: "DELETE",
      fallbackError: "Delete failed",
    });
    showToast("🗑️ Your carrier listing was cancelled.");
    await loadMyListings();
  } catch (err) {
    showToast("❌ Delete failed: " + err.message);
  }
}

function renderCarrierCards(carriers, summaryTitle, allowManage = false) {
  const resultsContainer = $("parcel-results");
  resultsContainer.innerHTML = "";

  const header = el("div", {
    style: "display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px; margin-bottom:14px; color:#cbd5e1; font-size:0.95rem;"
  });
  header.innerHTML = `<span>${escapeText(summaryTitle)}</span><span style="color:#fbbf24; font-weight:700;">${carriers.length} Active Flyer${carriers.length === 1 ? "" : "s"}</span>`;
  resultsContainer.appendChild(header);

  carriers.forEach((c) => {
    const card = el("div", { class: "carrier-card" });
    const waMsg = encodeURIComponent(`Hi ${c.name}, I saw your SkyRelay flyer courier listing for the ${c.source_city} to ${c.destination_city} flight (${c.airline || "Flight"} on ${c.travel_date}). I would like to send a parcel/document with you. Can we discuss the details?`);
    const waLink = `https://wa.me/91${digitsOnly(c.phone)}?text=${waMsg}`;

    const actionsHtml = allowManage
      ? `<button type="button" class="carrier-crud-btn carrier-crud-edit">✏️ Edit</button>
         <button type="button" class="carrier-crud-btn carrier-crud-delete">🗑️ Cancel</button>`
      : `<a href="${waLink}" target="_blank" rel="noopener" class="carrier-whatsapp-btn"><span>💬</span> Connect on WhatsApp</a>
         <a href="tel:${escapeText(c.phone)}" style="padding: 12px 16px; background: rgba(255,255,255,0.08); border: 1px solid rgba(255,255,255,0.2); border-radius: 12px; color: #fff; text-decoration: none; font-weight: 600; display: inline-flex; align-items: center; gap: 6px;"><span>📞</span> Call</a>`;

    const idBadge = allowManage
      ? `<span style="font-size: 0.72rem; background: rgba(245,158,11,0.18); border: 1px solid rgba(245,158,11,0.45); color: #fbbf24; padding: 2px 8px; border-radius: 6px; font-weight: 600;">#${escapeText(c.id)}</span>`
      : "";

    card.innerHTML = `
      <div class="carrier-info">
        <h3><span>👤</span> ${escapeText(c.name)} ${idBadge} <span style="font-size: 0.75rem; background: rgba(16,185,129,0.2); border: 1px solid rgba(16,185,129,0.5); color: #34d399; padding: 3px 8px; border-radius: 6px; font-weight: normal;">● Verified Flight Traveler</span> <span class="skyrelay-air-tag"><span class="air-courier-mini-jet">✈</span> In-Flight Courier</span></h3>
        <div class="carrier-meta">
          <span>✈️ <b>${escapeText(c.airline || "Airline")}</b> (${escapeText(c.flight || "Flight")})</span>
          <span>📅 Travel Date: <b>${escapeText(c.travel_date)}</b></span>
          <span>📍 <b>${escapeText(c.source_city)} ➔ ${escapeText(c.destination_city)}</b></span>
          <span style="color: #fbbf24;">⚖️ Baggage Space: <b>${escapeText(c.max_weight || "1-2 kg")}</b></span>
        </div>
      </div>
      <div style="display: flex; gap: 10px; align-items: center; flex-wrap: wrap;">${actionsHtml}</div>
    `;
    if (allowManage) {
      card.querySelector(".carrier-crud-edit").addEventListener("click", () => openCarrierModal(c));
      card.querySelector(".carrier-crud-delete").addEventListener("click", () => deleteCarrierById(c));
    }
    resultsContainer.appendChild(card);
  });
}

async function loadMyListings() {
  const phone = digitsOnly($("manage-phone-input").value.trim());
  if (phone.length !== 10) {
    showToast("⚠️ Please enter your 10-digit registered phone number!");
    $("manage-phone-input").focus();
    return;
  }
  managedOwnerPhone = phone;
  setParcelNotice({ title: "Loading your registered listings...", tone: "loading" });

  try {
    const data = await apiJson(`/my-listings?phone=${encodeURIComponent(phone)}`, { fallbackError: "Server error" });
    const carriers = data.carriers || [];
    if (!carriers.length) {
      setParcelNotice({
        icon: "📭",
        title: `No Active Listings Found for ${escapeText(phone)}`,
        subtitle: "No upcoming carrier listings match this phone number. Click <b>➕ Offer Baggage Space</b> to register one!",
      });
      return;
    }
    renderCarrierCards(carriers, `🔐 Your Active Carrier Listings (${phone})`, true);
  } catch (err) {
    setParcelNotice({ title: `⚠️ Failed to load your listings: ${escapeText(err.message)}`, tone: "error" });
  }
}

async function searchCarriers() {
  $("parcel-manage-box").hidden = true;
  const src = $("parcel-source").value;
  const dst = $("parcel-dest").value;
  const dateVal = $("parcel-date").value;

  if (src === dst) { showToast("Source and Destination must be different cities!"); return; }
  if (!dateVal) { showToast("⚠️ Please select a Travel Date!"); $("parcel-date").focus(); return; }

  setParcelNotice({
    title: "Finding available flight travelers...",
    subtitle: `Route: <b>${escapeText(src)}</b> ➔ <b>${escapeText(dst)}</b> | Date: <b>${escapeText(dateVal)}</b>`,
    tone: "loading",
  });

  try {
    const data = await apiJson(
      `/find-carriers?source=${encodeURIComponent(src)}&destination=${encodeURIComponent(dst)}&travel_date=${encodeURIComponent(dateVal)}`,
      { fallbackError: "Server error" }
    );
    const carriers = data.carriers || [];
    if (!carriers.length) {
      setParcelNotice({
        icon: "📭",
        title: `No Active Carriers Found for ${escapeText(dateVal)}`,
        subtitle: `No flight travelers are currently registered to carry parcels from <b>${escapeText(src)}</b> to <b>${escapeText(dst)}</b> on <b>${escapeText(dateVal)}</b>. Please check back later or try selecting a different date!`,
      });
      return;
    }
    renderCarrierCards(carriers, `🔍 Matching Flyers: ${src} ➔ ${dst} (${dateVal})`, false);
  } catch (err) {
    setParcelNotice({
      title: `⚠️ Carrier search failed: ${escapeText(err.message)}. Please check if the backend server is running.`,
      tone: "error",
    });
  }
}

$("btn-search-parcel").addEventListener("click", searchCarriers);
$("btn-manage-carriers").addEventListener("click", () => {
  const box = $("parcel-manage-box");
  box.hidden = !box.hidden;
  if (!box.hidden) $("manage-phone-input").focus();
});
$("btn-close-manage").addEventListener("click", () => { $("parcel-manage-box").hidden = true; });
$("btn-load-my-listings").addEventListener("click", loadMyListings);
$("btn-open-create-carrier").addEventListener("click", () => openCarrierModal(null));
$("btn-crud-save").addEventListener("click", saveCarrierModal);

// ============================================================================
// 4. FLIGHT FARE ESTIMATION & 3D BOARDING PASS
// ============================================================================
function hideResultPanels() {
  ["stay", "compare", "trend", "weather", "commuter-hub"].forEach((id) => { $(id).hidden = true; });
}

function showError(message) {
  $("result").replaceChildren(el("div", { class: "error-box", role: "alert", text: message }));
  hideResultPanels();
}

async function estimate() {
  hideResultPanels();
  const picked = $("travel-date").value;
  const daysLeft = picked ? daysFromToday(picked) : NaN;
  if (!(daysLeft >= 1 && daysLeft <= MAX_DAYS)) {
    showError("Please pick a travel date between tomorrow and " + MAX_DAYS + " days from today.");
    return;
  }

  const body = {
    airline: $("airline").value,
    source_city: $("source").value,
    departure_time: $("dep").value,
    stops: $("stops").value,
    arrival_time: $("arr").value,
    destination_city: $("dest").value,
    class: $("cls").value,
    days_left: daysLeft,
  };

  await withLoading($("go"), '<span class="jet-takeoff-icon">✈</span> Estimating Fare & Flight Intel...', async () => {
    try {
      const data = await apiJson("/predict", { method: "POST", body, fallbackError: "Please verify your input fields." });
      renderTicket(body, data);
      loadTrend(body);
      loadWeather(body.destination_city, picked);
      if (currentMode === "regular") $("commuter-hub").hidden = false;
    } catch (err) {
      showError(err.isHttp
        ? err.message
        : "Could not connect to FastAPI server. Ensure uvicorn is running: uvicorn backend.main:app --reload");
    }
  }, true);
}

function renderTicket(body, data) {
  const hours = data.predicted_duration ?? data.duration;
  const top = el("div", { class: "ticket-top" }, [
    el("div", { class: "ticket-route" }, [
      el("div", { class: "city-box" }, [el("div", { class: "city-code", text: body.source_city }), el("small", { text: "ORIGIN" })]),
      el("div", { class: "flight-path" }),
      el("div", { class: "city-box", style: "text-align: right;" }, [el("div", { class: "city-code", text: body.destination_city }), el("small", { text: "DESTINATION" })]),
    ]),
    el("div", { class: "ticket-meta-pills" }, [
      el("span", { class: "meta-tag", text: "✈ " + body.airline.replace(/_/g, " ") + " " + data.flight }),
      el("span", { class: "meta-tag", text: "💺 " + body.class }),
      el("span", { class: "meta-tag", text: "⏱ " + (hours ? Number(hours).toFixed(1) + " hrs" : "Direct") }),
      el("span", { class: "meta-tag", text: "📏 " + data.distance_km.toLocaleString("en-IN") + " km" }),
    ]),
  ]);

  const compareBtn = el("button", {
    type: "button", class: "secondary-btn", text: "📊 Compare All Airlines on this Route",
    on: { click: () => compareAirlines(body, compareBtn) },
  });

  const modeBtn = currentMode === "tourist"
    ? el("button", {
        type: "button", class: "secondary-btn", text: "🏨 Explore Stays & Sights in " + body.destination_city,
        on: { click: () => loadStay(body.source_city, body.destination_city, modeBtn) },
      })
    : el("button", {
        type: "button", class: "secondary-btn",
        style: "border-color: rgba(16, 185, 129, 0.4); color: #34d399;",
        text: "💼 View Commuter Pocket-Saver & Transit Tips",
        on: { click: () => { $("commuter-hub").hidden = false; $("commuter-hub").scrollIntoView({ behavior: "smooth", block: "start" }); } },
      });

  const bottom = el("div", { class: "ticket-bottom" }, [
    el("div", { class: "price-row" }, [
      el("div", { class: "price-label" }, [el("small", { text: "ESTIMATED TOTAL FARE" }), el("div", { class: "price", text: rupee(data.predicted_price) })]),
      el("span", { class: "confidence-badge " + data.confidence, text: data.confidence + " Confidence" }),
    ]),
    el("p", { class: "ticket-note", text: data.message }),
    compareBtn,
    modeBtn,
  ]);

  const ticket = el("div", { class: "ticket" }, [top, el("div", { class: "tear-line" }), bottom]);
  $("result").replaceChildren(ticket, createDecisionCard(body, data, ticket));
  attachTicket3DEffect(ticket);
}

function attachTicket3DEffect(ticket) {
  const sheen = el("div", { class: "sheen" });
  ticket.appendChild(sheen);

  ticket.addEventListener("mousemove", (e) => {
    const rect = ticket.getBoundingClientRect();
    const rx = -(((e.clientY - rect.top - rect.height / 2) / (rect.height / 2)) * 8);
    const ry = ((e.clientX - rect.left - rect.width / 2) / (rect.width / 2)) * 8;
    ticket.style.transform = `perspective(1000px) rotateX(${rx.toFixed(2)}deg) rotateY(${ry.toFixed(2)}deg) scale3d(1.025, 1.025, 1.025)`;
    sheen.style.background = `radial-gradient(circle at ${e.clientX - rect.left}px ${e.clientY - rect.top}px, rgba(255, 255, 255, 0.35) 0%, rgba(255, 255, 255, 0) 65%)`;
  });

  ticket.addEventListener("mouseleave", () => {
    ticket.style.transform = "perspective(1000px) rotateX(0deg) rotateY(0deg) scale3d(1, 1, 1)";
    sheen.style.background = "transparent";
  });
}

// ============================================================================
// 5. TRIP DECISIONS (LOCALSTORAGE) & CARRIER OPT-IN
// ============================================================================
function getSavedTrips() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    const trips = JSON.parse(raw);
    const todayStr = isoDate(new Date());
    const validTrips = trips.filter((t) => t.date && t.date >= todayStr);
    if (validTrips.length !== trips.length) localStorage.setItem(STORAGE_KEY, JSON.stringify(validTrips));
    return validTrips;
  } catch (e) {
    return [];
  }
}

function saveFlightDecision(record) {
  try {
    const trips = getSavedTrips().filter((t) => t.id !== record.id);
    trips.unshift(record);
    localStorage.setItem(STORAGE_KEY, JSON.stringify(trips));
  } catch (e) {
    console.warn("Could not save to localStorage:", e);
  }
}

function removeSavedTrip(id) {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(getSavedTrips().filter((t) => t.id !== id)));
  } catch (e) {
    console.warn("Could not remove from localStorage:", e);
  }
}

function undoDecisionBtn(flightId, body, data, ticket, label = "Change Decision", padding = "6px 12px", fontSize = "0.82rem") {
  return el("button", {
    type: "button",
    style: `background: transparent; border: 1px solid rgba(244, 63, 94, 0.4); color: #f43f5e; padding: ${padding}; border-radius: 8px; font-size: ${fontSize}; cursor: pointer;`,
    text: label,
    on: {
      click: () => {
        removeSavedTrip(flightId);
        $("result").replaceChildren(ticket, createDecisionCard(body, data, ticket));
      },
    },
  });
}

function renderCarrierOptIn(card, body, data, flightId, ticket) {
  const phoneInput = bindPhoneInput(el("input", {
    id: "carrier-phone", type: "tel", placeholder: "e.g. 9876543210", maxlength: "10", value: "",
  }));

  const weightSelect = el("select", { id: "carrier-weight" },
    ["1 kg (Documents / Books)", "2 kg (Small Parcel)", "5 kg (Medium Bag Space)"].map((w) =>
      el("option", { value: w.split(" ").slice(0, 2).join(" "), text: w })
    )
  );

  const regBtn = el("button", {
    type: "button", class: "action-btn",
    style: "padding: 12px 14px; font-size: 0.95rem;",
    text: "🚀 Register as Parcel Carrier",
    on: {
      click: async (e) => {
        if (e) { e.preventDefault(); e.stopPropagation(); }
        const name = $("carrier-name").value.trim();
        const phone = digitsOnly($("carrier-phone").value.trim());
        const maxWeight = $("carrier-weight").value;

        if (!name) { showToast("Please enter your Name!"); return; }
        if (phone.length !== 10) { showToast("⚠️ Phone number must be exactly 10 digits!"); $("carrier-phone").focus(); return; }

        regBtn.disabled = true;
        regBtn.textContent = "Registering...";
        try {
          await apiJson("/register-carrier", {
            method: "POST",
            body: {
              name, phone,
              source_city: body.source_city,
              destination_city: body.destination_city,
              travel_date: $("travel-date").value,
              airline: body.airline,
              flight: data.flight,
              max_weight: maxWeight,
            },
            fallbackError: "Registration failed",
          });
          showToast("🎉 Registered as Parcel Carrier!");
          card.replaceChildren(
            el("div", { style: "padding: 8px 0;" }, [
              el("div", { style: "display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 10px;" }, [
                el("div", {}, [
                  el("span", { style: "color: #34d399; font-weight: 700; font-size: 1.1rem; display: block;", text: "🎉 You are Registered as a Parcel Carrier!" }),
                  el("p", { style: "color: #cbd5e1; font-size: 0.9rem; margin-top: 4px;", text: `${name} • ${body.source_city} ➔ ${body.destination_city} (${$("travel-date").value})` }),
                  el("small", { style: "color: var(--text-muted); display: block; margin-top: 2px;", text: `Available Space: ${maxWeight} • Contact: ${phone}` }),
                ]),
                el("div", { style: "display: flex; gap: 8px; flex-wrap: wrap;" }, [
                  el("button", {
                    type: "button",
                    style: "background: rgba(245, 158, 11, 0.2); border: 1px solid rgba(245, 158, 11, 0.5); color: #fbbf24; padding: 6px 12px; border-radius: 8px; font-size: 0.82rem; cursor: pointer;",
                    text: "⚡ View in SkyRelay",
                    on: {
                      click: () => {
                        launchParcelPortal();
                        $("parcel-source").value = body.source_city;
                        $("parcel-dest").value = body.destination_city;
                        $("parcel-date").value = $("travel-date").value;
                        searchCarriers();
                      },
                    },
                  }),
                  undoDecisionBtn(flightId, body, data, ticket),
                ]),
              ]),
            ])
          );
        } catch (err) {
          showToast("Registration error: " + err.message);
          regBtn.disabled = false;
          regBtn.textContent = "🚀 Register as Parcel Carrier";
        }
      },
    },
  });

  const skipBtn = el("button", {
    type: "button", class: "secondary-btn",
    style: "margin: 0; padding: 12px 14px; font-size: 0.9rem;",
    text: "No Thanks, Just Flying",
    on: {
      click: () => {
        card.replaceChildren(
          el("div", { style: "display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 10px; padding: 6px 0;" }, [
            el("div", {}, [
              el("span", { style: "color: #34d399; font-weight: 700; font-size: 1.05rem;", text: "🎉 Saved as Your Planned Flight!" }),
              el("p", { style: "color: var(--text-muted); font-size: 0.88rem; margin-top: 4px;", text: "Saved in your Travel Records. Not registered as a parcel carrier." }),
            ]),
            undoDecisionBtn(flightId, body, data, ticket, "Change"),
          ])
        );
      },
    },
  });

  card.replaceChildren(
    el("div", { style: "padding: 4px 0;" }, [
      el("div", { style: "display: flex; align-items: center; justify-content: space-between; margin-bottom: 12px; border-bottom: 1px solid rgba(255,255,255,0.08); padding-bottom: 8px;" }, [
        el("span", { style: "color: #34d399; font-weight: 700; font-size: 1.05rem;", text: "✓ Flight Marked as Planned!" }),
        el("span", { class: "meta-tag", style: "border-color: rgba(56, 189, 248, 0.4); color: var(--primary-glow);", text: "P2P Air Courier" }),
      ]),
      el("div", { style: "background: rgba(8, 20, 36, 0.7); border: 1px solid rgba(56, 189, 248, 0.25); border-radius: 12px; padding: 14px 16px; margin-bottom: 14px;" }, [
        el("strong", { style: "color: #fff; font-size: 1.05rem; display: block; margin-bottom: 4px;", text: "📦 Want to carry a small parcel & earn/help on this route?" }),
        el("p", { style: "color: var(--text-muted); font-size: 0.88rem; line-height: 1.45;", text: `If you have spare baggage space, people wanting to send urgent documents or parcels to ${body.destination_city} can connect with you.` }),
      ]),
      el("div", { class: "grid2" }, [
        el("div", { class: "field", style: "margin-bottom: 12px;" }, [el("label", { text: "Your Name" }), el("input", { id: "carrier-name", type: "text", placeholder: "e.g. Ramesh", value: "" })]),
        el("div", { class: "field", style: "margin-bottom: 12px;" }, [el("label", { text: "WhatsApp / Phone Number (10 digits)" }), phoneInput]),
      ]),
      el("div", { class: "field", style: "margin-bottom: 16px;" }, [el("label", { text: "Available Luggage Space to Offer" }), weightSelect]),
      el("div", { style: "display: grid; grid-template-columns: 1.4fr 1fr; gap: 12px;" }, [regBtn, skipBtn]),
    ])
  );
}

function createDecisionCard(body, data, ticket) {
  const card = el("div", {
    class: "decision-card",
    style: "margin-top: 20px; background: linear-gradient(135deg, rgba(16, 34, 60, 0.9) 0%, rgba(10, 22, 42, 0.95) 100%); border: 1px solid rgba(56, 189, 248, 0.35); border-radius: 16px; padding: 20px; box-shadow: 0 10px 25px rgba(0,0,0,0.4);"
  });

  const flightId = `${body.source_city}_${body.destination_city}_${body.airline}_${$("travel-date").value}`;
  const existing = getSavedTrips().find((t) => t.id === flightId);

  if (existing && existing.decision === "yes") {
    card.replaceChildren(
      el("div", { style: "display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 12px;" }, [
        el("div", {}, [
          el("span", { style: "color: #34d399; font-weight: 700; font-size: 1.05rem;", text: "✓ You marked this flight as Planned! 🎉" }),
          el("p", { style: "color: var(--text-muted); font-size: 0.88rem; margin-top: 4px;", text: "Saved in your device storage and ready for your future trips box." }),
        ]),
        undoDecisionBtn(flightId, body, data, ticket, "Change Decision", "8px 14px", "0.84rem"),
      ])
    );
    return card;
  }

  const recordDecision = (decision) => saveFlightDecision({
    id: flightId,
    source: body.source_city,
    destination: body.destination_city,
    airline: body.airline,
    flight: data.flight,
    class: body.class,
    date: $("travel-date").value,
    price: Math.round(data.predicted_price),
    duration: data.predicted_duration ?? data.duration,
    decision,
    timestamp: new Date().toISOString(),
  });

  card.replaceChildren(
    el("div", { style: "margin-bottom: 14px;" }, [
      el("strong", { style: "color: #fff; font-size: 1.15rem; display: block;", text: "🎯 Are you planning to take this flight?" }),
      el("p", { style: "color: var(--text-muted); font-size: 0.88rem; margin-top: 3px;", text: "Choose an option below to plan your trip or earn by carrying parcels." }),
    ]),
    el("div", { style: "display: grid; grid-template-columns: 1fr 1fr; gap: 14px;" }, [
      el("button", {
        type: "button",
        style: "padding: 13px; border: 0; border-radius: 12px; background: linear-gradient(180deg, #10b981 0%, #059669 100%); color: #fff; font-weight: 700; cursor: pointer; box-shadow: 0 4px 0 #047857; transition: all 0.15s ease;",
        text: "✅ Yes, I'll take this",
        on: {
          click: () => {
            recordDecision("yes");
            showToast("🎉 Flight marked as planned!");
            renderCarrierOptIn(card, body, data, flightId, ticket);
          },
        },
      }),
      el("button", {
        type: "button",
        style: "padding: 13px; border: 1px solid rgba(255,255,255,0.15); border-radius: 12px; background: rgba(255,255,255,0.06); color: var(--text-muted); font-weight: 600; cursor: pointer; transition: all 0.15s ease;",
        text: "❌ No, Just checking",
        on: {
          click: () => {
            recordDecision("no");
            showToast("Noted! Marked as checked only.");
            card.replaceChildren(el("div", { style: "text-align: center; padding: 6px 0;" }, [
              el("span", { style: "color: var(--text-muted); font-weight: 600; font-size: 0.95rem;", text: "Got it! Recorded as price checking only." }),
            ]));
          },
        },
      }),
    ])
  );
  return card;
}

// ============================================================================
// 6. WEATHER, AIRLINE COMPARISON, TOURISM & FESTIVALS
// ============================================================================
async function loadWeather(city, travelDate) {
  const box = $("weather");
  box.hidden = false;
  box.replaceChildren(el("p", { style: "color: var(--text-muted);", text: "Syncing live meteorological telemetry for " + city + "..." }));

  try {
    const data = await apiJson(`/weather?city=${encodeURIComponent(city)}&travel_date=${travelDate}`, { fallbackError: "Failed to load" });
    if (data.status === "error") throw new Error(data.message || "Failed to load");

    const tempDisplay = (data.temp_max !== "N/A") ? `${data.temp_max}°C / ${data.temp_min}°C` : "Pleasant";
    box.replaceChildren(
      el("div", { class: "weather-top" }, [
        el("h2", { style: "font-size: 1.35rem; color: #fff;", text: `Destination Weather Intelligence (${data.city})` }),
        el("span", { class: "meta-tag", text: data.forecast_type }),
      ]),
      el("div", { class: "weather-temp-row" }, [
        el("div", { class: "weather-temp-val" }, [
          el("span", { class: "weather-icon-3d", text: data.icon }),
          el("span", { text: tempDisplay }),
          el("span", { style: "font-size: 1.1rem; color: var(--text-muted); font-weight: normal; margin-left: 6px;", text: data.condition }),
        ]),
        el("div", { class: "weather-chips" }, [
          el("span", { class: "weather-chip", text: "🌧️ Rain Probability: " + data.rain_chance }),
          el("span", { class: "weather-chip", text: "📅 Travel Date: " + data.date }),
        ]),
      ]),
      el("div", { class: "weather-tip-box" }, [
        el("strong", { style: "color: var(--cyan);", text: "Flight & Travel Advisory: " }),
        el("span", { text: data.advice }),
      ])
    );
  } catch (err) {
    box.replaceChildren(el("p", {
      class: "ticket-note",
      text: err.isHttp ? `Weather report unavailable: ${err.message}` : "Could not fetch live weather data.",
    }));
  }
}

async function compareAirlines(body, btn) {
  const box = $("compare");
  await withLoading(btn, "Comparing All Airlines...", async () => {
    try {
      const data = await apiJson("/compare-airlines", {
        method: "POST",
        body: {
          source_city: body.source_city,
          destination_city: body.destination_city,
          departure_time: body.departure_time,
          stops: body.stops,
          arrival_time: body.arrival_time,
          class: body.class,
          days_left: body.days_left,
        },
        fallbackError: "Could not compare airlines.",
      });

      const highest = Math.max(...data.airlines.map((a) => a.price));
      const rows = data.airlines.map((a, i) => {
        const fill = el("div", { class: "progress-bar-fill" });
        fill.style.width = Math.round((a.price / highest) * 100) + "%";
        return el("div", { class: "airline-item" }, [
          el("div", { class: "airline-row-head" }, [
            el("div", { class: "airline-name" }, [
              el("span", { text: a.airline.replace(/_/g, " ") }),
              i === 0 && el("span", { class: "confidence-badge High", style: "padding: 2px 8px; font-size: 0.72rem;", text: "Lowest Fare" }),
            ]),
            el("div", { class: "airline-price", text: rupee(a.price) }),
          ]),
          el("div", { class: "progress-bar-bg" }, [fill]),
          el("small", { style: "color: var(--text-dim);", text: `Flight ${a.flight} • Est. Duration: ${a.duration.toFixed(1)} hrs` }),
        ]);
      });

      box.replaceChildren(
        el("div", { class: "panel-header" }, [
          el("h2", { text: "📊 Airline Fare Comparison" }),
          el("span", { class: "meta-tag", text: data.airlines.length + " Airlines Evaluated" }),
        ]),
        ...rows,
        el("p", { class: "ticket-note", text: data.message })
      );
      box.hidden = false;
      box.scrollIntoView({ behavior: "smooth", block: "start" });
    } catch (err) {
      box.replaceChildren(el("div", { class: "error-box", role: "alert", text: err.message }));
      box.hidden = false;
    }
  });
}

function listBlock(title, items, emptyText) {
  const block = el("div", {}, [el("h3", { style: "color: #fff; margin-bottom: 12px; font-size: 1.1rem;", text: title })]);
  if (!items.length) block.appendChild(el("p", { class: "ticket-note", text: emptyText }));
  items.forEach((p) => {
    block.appendChild(el("div", { class: "place-card" }, [
      el("a", {
        href: `https://www.openstreetmap.org/?mlat=${p.lat}&mlon=${p.lon}#map=17/${p.lat}/${p.lon}`,
        target: "_blank", rel: "noopener", text: p.name,
      }),
      el("small", { text: `${p.type ? p.type + " • " : ""}${p.distance_km} km from city center` }),
    ]));
  });
  return block;
}

function routeBlock(route) {
  const box = el("div", { style: "margin-top: 24px; padding-top: 18px; border-top: 1px solid rgba(255, 255, 255, 0.08);" }, [
    el("h3", { style: "color: var(--cyan); margin-bottom: 10px; font-size: 1.15rem;", text: "🔭 Sights Visible Along Your Air Corridor" }),
  ]);
  if (!route.cities.length && !route.rivers.length) {
    box.appendChild(el("p", { class: "ticket-note", text: "No prominent geographic landmarks identified along this air vector." }));
    return box;
  }
  route.cities.forEach((c) => {
    box.appendChild(el("div", { class: "place-card" }, [
      el("span", { style: "color: #fff; font-weight: 600;", text: "🏙️ " + c.name }),
      el("small", { text: ` (~${c.km_from_start} km after takeoff)` }),
    ]));
  });
  if (route.rivers.length) {
    box.appendChild(el("p", { class: "ticket-note", style: "color: var(--primary-glow); margin: 10px 0;", text: "🌊 Rivers crossed along flight line: " + route.rivers.join(", ") }));
  }
  box.appendChild(el("p", { class: "ticket-note", text: "Visual sightlines subject to cruising altitude, cloud coverage, and seating orientation." }));
  return box;
}

async function loadStay(source, city, btn) {
  const stay = $("stay");
  await withLoading(btn, "Querying OpenStreetMap telemetry...", async () => {
    try {
      const data = await apiJson(`/tourism?city=${encodeURIComponent(city)}`, { fallbackError: "Could not load places." });
      const parts = [
        el("div", { class: "panel-header" }, [
          el("h2", { text: `🏨 Destination Explorer & Accommodations (${data.city})` }),
          el("span", { class: "meta-tag", text: data.source === "curated_fallback" ? "Curated City Guide" : "OpenStreetMap Engine" }),
        ]),
        el("div", { class: "cols2" }, [
          listBlock("Hotels & Guest Lodgings", data.hotels, "No hotels found in the immediate 5km radius."),
          listBlock("Attractions, Viewpoints & Museums", data.places, "No landmark sights found in this zone."),
        ]),
      ];

      try {
        parts.push(routeBlock(await apiJson(`/route-sights?source=${encodeURIComponent(source)}&destination=${encodeURIComponent(city)}`)));
      } catch (e) { /* ignore */ }

      stay.replaceChildren(...parts);
      stay.hidden = false;
      stay.scrollIntoView({ behavior: "smooth", block: "start" });
    } catch (err) {
      stay.replaceChildren(el("div", { class: "error-box", role: "alert", text: err.message }));
      stay.hidden = false;
    }
  });
}

async function checkFestival() {
  const note = $("festival-note");
  const picked = $("travel-date").value;
  note.hidden = true;
  if (!picked) return;
  try {
    const data = await apiJson("/festival-check?travel_date=" + encodeURIComponent(picked));
    if (data.festival) {
      note.innerHTML = `<span>🎉</span> <div><strong>${data.festival.name} Period:</strong> ${data.message}</div>`;
      note.hidden = false;
    }
  } catch (e) { /* ignore */ }
}

// ============================================================================
// 7. PRICE TREND & INTERACTIVE SVG CHART
// ============================================================================
async function loadTrend(body) {
  const run = ++trendRun;
  const box = $("trend");
  try {
    const data = await apiJson("/trend", { method: "POST", body });
    if (run !== trendRun) return;

    const verdicts = {
      wait:    { title: "Wait to Book", badge: "Medium", tag: "Lower Fare Expected Later" },
      buy_now: { title: "Buy Now",      badge: "High",   tag: "Fares Projected to Surge Soon" },
      book_by: { title: "Book by " + shortDate(data.book_by), badge: "High", tag: "Fares Steady Until Target Date" },
      no_rush: { title: "No Rush",      badge: "High",   tag: "Fares Projected Steady" },
    };
    const v = verdicts[data.advice] || verdicts.buy_now;

    box.replaceChildren(
      el("div", { class: "panel-header" }, [
        el("h2", { text: "📈 Price Forecast & When Prices Rise" }),
        el("span", { class: "meta-tag", text: "Flight on " + shortDate(data.travel_date) }),
      ]),
      el("div", { class: "verdict-box" }, [
        el("div", { class: "verdict-title", text: v.title }),
        el("span", { class: "confidence-badge " + v.badge, text: v.tag }),
      ]),
      el("p", { class: "ticket-note", text: data.message }),
      buildTrendStats(data, body.days_left),
      buildTrendChartCard(data, body.days_left, run),
      signalsBlock(data.signals)
    );
    box.hidden = false;
  } catch (e) { /* ignore */ }
}

function statCard(cls, title, value, sub, subColor) {
  return el("div", { class: cls ? `stat-card ${cls}` : "stat-card" }, [
    el("small", { text: title }),
    el("strong", { text: value }),
    el("span", { class: "stat-sub", style: `color: ${subColor};`, text: sub }),
  ]);
}

function buildTrendStats(data, currentDays) {
  const cards = [
    statCard(
      "today-card",
      `📍 Predicting Today (${data.prediction_date ? shortDate(data.prediction_date) : "Today"})`,
      rupee(data.current_price),
      `${currentDays} day${currentDays === 1 ? "" : "s"} before flight`,
      "var(--primary-glow)"
    ),
  ];

  if (data.rise_days_left && data.rise_price) {
    const rStr = data.rise_date ? shortDate(data.rise_date) : `in ${data.rise_in_days}d`;
    cards.push(statCard(
      "surge-card", `📈 Price Jumps On (${rStr})`, rupee(data.rise_price),
      `+${data.rise_percent}% rise • in ${data.rise_in_days} day${data.rise_in_days === 1 ? "" : "s"}`, "#fb7185"
    ));
  } else if (data.best_days_left && data.best_price) {
    const bStr = data.best_date ? shortDate(data.best_date) : `${data.best_days_left}d left`;
    const savePct = Math.round((data.current_price - data.best_price) / data.current_price * 100);
    cards.push(statCard("best-card", `✨ Best Day to Book (${bStr})`, rupee(data.best_price), `${savePct}% cheaper than today`, "var(--emerald)"));
  } else {
    cards.push(statCard("best-card", "🛡️ Upcoming Outlook", "Steady Fares", "No 10%+ spike expected", "var(--emerald)"));
  }

  if (data.book_by) {
    cards.push(statCard("", "⏰ Safe Book-By Date", shortDate(data.book_by), "Last safe day before hike", "var(--gold)"));
  } else if (data.best_days_left && data.best_date) {
    const waitDays = Math.max(currentDays - data.best_days_left, 0);
    cards.push(statCard("", "⏳ Suggested Wait", `${waitDays} day${waitDays === 1 ? "" : "s"}`, `Target date: ${shortDate(data.best_date)}`, "var(--emerald)"));
  } else {
    const fact7 = (data.facts || []).find((f) => f.label === "In 7 days");
    if (fact7) {
      const deltaText = fact7.change > 0 ? `+${fact7.change}% vs today` : (fact7.change < 0 ? `${fact7.change}% vs today` : "Same as today");
      cards.push(statCard("", "📅 In 7 Days", rupee(fact7.price), deltaText, fact7.change > 0 ? "#fb7185" : "var(--emerald)"));
    } else {
      cards.push(statCard("", "✈ Travel Date", shortDate(data.travel_date), "Scheduled departure", "var(--text-muted)"));
    }
  }

  if (data.peak_price != null && data.peak_days_left != null) {
    const peakPct = data.peak_percent || 0;
    cards.push(statCard(
      "", `🔥 Peak Fare (${shortDate(data.peak_date)})`, rupee(data.peak_price),
      `${peakPct >= 0 ? "+" + peakPct : peakPct}% vs today (${data.peak_days_left}d left)`,
      peakPct >= 10 ? "#fb7185" : "var(--text-muted)"
    ));
  }

  return el("div", { class: "stats-grid" }, cards);
}

function buildTrendChartCard(data, currentDays, run) {
  const canZoomUpcoming = currentDays >= 3;
  let activeMode = canZoomUpcoming ? "upcoming" : "full";

  const subEl = el("p");
  const btnUpcoming = el("button", {
    type: "button",
    class: "chart-toggle-btn" + (activeMode === "upcoming" ? " active" : ""),
    text: `Today → Flight (${currentDays}d)`,
    ...(canZoomUpcoming ? {} : { disabled: "", title: "Flight is less than 3 days away; showing full 49-day curve." }),
  });
  const btnFull = el("button", {
    type: "button",
    class: "chart-toggle-btn" + (activeMode === "full" ? " active" : ""),
    text: "Full 49-Day Curve",
  });

  const legend = el("div", { class: "chart-legend" }, [
    el("span", { class: "legend-item" }, [el("span", { class: "legend-dot today" }), el("span", { text: "Today (Predicting Now)" })]),
    data.rise_days_left && el("span", { class: "legend-item" }, [el("span", { class: "legend-dot rise" }), el("span", { text: "Price Surge Starts" })]),
    data.best_days_left && el("span", { class: "legend-item" }, [el("span", { class: "legend-dot best" }), el("span", { text: "Cheapest Predicted Day" })]),
    data.book_by && el("span", { class: "legend-item" }, [el("span", { class: "legend-dot bookby" }), el("span", { text: "Book-By Deadline" })]),
    el("span", { class: "legend-item", id: "legend-past-" + run }, [el("span", { class: "legend-line-past" }), el("span", { text: "Past Booking Days (Already Passed)" })]),
  ]);

  const chartWrap = el("div", { class: "chart-wrap" });

  function renderMode(mode) {
    activeMode = mode;
    btnUpcoming.classList.toggle("active", mode === "upcoming");
    btnFull.classList.toggle("active", mode === "full");
    const pastLegend = legend.querySelector("#legend-past-" + run);
    if (pastLegend) pastLegend.style.display = mode === "full" ? "inline-flex" : "none";
    subEl.textContent = mode === "upcoming"
      ? `Actionable booking window from Today (${shortDate(data.prediction_date)}) to Flight Eve • Departure on ${shortDate(data.travel_date)}`
      : `Complete 49-day fare curve: dimmed dashed line shows days before today; glowing curve shows upcoming days until ${shortDate(data.travel_date)}`;
    renderInteractiveChart(chartWrap, data, currentDays, mode, run);
  }

  btnUpcoming.addEventListener("click", () => { if (canZoomUpcoming && activeMode !== "upcoming") renderMode("upcoming"); });
  btnFull.addEventListener("click", () => { if (activeMode !== "full") renderMode("full"); });
  renderMode(activeMode);

  return el("div", { class: "chart-container" }, [
    el("div", { class: "chart-toolbar" }, [
      el("div", { class: "chart-heading" }, [el("h3", { text: "Booking Price Timeline" }), subEl]),
      el("div", { class: "chart-toggle", role: "group", "aria-label": "Chart time range" }, [btnUpcoming, btnFull]),
    ]),
    chartWrap,
    legend,
    el("p", { class: "chart-guide-note", text: "Hover or tap any day on the graph to see the exact date, ticket price, and % change vs today." }),
  ]);
}

function signalsBlock(signals) {
  const labels = { wait: "Favors Waiting", buy: "Favors Buying Now", none: "Neutral" };
  return el("div", { class: "signals-container" }, [
    el("h3", { style: "font-size: 1.15rem; color: #fff; margin-bottom: 8px;", text: "Signal Corroboration" }),
    ...signals.map((s) => el("div", { class: "signal-item" }, [
      el("div", { class: "signal-head" }, [
        el("strong", { style: "color: #fff;", text: s.name }),
        el("span", { class: "signal-tag " + s.leans, text: labels[s.leans] }),
      ]),
      el("p", { style: "font-size: 0.88rem; color: var(--text-muted);", text: s.text }),
    ])),
  ]);
}

function nicePriceTicks(rawMin, rawMax, count = 4) {
  const rawSpan = Math.max(rawMax - rawMin, 200);
  const approxStep = rawSpan / count;
  const mag = Math.pow(10, Math.floor(Math.log10(approxStep)));
  const norm = approxStep / mag;
  const mult = norm > 5 ? 10 : (norm > 2.5 ? 5 : (norm > 1.5 ? 2 : 1));
  const niceStep = Math.max(mult * mag, 100);

  const minTick = Math.max(0, Math.floor((rawMin - rawSpan * 0.1) / niceStep) * niceStep);
  const maxTick = Math.ceil((rawMax + rawSpan * 0.14) / niceStep) * niceStep;
  const ticks = [];
  for (let v = minTick; v <= maxTick + niceStep * 0.01; v += niceStep) ticks.push(Math.round(v));
  return { ticks, minVal: minTick, maxVal: Math.max(maxTick, minTick + niceStep) };
}

function renderInteractiveChart(wrap, data, currentDays, mode, run) {
  const W = 760, H = 295, L = 68, R = 28, T = 48, B = 50;
  const allTrend = data.trend.map((p) => {
    if (p.date) return p;
    const dObj = new Date(data.travel_date + "T00:00:00");
    dObj.setDate(dObj.getDate() - p.days_left);
    return { ...p, date: dObj.toISOString().slice(0, 10), is_past: p.days_left > currentDays };
  });

  const visible = mode === "upcoming" ? allTrend.filter((p) => p.days_left <= currentDays) : allTrend;
  if (!visible.length) return;

  const maxD = visible[0].days_left;
  const minD = visible[visible.length - 1].days_left;
  const dSpan = (maxD - minD) || 1;
  const prices = visible.map((p) => p.price);
  const { ticks, minVal, maxVal } = nicePriceTicks(Math.min(...prices), Math.max(...prices), 4);
  const pSpan = (maxVal - minVal) || 1;
  const inRange = (d) => d != null && d <= maxD && d >= minD;

  const x = (d) => L + ((maxD - d) / dSpan) * (W - L - R);
  const y = (v) => T + (1 - (v - minVal) / pSpan) * (H - T - B);
  const ptsStr = (pts) => pts.map((p) => `${x(p.days_left)},${y(p.price)}`).join(" ");

  const svg = svgEl("svg", { viewBox: `0 0 ${W} ${H}`, class: "chart" });
  const lineGradId = `lineGrad_${run}_${mode}`;
  const areaGradId = `areaGrad_${run}_${mode}`;
  const upcomingPoints = visible.filter((p) => p.days_left <= currentDays);
  const upStartX = upcomingPoints.length ? x(upcomingPoints[0].days_left) : L;
  const upEndX = upcomingPoints.length ? x(upcomingPoints[upcomingPoints.length - 1].days_left) : (W - R);
  const upSpanX = Math.max(upEndX - upStartX, 1);

  const stops = inRange(data.rise_days_left)
    ? (() => {
        const surge = Math.min(Math.max((x(data.rise_days_left) - upStartX) / upSpanX, 0.02), 0.98);
        return [
          ["0%", "#38bdf8"],
          [Math.max(surge - 0.04, 0).toFixed(3), "#06b6d4"],
          [surge.toFixed(3), "#f59e0b"],
          ["100%", "#f43f5e"],
        ];
      })()
    : [["0%", "#38bdf8"], ["100%", data.advice === "wait" ? "#10b981" : "#06b6d4"]];

  const defs = svgEl("defs");
  const lineGrad = svgEl("linearGradient", { id: lineGradId, gradientUnits: "userSpaceOnUse", x1: upStartX, y1: 0, x2: upEndX, y2: 0 });
  stops.forEach(([offset, color]) => lineGrad.appendChild(svgEl("stop", { offset, "stop-color": color })));
  const areaGrad = svgEl("linearGradient", { id: areaGradId, x1: "0", y1: "0", x2: "0", y2: "1" });
  areaGrad.appendChild(svgEl("stop", { offset: "0%", "stop-color": data.rise_days_left ? "#38bdf8" : "#06b6d4", "stop-opacity": "0.24" }));
  areaGrad.appendChild(svgEl("stop", { offset: "100%", "stop-color": "#06b6d4", "stop-opacity": "0.01" }));
  defs.append(lineGrad, areaGrad);
  svg.appendChild(defs);

  // Shaded zones (passed window & surge danger zone)
  if (mode === "full" && maxD > currentDays) {
    const todayX = x(currentDays);
    svg.appendChild(svgEl("rect", { x: L, y: T, width: Math.max(todayX - L, 0), height: H - T - B, fill: "rgba(148, 163, 184, 0.05)", rx: 4 }));
    if (todayX - L > 95) {
      svg.appendChild(svgLabel("PASSED WINDOW", { x: L + 10, y: T + 16, fill: "rgba(148, 163, 184, 0.55)", style: "font-size: 9.5px; letter-spacing: 0.7px; font-weight: 700;" }));
    }
  }
  if (inRange(data.rise_days_left)) {
    const rx = x(data.rise_days_left);
    const rw = Math.max((W - R) - rx, 0);
    if (rw > 4) {
      svg.appendChild(svgEl("rect", { x: rx, y: T, width: rw, height: H - T - B, fill: "rgba(244, 63, 94, 0.085)", rx: 4 }));
      if (rw > 85) {
        svg.appendChild(svgLabel("HIGHER FARE ZONE", { x: W - R - 8, y: T + 16, "text-anchor": "end", fill: "rgba(251, 113, 133, 0.78)", style: "font-size: 9.5px; letter-spacing: 0.7px; font-weight: 700;" }));
      }
    }
  }

  // Horizontal Y-axis gridlines & ticks
  ticks.forEach((v) => {
    const yy = y(v);
    svg.appendChild(svgEl("line", { class: "grid", x1: L, x2: W - R, y1: yy, y2: yy }));
    svg.appendChild(svgLabel(rupee(v), { x: L - 10, y: yy + 4, "text-anchor": "end" }));
  });

  // Area fill, past dashed line, and upcoming glowing line
  if (upcomingPoints.length >= 2) {
    const baseLineY = H - B;
    svg.appendChild(svgEl("polygon", {
      points: `${x(upcomingPoints[0].days_left)},${baseLineY} ${ptsStr(upcomingPoints)} ${x(upcomingPoints[upcomingPoints.length - 1].days_left)},${baseLineY}`,
      fill: `url(#${areaGradId})`,
    }));
  }
  const pastPoints = visible.filter((p) => p.days_left >= currentDays);
  if (mode === "full" && pastPoints.length >= 2) {
    svg.appendChild(svgEl("polyline", { class: "line-past", points: ptsStr(pastPoints) }));
  }
  if (upcomingPoints.length >= 2) {
    svg.appendChild(svgEl("polyline", { class: "line", stroke: `url(#${lineGradId})`, points: ptsStr(upcomingPoints) }));
  }

  // Top milestone callout pills (staggered into 2 rows if close)
  const placedCallouts = [];
  function drawCallout(cx, guideClass, pillText, strokeCol, fillCol, textCol) {
    svg.appendChild(svgEl("line", { class: guideClass, x1: cx, x2: cx, y1: T - 6, y2: H - B }));
    const estW = Math.max(pillText.length * 6.5 + 16, 74);
    const px = Math.min(Math.max(cx, L + estW / 2), W - R - estW / 2);
    const row = placedCallouts.some((prev) => prev.row === 0 && Math.abs(prev.px - px) < (prev.w + estW) / 2 + 8) ? 1 : 0;
    placedCallouts.push({ px, w: estW, row });
    const py = row === 0 ? 6 : 26;
    svg.appendChild(svgEl("rect", { x: px - estW / 2, y: py, width: estW, height: 18, rx: 9, fill: fillCol, stroke: strokeCol, "stroke-width": 1 }));
    svg.appendChild(svgLabel(pillText, { x: px, y: py + 12.5, "text-anchor": "middle", fill: textCol, style: "font-size: 10px; font-weight: 700;" }));
  }

  const nowPoint = visible.find((p) => p.days_left === currentDays);
  if (nowPoint) drawCallout(x(currentDays), "guide-today", "Today • " + rupee(nowPoint.price), "rgba(56, 189, 248, 0.7)", "rgba(12, 34, 64, 0.95)", "#7dd3fc");
  if (data.book_by) {
    const bb = visible.find((p) => p.date === data.book_by);
    if (bb && bb.days_left !== currentDays && bb.days_left !== data.rise_days_left) {
      drawCallout(x(bb.days_left), "guide-bookby", "Book by " + shortDate(data.book_by), "rgba(245, 158, 11, 0.7)", "rgba(46, 30, 10, 0.92)", "#fcd34d");
    }
  }
  if (inRange(data.rise_days_left) && data.rise_price) {
    drawCallout(x(data.rise_days_left), "guide-rise", `Rises +${data.rise_percent}% • ${data.rise_date ? shortDate(data.rise_date) : data.rise_days_left + "d"}`, "rgba(244, 63, 94, 0.75)", "rgba(56, 14, 28, 0.95)", "#fda4af");
  }
  if (inRange(data.best_days_left) && data.best_price) {
    drawCallout(x(data.best_days_left), "guide-best", `Best • ${data.best_date ? shortDate(data.best_date) : data.best_days_left + "d"} (${rupee(data.best_price)})`, "rgba(16, 185, 129, 0.75)", "rgba(8, 42, 34, 0.95)", "#6ee7b7");
  }

  // Milestone circles on top of lines
  const isDistinctPeak = inRange(data.peak_days_left) && data.peak_price != null
    && data.peak_days_left !== currentDays && data.peak_days_left !== data.rise_days_left
    && data.peak_price > data.current_price * 1.12;
  [
    isDistinctPeak && ["peak-dot", data.peak_days_left, data.peak_price, 4.5],
    inRange(data.rise_days_left) && data.rise_price && ["rise-dot", data.rise_days_left, data.rise_price, 6],
    inRange(data.best_days_left) && data.best_price && ["best", data.best_days_left, data.best_price, 6.5],
    nowPoint && ["now", currentDays, nowPoint.price, 6.5],
  ].filter(Boolean).forEach(([cls, d, p, r]) => svg.appendChild(svgEl("circle", { class: cls, cx: x(d), cy: y(p), r })));

  // X-axis date + days-left ticks
  const tickStep = Math.max(1, Math.round(visible.length / 5));
  const candidateDays = [maxD, minD];
  if (mode === "full" && currentDays !== maxD && currentDays !== minD) candidateDays.push(currentDays);
  if (inRange(data.rise_days_left) && !candidateDays.includes(data.rise_days_left)) candidateDays.push(data.rise_days_left);
  for (let i = 0; i < visible.length; i += tickStep) {
    if (!candidateDays.includes(visible[i].days_left)) candidateDays.push(visible[i].days_left);
  }

  const chosenTicks = [];
  candidateDays.forEach((d) => {
    const px = x(d);
    const minGap = (d === maxD || d === minD) ? 52 : 78;
    if (!chosenTicks.some((t) => Math.abs(t.px - px) < minGap)) chosenTicks.push({ d, px });
  });

  chosenTicks.sort((a, b) => b.d - a.d).forEach(({ d, px }) => {
    const pt = visible.find((p) => p.days_left === d);
    if (!pt) return;
    const anchor = px <= L + 18 ? "start" : (px >= W - R - 18 ? "end" : "middle");
    svg.appendChild(svgLabel(d === currentDays ? `Today (${shortDate(pt.date)})` : shortDate(pt.date), {
      x: px, y: H - 22, "text-anchor": anchor,
      fill: d === currentDays ? "#7dd3fc" : "#cbd5e1",
      style: `font-size: 11px; font-weight: ${d === currentDays ? "700" : "600"};`,
    }));
    svg.appendChild(svgLabel(d + "d left", { x: px, y: H - 8, "text-anchor": anchor, class: "axis-sub" }));
  });

  // Crosshair, hover dot, hit area & tooltip
  const crosshair = svgEl("line", { class: "crosshair", x1: 0, x2: 0, y1: T, y2: H - B, visibility: "hidden" });
  const hoverDot = svgEl("circle", { class: "hover-dot", cx: 0, cy: 0, r: 5.5, visibility: "hidden" });
  const hitArea = svgEl("rect", { x: L, y: T, width: W - L - R, height: H - T - B, fill: "transparent", style: "cursor: crosshair;" });
  svg.append(crosshair, hoverDot, hitArea);

  const tooltip = el("div", { class: "chart-tooltip", hidden: "" });
  wrap.replaceChildren(svg, tooltip);

  function showAtClientX(clientX) {
    const rect = svg.getBoundingClientRect();
    if (!rect.width) return;
    const svgX = ((clientX - rect.left) / rect.width) * W;
    const nearest = visible.reduce((best, p) => (Math.abs(x(p.days_left) - svgX) < Math.abs(x(best.days_left) - svgX) ? p : best), visible[0]);
    const nx = x(nearest.days_left), ny = y(nearest.price);

    crosshair.setAttribute("x1", nx);
    crosshair.setAttribute("x2", nx);
    crosshair.setAttribute("visibility", "visible");
    hoverDot.setAttribute("cx", nx);
    hoverDot.setAttribute("cy", ny);
    hoverDot.setAttribute("visibility", "visible");

    let tagCls = "future", tagText = "Upcoming Booking";
    if (nearest.days_left === currentDays) { tagCls = "today"; tagText = "📍 Predicting Today"; }
    else if (nearest.days_left === data.rise_days_left) { tagCls = "rise"; tagText = "📈 Price Surge Point"; }
    else if (nearest.days_left === data.best_days_left) { tagCls = "best"; tagText = "✨ Optimal Buy Day"; }
    else if (nearest.is_past) { tagCls = "past"; tagText = "⏪ Past Window"; }

    const diff = nearest.price - data.current_price;
    const diffPct = data.current_price > 0 ? Math.round((diff / data.current_price) * 100) : 0;
    const isToday = nearest.days_left === currentDays;
    const deltaStr = isToday ? "Today's baseline fare" : `${diff >= 0 ? "+" : "-"}${rupee(Math.abs(diff))} (${diffPct >= 0 ? "+" : ""}${diffPct}% vs today)`;
    const deltaCol = isToday ? "#7dd3fc" : (diff > 0 ? "#fb7185" : (diff < 0 ? "#34d399" : "#94a3b8"));

    tooltip.replaceChildren(
      el("div", { class: "tt-date", text: fullDate(nearest.date) }),
      el("span", { class: "tt-tag " + tagCls, text: tagText }),
      el("div", { class: "tt-price", text: rupee(nearest.price) }),
      el("div", { class: "tt-delta", style: `color: ${deltaCol};`, text: deltaStr }),
      el("div", { class: "tt-days", text: `${nearest.days_left} day${nearest.days_left === 1 ? "" : "s"} before flight` })
    );
    tooltip.hidden = false;

    const wrapWidth = wrap.clientWidth || rect.width;
    const pctX = nx / W;
    const ttW = tooltip.offsetWidth || 195;
    const leftPx = pctX > 0.62 ? (pctX * wrapWidth - ttW - 14) : (pctX * wrapWidth + 14);
    tooltip.style.left = Math.max(8, Math.min(wrapWidth - ttW - 8, leftPx)) + "px";
    tooltip.style.top = Math.max(8, Math.min((ny / H) * wrap.clientHeight - 40, wrap.clientHeight - 115)) + "px";
  }

  function hideTooltip() {
    crosshair.setAttribute("visibility", "hidden");
    hoverDot.setAttribute("visibility", "hidden");
    tooltip.hidden = true;
  }

  hitArea.addEventListener("mousemove", (e) => showAtClientX(e.clientX));
  hitArea.addEventListener("mouseleave", hideTooltip);
  hitArea.addEventListener("touchstart", (e) => { if (e.touches[0]) showAtClientX(e.touches[0].clientX); }, { passive: true });
  hitArea.addEventListener("touchmove", (e) => { if (e.touches[0]) showAtClientX(e.touches[0].clientX); }, { passive: true });
  hitArea.addEventListener("touchend", hideTooltip);
}

// ============================================================================
// 8. STARTUP TRIGGERS
// ============================================================================
$("travel-date").addEventListener("change", checkFestival);
$("go").addEventListener("click", estimate);
checkFestival();
getSavedTrips();
