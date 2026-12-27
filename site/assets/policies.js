(() => {
  "use strict";

  const PAGE_SIZE = 24;
  const script = document.currentScript;
  const DATA_URL = script?.dataset.json || "data/policies.json";
  const IS_CENTRAL = script?.dataset.govt === "central";
  const BADGE_TEXT = IS_CENTRAL ? "Central Order" : "AP G.O.";
  const BADGE_CLASS = IS_CENTRAL ? "central" : "ap";
  const FALLBACK_DEPT = IS_CENTRAL ? "Government of India" : "Government of Andhra Pradesh";
  const LINK_TEXT = IS_CENTRAL ? "Open gazette PDF →" : "Open G.O. PDF →";
  const state = { all: [], filtered: [], visible: PAGE_SIZE, search: "", year: "", dept: "", sort: "newest" };
  const $ = (s) => document.querySelector(s);
  const $$ = (s) => Array.from(document.querySelectorAll(s));
  const esc = (v) => String(v ?? "")
    .replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;").replaceAll("'", "&#039;");

  function dateLabel(value) {
    if (!value) return "";
    const d = new Date(value);
    return Number.isNaN(d.getTime()) ? value : d.toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
  }

  function amountLabel(value) {
    const n = Number(String(value || "").replace(/[^0-9.]/g, ""));
    if (!n) return "";
    return `₹${n.toLocaleString("en-IN")}`;
  }

  function matches(p, query) {
    if (!query) return true;
    return [p.title, p.department, p.ministry, p.office, p.goNo, p.category, p.section]
      .filter(Boolean).join(" ").toLowerCase().includes(query.toLowerCase());
  }

  function apply() {
    state.filtered = state.all.filter((p) => {
      if (state.year && !(p.date || "").startsWith(state.year)) return false;
      if (state.dept && p.department !== state.dept) return false;
      return matches(p, state.search);
    });
    state.filtered.sort((a, b) => state.sort === "oldest"
      ? (a.date || "").localeCompare(b.date || "")
      : (b.date || "").localeCompare(a.date || ""));
    state.visible = PAGE_SIZE;
    render();
    syncUrl();
  }

  function render() {
    const list = state.filtered.slice(0, state.visible);
    $("#policy-count").textContent = state.filtered.length
      ? `Showing ${list.length} of ${state.filtered.length.toLocaleString("en-IN")} orders`
      : "No orders found";
    $("#policy-list").innerHTML = list.map((p) => {
      const isPib = p.source === "PIB";
      const isCurated = p.source === "MoRTH";
      const badge = isPib ? "PIB Release" : isCurated ? "MoRTH" : BADGE_TEXT;
      const link = isPib ? "Open PIB release →" : isCurated ? "Open announcement →" : LINK_TEXT;
      const dept = p.department || (isPib ? "Press Information Bureau" : isCurated ? "Ministry of Road Transport and Highways" : FALLBACK_DEPT);
      return `
      <article class="policy-card">
        <div class="card-top">
          <span class="badge ${BADGE_CLASS}">${esc(badge)}</span>
          <span class="policy-date">${esc(dateLabel(p.date))}</span>
        </div>
        <h3><a href="${esc(p.url)}" target="_blank" rel="noopener">${esc(p.title)}</a></h3>
        <p class="card-dept">${esc(dept)}</p>
        <div class="policy-meta">
          ${p.goNo ? `<span>${esc(p.goNo)}</span>` : ""}
          ${p.category ? `<span>${esc(p.category)}</span>` : ""}
          ${amountLabel(p.amount) ? `<span>${esc(amountLabel(p.amount))}</span>` : ""}
        </div>
        <a class="card-link" href="${esc(p.url)}" target="_blank" rel="noopener">${esc(link)}</a>
      </article>`;
    }).join("");
    $("#policy-empty").hidden = state.filtered.length !== 0;
    $("#policy-list").hidden = state.filtered.length === 0;
    $("#policy-load-more").hidden = list.length >= state.filtered.length;
  }

  function syncUrl() {
    const params = new URLSearchParams();
    if (state.search) params.set("q", state.search);
    if (state.year) params.set("year", state.year);
    if (state.dept) params.set("dept", state.dept);
    if (state.sort !== "newest") params.set("sort", state.sort);
    const next = params.toString();
    history.replaceState(null, "", next ? `?${next}` : location.pathname);
  }

  function readUrl() {
    const params = new URLSearchParams(location.search);
    state.search = params.get("q") || "";
    state.year = params.get("year") || "";
    state.dept = params.get("dept") || "";
    state.sort = params.get("sort") || "newest";
  }

  function reset() {
    state.search = "";
    state.year = "";
    state.dept = "";
    state.sort = "newest";
    $("#policy-search").value = "";
    $("#policy-year").value = "";
    $("#policy-dept").value = "";
    $("#policy-sort").value = "newest";
    apply();
  }

  function setup(data) {
    state.all = data.policies || [];
    const years = [...new Set(state.all.map((p) => (p.date || "").slice(0, 4)).filter(Boolean))].sort().reverse();
    const depts = [...new Set(state.all.map((p) => p.department).filter(Boolean))].sort();
    for (const y of years) $("#policy-year").insertAdjacentHTML("beforeend", `<option value="${esc(y)}">${esc(y)}</option>`);
    for (const d of depts) $("#policy-dept").insertAdjacentHTML("beforeend", `<option value="${esc(d)}">${esc(d)}</option>`);
    const refreshed = data.generatedAt ? new Date(data.generatedAt) : null;
    const stamp = refreshed && !Number.isNaN(refreshed.getTime())
      ? ` · refreshed ${refreshed.toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" })}`
      : "";
    $("#policy-data-note").textContent = `${state.all.length.toLocaleString("en-IN")} policy/order records · ${years[years.length - 1] || ""}–${years[0] || ""}${stamp}`;
    readUrl();
    $("#policy-search").value = state.search;
    if (state.year) $("#policy-year").value = state.year;
    if (state.dept) $("#policy-dept").value = state.dept;
    $("#policy-sort").value = state.sort === "oldest" ? "oldest" : "newest";
    if ($("#policy-year").value !== state.year) state.year = "";
    if ($("#policy-dept").value !== state.dept) state.dept = "";
    apply();
  }

  function bind() {
    $("#policy-search-form").addEventListener("submit", (e) => {
      e.preventDefault();
      state.search = $("#policy-search").value.trim();
      apply();
    });
    let timer;
    $("#policy-search").addEventListener("input", (e) => {
      clearTimeout(timer);
      timer = setTimeout(() => { state.search = e.target.value.trim(); apply(); }, 180);
    });
    $("#policy-year").addEventListener("change", (e) => { state.year = e.target.value; apply(); });
    $("#policy-dept").addEventListener("change", (e) => { state.dept = e.target.value; apply(); });
    $("#policy-sort").addEventListener("change", (e) => { state.sort = e.target.value; apply(); });
    $$("[data-policy-term]").forEach((button) => {
      button.addEventListener("click", () => {
        state.search = button.dataset.policyTerm;
        state.year = "";
        state.dept = "";
        $("#policy-search").value = state.search;
        $("#policy-year").value = "";
        $("#policy-dept").value = "";
        apply();
      });
    });
    $("#policy-clear").addEventListener("click", reset);
    $("#policy-empty-clear").addEventListener("click", reset);
    $("#policy-load-more").addEventListener("click", () => { state.visible += PAGE_SIZE; render(); });
    $("#nav-toggle").addEventListener("click", () => {
      const nav = $("#site-nav");
      nav.classList.toggle("open");
      $("#nav-toggle").setAttribute("aria-expanded", nav.classList.contains("open"));
    });
  }

  fetch(DATA_URL)
    .then((r) => { if (!r.ok) throw new Error(`HTTP ${r.status}`); return r.json(); })
    .then((data) => { setup(data); bind(); })
    .catch((err) => {
      console.error(err);
      $("#policy-data-note").textContent = "Could not load the policy index.";
      $("#policy-count").textContent = "Unavailable";
    });
})();
