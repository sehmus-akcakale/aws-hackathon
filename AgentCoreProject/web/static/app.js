// TripPilot dashboard. Every figure shown comes from a tool result returned by the agent, or from the
// booking record read back from DynamoDB; the page computes nothing about prices itself.
const $ = (s) => document.querySelector(s);
const S = { lang: "en", session: null, traveler: null, opt: null, bookingId: null, booking: null,
            disruption: null, recovered: null, activity: [], busy: false };
const DEMO = {
  plan: "I need a flight and hotel for a London business meeting: DXB to LHR on 2027-03-14, hotel in London from 2027-03-14 to 2027-03-17. My trip budget is 2,000 USD. Compare the cheapest, balanced and flexible options.",
  policy: "What does the travel policy say about hotels above my nightly cap and about confirming bookings?",
};

const T = {
  en: { tagline: "Disruption-aware corporate travel", tab_workspace: "Travel workspace", tab_compare: "Compare options",
    tab_recovery: "Disruption recovery", synthetic: "Synthetic demo data", assistant: "Travel assistant", ready: "Ready",
    working: "Working…", placeholder: "Ask TripPilot…", send: "Send", purpose: "Purpose", meeting: "London business meeting",
    dates: "Dates", budget: "Trip budget", policy: "Policy", total_price: "Total price", budget_usage: "Budget usage",
    policy_status: "Policy status", booking_status: "Booking", empty_itin: "Ask the assistant to plan the trip. The selected itinerary appears here.",
    activity: "Agent activity", activity_sub: "From actual tool executions", compare_title: "Itinerary comparison",
    compare_sub: "Structured results from optimize_itinerary", empty_compare: "No comparison yet. Ask the assistant to compare options.",
    alternatives: "Ranked alternatives", simulated: "SIMULATED EVENT", original_booking: "Original booking",
    empty_orig: "Confirm a booking first.", simulate: "Simulate flight cancellation", financial: "Financial impact",
    empty_fin: "Appears after the assistant generates a replacement.", replacements: "Replacement itineraries",
    replacements_sub: "Same route and cabin, ranked to keep the hotel", empty_repl: "No disruption yet.",
    recovered: "Recovered booking", confirmed: "CONFIRMED", approval_note: "This approval is created by the TripPilot application, bound to this operation and amount, valid for 10 minutes and usable once. The assistant cannot create it.",
    cancel: "Cancel", approve: "Approve", hold_this: "Hold this option", approve_confirm: "Approve & confirm",
    approve_rebook: "Approve rebooking", within: "Within policy", out: "Needs approval", none: "—",
    chip_plan: "Plan London trip", chip_policy: "Ask about policy", chip_refund: "Preview refund", recommended: "RECOMMENDED" },
  ar: { tagline: "سفر الشركات مع إدارة الاضطرابات", tab_workspace: "مساحة السفر", tab_compare: "مقارنة الخيارات",
    tab_recovery: "التعافي من الاضطراب", synthetic: "بيانات تجريبية", assistant: "مساعد السفر", ready: "جاهز",
    working: "جارٍ العمل…", placeholder: "اسأل TripPilot…", send: "إرسال", purpose: "الغرض", meeting: "اجتماع عمل في لندن",
    dates: "التواريخ", budget: "ميزانية الرحلة", policy: "السياسة", total_price: "السعر الإجمالي", budget_usage: "استخدام الميزانية",
    policy_status: "حالة السياسة", booking_status: "الحجز", empty_itin: "اطلب من المساعد تخطيط الرحلة. سيظهر خط الرحلة المختار هنا.",
    activity: "نشاط الوكيل", activity_sub: "من تنفيذ الأدوات الفعلي", compare_title: "مقارنة خطوط الرحلة",
    compare_sub: "نتائج منظمة من optimize_itinerary", empty_compare: "لا توجد مقارنة بعد.", alternatives: "بدائل مرتبة",
    simulated: "حدث محاكى", original_booking: "الحجز الأصلي", empty_orig: "أكّد حجزًا أولًا.", simulate: "محاكاة إلغاء الرحلة",
    financial: "الأثر المالي", empty_fin: "يظهر بعد إنشاء بديل.", replacements: "خطوط رحلة بديلة",
    replacements_sub: "نفس المسار والدرجة، مع الحفاظ على الفندق", empty_repl: "لا يوجد اضطراب بعد.", recovered: "الحجز المستعاد",
    confirmed: "مؤكد", approval_note: "تنشئ هذه الموافقة تطبيقُ TripPilot، وهي مرتبطة بهذه العملية والمبلغ، صالحة لمدة 10 دقائق ولمرة واحدة. لا يستطيع المساعد إنشاؤها.",
    cancel: "إلغاء", approve: "موافقة", hold_this: "احجز هذا الخيار مؤقتًا", approve_confirm: "الموافقة والتأكيد",
    approve_rebook: "الموافقة على إعادة الحجز", within: "ضمن السياسة", out: "يتطلب موافقة", none: "—",
    chip_plan: "خطط رحلة لندن", chip_policy: "اسأل عن السياسة", chip_refund: "معاينة الاسترداد", recommended: "موصى به" },
};
const t = (k) => (T[S.lang][k] ?? T.en[k] ?? k);
const fmt = (n, c) => n == null ? "—" : `${Number(n).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}${c ? " " + c : ""}`;
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const dt = (iso) => iso ? new Date(iso).toLocaleString("en-GB", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit", timeZone: "UTC" }) + " UTC" : "—";

// ---- API -------------------------------------------------------------------------------------------
function key() {
  const h = new URLSearchParams(location.hash.slice(1)).get("key");
  if (h) localStorage.setItem("tp-key", h);
  return localStorage.getItem("tp-key") || "";
}
async function api(path, body, method) {
  const r = await fetch(path, { method: method || (body ? "POST" : "GET"),
    headers: { "content-type": "application/json", "x-demo-key": key() }, body: body ? JSON.stringify(body) : undefined });
  if (r.status === 401) { const k = prompt("TripPilot demo access key"); if (k) { localStorage.setItem("tp-key", k); return api(path, body, method); } }
  const data = await r.json();
  if (!r.ok) throw Object.assign(new Error(data.error || r.statusText), { data });
  return data;
}
function toast(msg, err) { const el = $("#toast"); el.textContent = msg; el.className = "toast fade" + (err ? " err" : ""); clearTimeout(el._t); el._t = setTimeout(() => el.classList.add("hidden"), 4200); }

// ---- chat ------------------------------------------------------------------------------------------
function md(text) {
  const lines = esc(text).split("\n"); let html = "", list = false, table = [];
  const inline = (s) => s.replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/`(.+?)`/g, "<code>$1</code>");
  const flushTable = () => { if (!table.length) return; const rows = table.filter((r) => !/^\|[\s:-|]+\|$/.test(r));
    html += "<table>" + rows.map((r, i) => "<tr>" + r.split("|").slice(1, -1).map((c) => i ? `<td>${inline(c.trim())}</td>` : `<th>${inline(c.trim())}</th>`).join("") + "</tr>").join("") + "</table>"; table = []; };
  for (const l of lines) {
    if (/^\s*\|/.test(l)) { table.push(l.trim()); continue; } flushTable();
    if (/^\s*[-*] /.test(l)) { if (!list) { html += "<ul>"; list = true; } html += `<li>${inline(l.replace(/^\s*[-*] /, ""))}</li>`; continue; }
    if (list) { html += "</ul>"; list = false; }
    if (/^#{1,4} /.test(l)) html += `<p><b>${inline(l.replace(/^#+ /, ""))}</b></p>`; else if (l.trim()) html += `<p>${inline(l)}</p>`;
  }
  flushTable(); if (list) html += "</ul>"; return html;
}
function bubble(cls, html) { const d = document.createElement("div"); d.className = `msg ${cls} fade`; d.innerHTML = html; $("#messages").append(d); $("#messages").scrollTop = 1e9; return d; }
function setBusy(b) { S.busy = b; $("#send").disabled = b; const st = $("#agent-state"); st.classList.toggle("busy", b); st.querySelector("span").textContent = t(b ? "working" : "ready"); }

async function send(message, opts = {}) {
  if (S.busy || !message.trim()) return;
  if (!opts.hidden) bubble("user", esc(message));
  setBusy(true);
  const typing = bubble("agent typing", "<i></i><i></i><i></i>");
  try {
    const ctx = S.traveler ? `\n\n[App context: signed-in traveler_id=${S.traveler.traveler_id}]` : "";
    const prompt = (S.lang === "ar" ? message + "\n\n(Please reply in Arabic.)" : message) + ctx;
    const res = await api("/api/chat", { message: prompt, session_id: S.session });
    S.session = res.session_id || S.session;
    typing.remove();
    const calls = res.tool_calls || [];
    const chips = calls.map((c) => `<span class="tchip ${c.status === "error" ? "err" : ""}">${esc(c.tool)}</span>`).join("");
    bubble("agent", md(res.reply || "") + (chips ? `<div class="tools">${chips}</div>` : ""));
    await absorb(calls, res.usage);
  } catch (e) { typing.remove(); bubble("agent", `<p>⚠ ${esc(e.message)}</p>`); }
  finally { setBusy(false); }
}

// ---- state from tool results -----------------------------------------------------------------------
function summary(c) {
  const r = c.result || {};
  if (c.status === "error") return `${r.code || "error"}: ${r.error || "failed"}`;
  switch (c.tool) {
    case "get_traveler_profile": return `${r.name}: ${r.cabin_policy} cabin, hotel cap ${r.hotel_cap_per_night} ${r.preferred_currency}/night`;
    case "optimize_itinerary": return `Scored ${r.summary?.combinations_scored} flight×hotel combinations: ${r.summary?.eligible} eligible, ${r.summary?.out_of_policy} out of policy, ${r.summary?.over_budget} over budget`;
    case "search_flights": return `${r.options?.length ?? 0} flights ${r.origin}→${r.destination} on ${r.date}`;
    case "search_hotels": return `${r.options?.length ?? 0} hotels in ${r.city_code}`;
    case "hold_booking": return `Held ${r.booking_id}: ${fmt(r.total, r.currency)}, expires ${dt(r.hold_expires_at)}`;
    case "confirm_booking": return `Confirmed ${r.booking_id} with approval ${r.approval_id}`;
    case "cancel_booking": return `Cancelled ${r.booking_id}, refund ${fmt(r.refund_total, r.currency)}`;
    case "preview_refund": return `Refund preview ${r.booking_id}: ${fmt(r.refund_total, r.currency)} back, ${fmt(r.retained_total, r.currency)} retained`;
    case "get_booking": return `Booking ${r.booking_id}: ${r.status}, ${fmt(r.total, r.currency)}`;
    case "search_travel_policies": return `Retrieved ${r.passages?.length ?? 0} policy passages (${(r.passages || []).map((p) => (p.source || "").split("/").pop()).filter((v, i, a) => a.indexOf(v) === i).join(", ")})`;
    case "get_disruption_event": return r.event ? `${r.event.type} ${r.event.flight_number} (synthetic): ${r.options?.length} replacement options` : (r.message || "no event");
    case "execute_rebooking": return `Rebooked ${r.booking_id} on ${r.new_flight?.flight_number} ${r.new_flight?.date}; net additional ${fmt(r.net_additional_expense, r.currency)}`;
    case "convert_currency": return `Converted: ${fmt(r.amount, r.currency)} (indicative)`;
    default: return c.tool;
  }
}
async function absorb(calls, usage) {
  for (const c of calls) {
    S.activity.unshift({ ...c, at: new Date() });
    const r = c.result || {};
    if (c.status !== "success") continue;
    if (c.tool === "optimize_itinerary") S.opt = r;
    if (["hold_booking", "confirm_booking", "get_booking", "execute_rebooking", "get_disruption_event", "preview_refund"].includes(c.tool) && r.booking_id) S.bookingId = r.booking_id;
    if (c.tool === "get_disruption_event" && r.options) S.disruption = r;
    if (c.tool === "execute_rebooking") S.recovered = r;
  }
  if (usage && usage.cacheReadInputTokens) S.activity.unshift({ tool: "prompt cache", status: "success", custom: `Prompt cache hit: ${usage.cacheReadInputTokens.toLocaleString()} input tokens read from cache`, at: new Date() });
  if (S.bookingId) { try { S.booking = await api(`/api/booking?id=${S.bookingId}`); } catch (e) { /* not yet */ } }
  render();
  if (calls.some((c) => c.tool === "optimize_itinerary" && c.status === "success")) switchView("compare");
  if (calls.some((c) => ["get_disruption_event", "execute_rebooking"].includes(c.tool))) switchView("recovery");
  if (calls.some((c) => ["hold_booking", "confirm_booking"].includes(c.tool) && c.status === "success")) switchView("workspace");
}

// ---- rendering -------------------------------------------------------------------------------------
function render() { renderWorkspace(); renderCompare(); renderRecovery(); renderActivity(); }
function statusBadge(s) { const cls = { HELD: "held", CONFIRMED: "ok", CANCELLED: "bad", EXPIRED: "bad" }[s] || ""; return `<span class="badge ${cls}">${esc(s || "—")}</span>`; }
function flightSeg(f, title) {
  if (!f) return "";
  return `<div class="seg"><h4><span>${title}</span><span>${f.refundable ? "Refundable" : "Non-refundable"}</span></h4>
    <div class="big">${esc(f.flight_number)} · ${esc(f.origin || "DXB")} → ${esc(f.destination || "LHR")}</div>
    <div class="row"><span>${esc(f.airline)}</span><b>${esc(f.date)}</b></div>
    <div class="row"><span>${esc(f.depart)} → ${esc(f.arrive)}${f.stops ? " · 1 stop" : " · non-stop"}</span><b>${esc(f.cabin)}</b></div>
    <div class="row"><span>Fare</span><b>${fmt(f.price, f.currency)} <small>≈ ${fmt(f.price_pay, f.pay_currency)}</small></b></div>
    <div class="row"><span>Change fee · bag</span><b>${fmt(f.change_fee, f.currency)} · ${f.baggage_kg ?? "—"} kg</b></div></div>`;
}
function hotelSeg(h) {
  if (!h) return "";
  return `<div class="seg"><h4><span>Hotel</span><span>${h.free_cancellation_until ? "Free cancel until " + h.free_cancellation_until : "Non-refundable"}</span></h4>
    <div class="big">${esc(h.name)}</div><div class="row"><span>${esc(h.area)} · ${"★".repeat(h.stars || 0)}</span><b>${h.nights} nights</b></div>
    <div class="row"><span>${esc(h.check_in)} → ${esc(h.check_out)}</span><b>${h.breakfast_included ? "Breakfast incl." : "No breakfast"}</b></div>
    <div class="row"><span>Stay</span><b>${fmt(h.price, h.currency)} <small>≈ ${fmt(h.price_pay, h.pay_currency)}</small></b></div>
    ${h.late_arrival_nights ? `<div class="row"><span>Late arrival</span><b>${h.late_arrival_nights} night(s) unused</b></div>` : ""}</div>`;
}
function renderWorkspace() {
  const b = S.booking, tr = S.traveler;
  if (tr) $("#policy-line").textContent = `${tr.cabin_policy} · cap ${tr.hotel_cap_per_night} ${tr.preferred_currency}/night`;
  const src = b || (S.opt && S.opt.recommendations.find((r) => r.profile === "balanced"));
  if (!src) return;
  const items = b ? b.items : [src.flight, src.hotel];
  const f = items.find((i) => i.type === "flight"), h = items.find((i) => i.type === "hotel");
  const total = b ? b.total : src.total, cur = b ? b.currency : src.currency;
  const budget = b ? b.budget : src.budget;
  const flags = b ? (b.policy_flags || []) : src.policy_violations.map((v) => v.message);
  $("#k-total").textContent = fmt(total, cur);
  $("#k-total-sub").textContent = `Refundable ${fmt(b ? b.refundable_amount : src.refundable_amount, cur)} · exposure ${fmt(b ? b.cancellation_exposure : src.cancellation_exposure, cur)}`;
  if (budget) { $("#k-budget").textContent = `${budget.usage_pct}%`; const bar = $("#k-budget-bar"); bar.style.width = Math.min(100, budget.usage_pct) + "%"; bar.classList.toggle("over", !budget.within_budget); }
  $("#k-policy").innerHTML = flags.length ? `<span class="badge warn">${t("out")}</span>` : `<span class="badge ok">${t("within")}</span>`;
  $("#k-policy-sub").textContent = flags.length ? `${flags.length} flag(s)` : "Cabin and hotel cap respected";
  $("#k-status").innerHTML = b ? statusBadge(b.status) : `<span class="badge">PREVIEW</span>`;
  $("#k-hold").textContent = b && b.status === "HELD" ? `Hold expires ${dt(b.hold_expires_at)}` : (b ? b.booking_id : "Balanced option, not held");
  const canConfirm = b && b.status === "HELD";
  $("#itinerary").innerHTML = `<div class="card-head"><h3>${b ? "Booking " + esc(b.booking_id) : "Suggested itinerary (balanced)"}</h3>${b ? statusBadge(b.status) : ""}</div>
    <div class="itin">${flightSeg(f, "Flight")}${hotelSeg(h)}</div>
    <div class="itin-foot"><div class="flags">${flags.map((x) => `<div class="flag">⚠ ${esc(x)}</div>`).join("") || `<span class="muted">No policy flags · converted amounts are indicative</span>`}</div>
    ${canConfirm ? `<button class="btn primary" id="btn-confirm">${t("approve_confirm")}</button>` : ""}</div>`;
  if (canConfirm) $("#btn-confirm").onclick = () => approveFlow("confirm", {}, "Approve booking confirmation");
}
function renderCompare() {
  const o = S.opt; if (!o) return;
  const max = Math.max(...o.recommendations.map((r) => r.total));
  $("#compare-sub").textContent = `${o.route} · ${o.date} → ${o.check_out} · ${o.cabin} · ${o.currency} (indicative)`;
  $("#options").innerHTML = o.recommendations.map((r) => {
    const refPct = r.total ? (r.refundable_amount / max) * 100 : 0, expPct = r.total ? (r.cancellation_exposure / max) * 100 : 0;
    const issues = [...r.policy_violations, ...r.availability_issues];
    return `<div class="card opt ${r.profile === "balanced" ? "rec" : ""} fade">${r.profile === "balanced" ? `<span class="tag">${t("recommended")}</span>` : ""}
      <h3>${esc(r.profile)} ${r.eligible ? `<span class="badge ok">${t("within")}</span>` : `<span class="badge warn">${t("out")}</span>`}</h3>
      <div class="why">${esc(r.why)}</div>
      <div class="price">${fmt(r.total)} <small>${esc(r.currency)}</small></div>
      <div class="stack"><div class="r" style="width:${refPct}%"></div><div class="x" style="width:${expPct}%"></div></div>
      <div class="legend"><span><i class="dot" style="background:var(--teal)"></i>Refundable <b>${fmt(r.refundable_amount)}</b></span><span><i class="dot" style="background:var(--amber)"></i>Exposure <b>${fmt(r.cancellation_exposure)}</b></span></div>
      <div class="segs"><span>✈ <b>${esc(r.flight.flight_number)}</b> ${esc(r.flight.depart)}→${esc(r.flight.arrive)} · ${r.flight.refundable ? "refundable" : "non-refundable"}</span>
        <span>🏨 <b>${esc(r.hotel.name)}</b> · ${r.hotel.free_cancellation_until ? "free cancel until " + r.hotel.free_cancellation_until : "non-refundable"}</span></div>
      <dl><dt>Expected cost (scenarios)</dt><dd>${fmt(r.expected_cost)}</dd><dt>Change cost</dt><dd>${fmt(r.change_cost)}</dd>
        <dt>Budget usage</dt><dd>${r.budget ? r.budget.usage_pct + "%" : "—"}</dd></dl>
      ${issues.map((v) => `<div class="flag">⚠ ${esc(v.message)}</div>`).join("")}
      <button class="btn ${r.profile === "balanced" ? "primary" : "navy"}" data-hold="${esc(r.profile)}">${t("hold_this")}</button></div>`;
  }).join("");
  document.querySelectorAll("[data-hold]").forEach((btn) => btn.onclick = () => {
    const r = o.recommendations.find((x) => x.profile === btn.dataset.hold);
    send(`Hold the ${r.profile} option for ${o.traveler_id}: flight ${r.flight.flight_id} on ${r.flight.date} in ${r.flight.cabin}, hotel ${r.hotel.hotel_id} from ${r.hotel.check_in} to ${r.hotel.check_out}, with my 2,000 USD trip budget. Do not confirm yet.`);
  });
  $("#alts-card").hidden = false;
  $("#scored").textContent = `${o.summary.combinations_scored} combinations scored · ${o.summary.eligible} eligible`;
  $("#alts").innerHTML = `<tr><th>Flight</th><th>Hotel</th><th class="num">Total</th><th class="num">Refundable</th><th class="num">Exposure</th><th class="num">Expected</th><th>Status</th></tr>` +
    o.alternatives.map((a) => `<tr><td>${esc(a.flight)}</td><td>${esc(a.hotel)}</td><td class="num">${fmt(a.total)}</td><td class="num">${fmt(a.refundable_amount)}</td><td class="num">${fmt(a.cancellation_exposure)}</td><td class="num">${fmt(a.expected_cost)}</td><td>${a.eligible ? '<span class="badge ok">eligible</span>' : `<span class="badge warn">${esc(a.issues.join(", "))}</span>`}</td></tr>`).join("");
}
function renderRecovery() {
  const b = S.booking;
  if (b) {
    const f = b.items.find((i) => i.type === "flight"), h = b.items.find((i) => i.type === "hotel");
    $("#orig-status").outerHTML = `<span class="badge ${b.status === "CONFIRMED" ? "ok" : "held"}" id="orig-status">${esc(b.status)}</span>`;
    const orig = S.disruption ? S.disruption.original : { flight: f, hotel: h };
    $("#orig-body").className = ""; $("#orig-body").innerHTML = `<div class="itin">${flightSeg(orig.flight, "Flight")}${hotelSeg(orig.hotel)}</div>`;
    $("#simulate").disabled = !(b.status === "CONFIRMED" && (!b.disruption || b.disruption.status !== "OPEN") && !S.recovered);
  }
  const ev = (S.disruption && S.disruption.event) || (b && b.disruption);
  if (ev) { $("#sim-banner").hidden = false; $("#sim-text").textContent = `${ev.flight_number} on ${ev.flight_date} cancelled by the airline · notified ${ev.notified_at} · ${ev.status}. Not a real airline notification.`; }
  const d = S.disruption;
  if (d && d.options) {
    $("#repl").className = "repl";
    $("#repl").innerHTML = d.options.map((o, i) => `<div class="ro ${i === 0 ? "best" : ""} fade">
      <div><div class="fn">${esc(o.flight_number)}</div><div class="meta">${esc(o.airline)}</div></div>
      <div><b>${esc(o.date)}</b> · ${esc(o.depart)} → ${esc(o.arrive)} <div class="meta">${o.hotel_preserved ? "✓ Hotel kept, no lost nights" : `Hotel kept, ${o.hotel_nights_lost} night(s) unused`} · ${o.refundable ? "refundable" : "non-refundable"} · ${o.seats_left} seats</div></div>
      <div class="num"><b>${fmt(o.financials.net_additional_expense, o.financials.currency)}</b><div class="meta">net additional</div></div>
      ${!S.recovered ? `<button class="btn ${i === 0 ? "primary" : "ghost"} sm" data-rebook="${i}">${t("approve_rebook")}</button>` : "<span></span>"}</div>`).join("");
    document.querySelectorAll("[data-rebook]").forEach((btn) => btn.onclick = () => {
      const o = d.options[+btn.dataset.rebook];
      approveFlow("rebook", { new_flight_id: o.flight_id, new_flight_date: o.date }, `Approve rebooking on ${o.flight_number} ${o.date}`);
    });
    const best = S.recovered ? S.recovered.financials : d.options[0].financials;
    $("#fin-body").className = "";
    $("#fin-body").innerHTML = `<table class="cmp"><tr><th></th><th>Amount</th></tr>
      <tr><td>Original flight paid</td><td>${fmt(best.original_flight_paid, best.currency)}</td></tr>
      <tr><td>Fare difference (listed)</td><td>${fmt(best.fare_difference, best.currency)}</td></tr>
      <tr><td>Fare difference charged</td><td>${fmt(best.fare_difference_charged, best.currency)}</td></tr>
      <tr><td>Change fee charged</td><td>${fmt(best.change_fee_charged, best.currency)}</td></tr>
      <tr><td>Hotel additional charge</td><td>${fmt(best.hotel_additional_charge, best.currency)}</td></tr>
      <tr><td>Unused hotel value</td><td>${fmt(best.unused_hotel_value, best.currency)}</td></tr>
      <tr><td>Cancellation exposure</td><td>${fmt(best.cancellation_exposure_before)} → ${fmt(best.cancellation_exposure_after, best.currency)}</td></tr></table>
      <div class="net"><span>Net additional expense</span><b>${fmt(best.net_additional_expense, best.currency)}</b></div>
      <p class="fine">${esc(best.basis)}. Refund alternative: ${fmt(d.refund_alternative.flight_refund, d.refund_alternative.currency)}. Amounts in ${esc(best.currency)} are indicative.</p>`;
  }
  if (S.recovered && b) {
    $("#recovered-card").hidden = false;
    const f = b.items.find((i) => i.type === "flight"), h = b.items.find((i) => i.type === "hotel");
    $("#recovered").innerHTML = `<div class="itin">${flightSeg({ ...f, flight_number: f.flight_number + (f.rebooked_from ? " (was " + f.rebooked_from.flight_number + ")" : "") }, "New flight")}${hotelSeg(h)}</div>
      <div class="itin-foot"><span>Total <b>${fmt(b.total, b.currency)}</b> · net additional <b>${fmt(S.recovered.net_additional_expense, b.currency)}</b></span><span class="muted">${esc(b.booking_id)}</span></div>
      <ul class="timeline">${(b.history || []).map((x) => `<li><b>${esc(x.action)}</b> · ${dt(x.at)}${x.approval_id ? " · " + esc(x.approval_id) : ""}${x.to ? ` · ${esc(x.from)} → ${esc(x.to)}` : ""}</li>`).join("")}</ul>`;
  }
}
function renderActivity() {
  $("#activity").innerHTML = S.activity.slice(0, 30).map((c) => `<li class="${c.status === "error" ? "err" : ""} fade"><span class="ic">${c.status === "error" ? "!" : "✓"}</span>
    <div><code>${esc(c.tool)}</code><div>${esc(c.custom || summary(c))}</div></div><span class="when">${c.at.toLocaleTimeString("en-GB")}</span></li>`).join("") || `<li class="muted">No tool calls yet.</li>`;
}

// ---- trusted actions: approvals and simulated disruption -------------------------------------------
let pending = null;
async function approveFlow(operation, params, title) {
  try {
    const q = await api("/api/quote", { booking_id: S.bookingId, operation, params });
    pending = { operation, params, amount: q.amount };
    $("#m-title").textContent = title;
    $("#m-sub").textContent = `${operation.toUpperCase()} · ${S.bookingId}`;
    $("#m-amount").textContent = fmt(q.amount, q.currency);
    const d = q.details;
    $("#m-details").innerHTML = operation === "rebook"
      ? `New flight <b>${esc(d.new_flight_id)}</b> on <b>${esc(d.new_flight_date)}</b> · hotel: <b>${esc(d.hotel_action)}</b><br>Amount = net additional expense`
      : (d.items || []).map((i) => `${i.type === "flight" ? "✈ " + esc(i.flight_id) + " " + esc(i.date) : "🏨 " + esc(i.hotel_id) + " " + esc(i.check_in) + "→" + esc(i.check_out)} · ${fmt(i.price, i.currency)}`).join("<br>");
    $("#modal").classList.remove("hidden");
  } catch (e) { toast(e.message, true); }
}
$("#m-cancel").onclick = () => { $("#modal").classList.add("hidden"); pending = null; };
$("#m-ok").onclick = async () => {
  if (!pending) return; const p = pending; pending = null; $("#modal").classList.add("hidden");
  try {
    const a = await api("/api/approvals", { booking_id: S.bookingId, operation: p.operation, params: p.params, shown_amount: p.amount });
    bubble("app", `🔐 App approval <b>${esc(a.approval_id)}</b> · ${esc(a.operation)} · ${fmt(a.amount, a.currency)} · valid until ${dt(a.expires_at)}`);
    const verb = { confirm: "Please confirm the booking.", rebook: `Please rebook onto ${p.params.new_flight_id} on ${p.params.new_flight_date} and keep the hotel.`, cancel: "Please cancel the booking." }[p.operation];
    await send(`[APP-APPROVAL] approval_id=${a.approval_id} operation=${a.operation} booking_id=${a.booking_id} amount=${a.amount} ${a.currency}. The traveler approved this in the TripPilot app. ${verb}`, { hidden: true });
  } catch (e) { toast(e.message, true); }
};
$("#simulate").onclick = async () => {
  try {
    const ev = await api("/api/disruptions", { booking_id: S.bookingId });
    S.booking = await api(`/api/booking?id=${S.bookingId}`); render();
    bubble("app", `⚠ <b>Simulated event</b>: ${esc(ev.flight_number)} on ${esc(ev.flight_date)} cancelled by the airline (${esc(ev.event_id)}).`);
    await send(`My flight ${ev.flight_number} on ${ev.flight_date} for booking ${S.bookingId} has been cancelled by the airline. Check the disruption, the rebooking policy and the alternatives. Keep my hotel if possible and tell me the net additional expense.`);
  } catch (e) { toast(e.message, true); }
};

// ---- shell -----------------------------------------------------------------------------------------
function switchView(v) {
  document.querySelectorAll(".tab").forEach((b) => b.classList.toggle("active", b.dataset.view === v));
  ["workspace", "compare", "recovery"].forEach((x) => $("#view-" + x).classList.toggle("hidden", x !== v));
}
document.querySelectorAll(".tab").forEach((b) => b.onclick = () => switchView(b.dataset.view));
function applyLang() {
  document.documentElement.lang = S.lang; document.documentElement.dir = S.lang === "ar" ? "rtl" : "ltr";
  document.querySelectorAll("[data-i18n]").forEach((el) => el.textContent = t(el.dataset.i18n));
  document.querySelectorAll("[data-i18n-ph]").forEach((el) => el.placeholder = t(el.dataset.i18nPh));
  $("#lang-toggle").textContent = S.lang === "ar" ? "English" : "عربي";
  $("#chips").innerHTML = [["chip_plan", DEMO.plan], ["chip_policy", DEMO.policy]].map(([k, m]) => `<button class="chip" data-msg="${esc(m)}">${t(k)}</button>`).join("")
    + `<button class="chip" id="chip-refund">${t("chip_refund")}</button>`;
  document.querySelectorAll("[data-msg]").forEach((c) => c.onclick = () => send(c.dataset.msg));
  $("#chip-refund").onclick = () => S.bookingId ? send(`Preview the refund for booking ${S.bookingId} if I cancel today.`) : toast("Hold a booking first");
  render();
}
$("#lang-toggle").onclick = () => { S.lang = S.lang === "en" ? "ar" : "en"; applyLang(); };
$("#composer").onsubmit = (e) => { e.preventDefault(); const v = $("#input").value; $("#input").value = ""; send(v); };
$("#input").onkeydown = (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("#composer").requestSubmit(); } };

(async function init() {
  applyLang();
  try {
    const c = await api("/api/config");
    S.traveler = c.traveler; S.session = c.session_id;
    $("#t-name").textContent = c.traveler.name;
    $("#t-meta").textContent = `${c.traveler.traveler_id} · ${c.traveler.home_airport} · ${c.traveler.preferred_currency}`;
    render();
    bubble("agent", md(`Hello ${c.traveler.name.split(" ")[0]}. I can plan, compare, hold and — with your approval in this app — confirm trips, and recover them when a flight is disrupted. Try **Plan London trip**.`));
  } catch (e) { bubble("agent", `<p>⚠ ${esc(e.message)}</p>`); }
})();
