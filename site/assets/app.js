(() => {
  "use strict";

  const PAGE_SIZE = 18;
  const state = {
    catalog: null,
    schemes: [],
    filtered: [],
    visible: PAGE_SIZE,
    search: "",
    level: "all",
    category: "",
    schemeFor: "",
    dbt: false,
    sort: "default",
  };

  const $ = (selector) => document.querySelector(selector);
  const $$ = (selector) => Array.from(document.querySelectorAll(selector));

  // The policy previews render after the first paint and push the
  // catalogue down, so a hash jump made at load time can land in the
  // wrong place. Re-align once all data sources have rendered.
  let hashRequested = Boolean(window.location.hash);

  function alignToHash() {
    if (!hashRequested || !window.location.hash) return;
    const id = decodeURIComponent(window.location.hash.slice(1));
    const target = id ? document.getElementById(id) : null;
    if (!target) return;
    const root = document.documentElement;
    const previous = root.style.scrollBehavior;
    root.style.scrollBehavior = "auto";
    target.scrollIntoView({ block: "start" });
    root.style.scrollBehavior = previous;
  }

  const esc = (value) => String(value ?? "")
    .replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;").replaceAll("'", "&#039;");

  function textBlob(scheme) {
    return [
      scheme.name, scheme.shortTitle, scheme.department, scheme.ministry,
      ...(scheme.categories || []), ...(scheme.subcategories || []),
      ...(scheme.tags || []), scheme.schemeFor, ...(scheme.targets || []),
      scheme.brief, scheme.level,
    ].join(" ").toLowerCase();
  }

  function matchSearch(scheme, query) {
    if (!query) return true;
    return textBlob(scheme).includes(query.toLowerCase());
  }

  function sorted(list) {
    const copy = [...list];
    if (state.sort === "az") {
      copy.sort((a, b) => a.name.localeCompare(b.name));
    } else if (state.sort === "newest") {
      copy.sort((a, b) => (b.openDate || "").localeCompare(a.openDate || "") || a.name.localeCompare(b.name));
    } else {
      copy.sort((a, b) => {
        const aAp = a.level === "Andhra Pradesh" ? 0 : 1;
        const bAp = b.level === "Andhra Pradesh" ? 0 : 1;
        return aAp - bAp || a.name.localeCompare(b.name);
      });
    }
    return copy;
  }

  function applyFilters() {
    state.filtered = sorted(state.schemes.filter((s) => {
      if (state.level !== "all" && s.level !== state.level) return false;
      if (state.category && !(s.categories || []).includes(state.category)) return false;
      if (state.schemeFor && s.schemeFor !== state.schemeFor) return false;
      if (state.dbt && !s.dbt) return false;
      return matchSearch(s, state.search);
    }));
    state.visible = PAGE_SIZE;
    render();
    syncUrl();
  }

  function render() {
    const grid = $("#scheme-grid");
    const empty = $("#empty-state");
    const loadMore = $("#load-more");
    const total = state.filtered.length;
    const shown = state.filtered.slice(0, state.visible);

    $("#result-count").textContent = total === 0
      ? "No schemes found"
      : `Showing ${shown.length} of ${total} scheme${total === 1 ? "" : "s"}`;

    grid.innerHTML = shown.map((s) => {
      const cat = (s.categories || [])[0] || "Government scheme";
      const tags = (s.tags || []).slice(0, 3).map((t) => `<span class="tag">${esc(t)}</span>`).join("");
      const dept = s.department || s.ministry || "Government of India";
      const brief = (s.brief || "").trim();
      return `
        <article class="scheme-card">
          <div class="card-top">
            <span class="badge ${s.level === "Andhra Pradesh" ? "ap" : "central"}">${esc(s.level)}</span>
            <span class="card-cat">${esc(cat)}</span>
          </div>
          <h3><a href="scheme.html?slug=${encodeURIComponent(s.slug)}">${esc(s.name)}</a></h3>
          <p class="card-dept">${esc(dept)}</p>
          <p class="card-brief">${esc(brief)}</p>
          <div class="card-tags">${tags}</div>
          <a class="card-link" href="scheme.html?slug=${encodeURIComponent(s.slug)}">View scheme →</a>
        </article>`;
    }).join("");

    empty.hidden = total !== 0;
    grid.hidden = total === 0;
    loadMore.hidden = shown.length >= total;
  }

  function syncUrl() {
    const params = new URLSearchParams();
    if (state.search) params.set("q", state.search);
    if (state.level !== "all") params.set("level", state.level);
    if (state.category) params.set("category", state.category);
    if (state.schemeFor) params.set("for", state.schemeFor);
    if (state.dbt) params.set("dbt", "1");
    if (state.sort !== "default") params.set("sort", state.sort);
    const next = params.toString();
    history.replaceState(null, "", next ? `?${next}#schemes` : "#schemes");
  }

  function readUrl() {
    const params = new URLSearchParams(location.search);
    state.search = params.get("q") || "";
    state.level = params.get("level") || "all";
    state.category = params.get("category") || "";
    state.schemeFor = params.get("for") || "";
    state.dbt = params.get("dbt") === "1";
    state.sort = params.get("sort") || "default";
  }

  function resetFilters(keepSearch = false) {
    state.level = "all";
    state.category = "";
    state.schemeFor = "";
    state.dbt = false;
    state.sort = "default";
    if (!keepSearch) state.search = "";
    $("#hero-search").value = state.search;
    $$('input[name="level"]').forEach((el) => { el.checked = el.value === "all"; });
    $("#filter-category").value = "";
    $("#filter-for").value = "";
    $("#filter-sort").value = "default";
    $("#filter-dbt").checked = false;
    applyFilters();
  }

  function fillSelect(id, values) {
    const select = $(id);
    for (const value of values) {
      const option = document.createElement("option");
      option.value = value;
      option.textContent = value;
      select.appendChild(option);
    }
  }

  function countByCategory(category) {
    return state.schemes.filter((s) => (s.categories || []).includes(category)).length;
  }

  function countBySearch(term) {
    return state.schemes.filter((s) => textBlob(s).includes(term.toLowerCase())).length;
  }

  function setup(data) {
    state.catalog = data;
    state.schemes = data.schemes || [];
    const categories = [...new Set(state.schemes.flatMap((s) => s.categories || []))].sort();
    const schemeFor = [...new Set(state.schemes.map((s) => s.schemeFor).filter(Boolean))].sort();

    fillSelect("#filter-category", categories);
    fillSelect("#filter-for", schemeFor);

    $("#stat-total").textContent = data.total.toLocaleString("en-IN");
    $("#stat-ap").textContent = data.apCount.toLocaleString("en-IN");
    $("#stat-categories").textContent = categories.length;
    $("#count-all").textContent = data.total.toLocaleString("en-IN");
    $("#count-ap").textContent = data.apCount.toLocaleString("en-IN");
    $("#count-central").textContent = data.centralCount.toLocaleString("en-IN");
    $("#art-ap-count").textContent = data.apCount.toLocaleString("en-IN");
    $("#art-central-count").textContent = data.centralCount.toLocaleString("en-IN");

    const updated = data.generatedAt ? new Date(data.generatedAt) : null;
    $("#data-note").textContent = `${data.total.toLocaleString("en-IN")} schemes${updated ? ` · updated ${updated.toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" })}` : ""}`;

    for (const el of $$("[data-count-for]")) {
      const key = el.dataset.countFor;
      const count = key.includes(",") ? countByCategory(key) : countBySearch(key);
      el.textContent = count.toLocaleString("en-IN");
    }

    // Restore URL state after select options exist.
    readUrl();
    if (!["all", "Andhra Pradesh", "Central"].includes(state.level)) state.level = "all";
    if (!["default", "newest", "az"].includes(state.sort)) state.sort = "default";
    $("#hero-search").value = state.search;
    const selectedCategory = $("#filter-category");
    if (state.category && ![...selectedCategory.options].some((o) => o.value === state.category)) {
      state.category = "";
    } else {
      selectedCategory.value = state.category;
    }
    const selectedFor = $("#filter-for");
    if (state.schemeFor && ![...selectedFor.options].some((o) => o.value === state.schemeFor)) {
      state.schemeFor = "";
    } else {
      selectedFor.value = state.schemeFor;
    }
    const levelInput = $$('input[name="level"]').find((el) => el.value === state.level);
    if (levelInput) levelInput.checked = true;
    $("#filter-sort").value = state.sort;
    $("#filter-dbt").checked = state.dbt;

    applyFilters();
  }

  function bind() {
    $("#hero-search-form").addEventListener("submit", (event) => {
      event.preventDefault();
      state.search = $("#hero-search").value.trim();
      applyFilters();
      $("#schemes").scrollIntoView({ behavior: "smooth", block: "start" });
    });

    let searchTimer;
    $("#hero-search").addEventListener("input", (event) => {
      clearTimeout(searchTimer);
      searchTimer = setTimeout(() => {
        state.search = event.target.value.trim();
        applyFilters();
      }, 160);
    });

    $$("[data-search]").forEach((button) => {
      button.addEventListener("click", () => {
        state.search = button.dataset.search;
        state.level = "all";
        state.category = "";
        state.schemeFor = "";
        state.dbt = false;
        $("#hero-search").value = state.search;
        $$('input[name="level"]').forEach((el) => { el.checked = el.value === "all"; });
        $("#filter-category").value = "";
        $("#filter-for").value = "";
        $("#filter-dbt").checked = false;
        applyFilters();
        $("#schemes").scrollIntoView({ behavior: "smooth", block: "start" });
      });
    });

    $$("[data-category]").forEach((button) => {
      button.addEventListener("click", () => {
        state.category = button.dataset.category;
        state.search = "";
        state.level = "all";
        state.schemeFor = "";
        state.dbt = false;
        $("#hero-search").value = "";
        $$('input[name="level"]').forEach((el) => { el.checked = el.value === "all"; });
        $("#filter-category").value = state.category;
        $("#filter-for").value = "";
        $("#filter-dbt").checked = false;
        applyFilters();
        $("#schemes").scrollIntoView({ behavior: "smooth", block: "start" });
      });
    });

    $$('input[name="level"]').forEach((input) => {
      input.addEventListener("change", () => {
        state.level = input.value;
        applyFilters();
      });
    });
    $("#filter-category").addEventListener("change", (e) => {
      state.category = e.target.value;
      applyFilters();
    });
    $("#filter-for").addEventListener("change", (e) => {
      state.schemeFor = e.target.value;
      applyFilters();
    });
    $("#filter-sort").addEventListener("change", (e) => {
      state.sort = e.target.value;
      applyFilters();
    });
    $("#filter-dbt").addEventListener("change", (e) => {
      state.dbt = e.target.checked;
      applyFilters();
    });
    $("#clear-filters").addEventListener("click", () => resetFilters(false));
    $("#empty-clear").addEventListener("click", () => resetFilters(false));

    $("#load-more").addEventListener("click", () => {
      state.visible += PAGE_SIZE;
      render();
    });

    const filters = $("#filters");
    const toggle = $("#filter-toggle");
    toggle.addEventListener("click", () => {
      filters.classList.toggle("open");
      toggle.setAttribute("aria-expanded", filters.classList.contains("open"));
    });
    $("#filters-close").addEventListener("click", () => {
      filters.classList.remove("open");
      toggle.setAttribute("aria-expanded", "false");
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") filters.classList.remove("open");
    });
    document.addEventListener("click", (e) => {
      if (window.innerWidth <= 760 && filters.classList.contains("open") &&
          !filters.contains(e.target) && e.target !== toggle) {
        filters.classList.remove("open");
      }
    });

    $("#nav-toggle").addEventListener("click", () => {
      const nav = $("#site-nav");
      nav.classList.toggle("open");
      $("#nav-toggle").setAttribute("aria-expanded", nav.classList.contains("open"));
    });
  }

  let pendingSources = 3;
  function sourceSettled() {
    pendingSources -= 1;
    if (pendingSources > 0) return;
    requestAnimationFrame(() => requestAnimationFrame(alignToHash));
  }

  window.addEventListener("hashchange", () => { hashRequested = true; });

  fetch("data/catalog.json")
    .then((response) => {
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      return response.json();
    })
    .then((data) => {
      setup(data);
      bind();
    })
    .catch((error) => {
      console.error(error);
      $("#data-note").textContent = "Could not load the scheme catalogue.";
      $("#scheme-grid").innerHTML = '<div class="empty-state"><h3>Catalogue unavailable</h3><p>Check that data/catalog.json is present.</p></div>';
    })
    .finally(sourceSettled);

  fetch("data/policies-latest.json")
    .then((response) => {
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      return response.json();
    })
    .then((data) => {
      const list = (data.policies || []).slice(0, 3);
      if (data.total) $("#stat-policies").textContent = Number(data.total).toLocaleString("en-IN");
      if (!list.length) return;
      $("#policy-grid").innerHTML = list.map((p) => `
        <article class="policy-card">
          <div class="card-top">
            <span class="badge ap">AP G.O.</span>
            <span class="policy-date">${esc(p.date ? new Date(p.date).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" }) : "")}</span>
          </div>
          <h3><a href="${esc(p.url)}" target="_blank" rel="noopener">${esc(p.title)}</a></h3>
          <p class="card-dept">${esc(p.department || "Government of Andhra Pradesh")}</p>
          <div class="policy-meta">
            ${p.goNo ? `<span>${esc(p.goNo)}</span>` : ""}
            ${p.category ? `<span>${esc(p.category)}</span>` : ""}
          </div>
          <a class="card-link" href="${esc(p.url)}" target="_blank" rel="noopener">Open G.O. PDF →</a>
        </article>`).join("");
    })
    .catch(() => {
      const section = document.querySelector(".policy-preview");
      if (section) section.hidden = true;
    })
    .finally(sourceSettled);

  fetch("data/central-policies-latest.json")
    .then((response) => {
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      return response.json();
    })
    .then((data) => {
      const list = (data.policies || []).slice(0, 3);
      if (data.total) $("#stat-central-policies").textContent = Number(data.total).toLocaleString("en-IN");
      if (!list.length) return;
      $("#central-policy-grid").innerHTML = list.map((p) => {
        const isPib = p.source === "PIB";
        const isCurated = p.source === "MoRTH";
        const badge = isPib ? "PIB Release" : isCurated ? "MoRTH" : "Central Order";
        const dept = p.department || (isPib ? "Press Information Bureau" : isCurated ? "Ministry of Road Transport and Highways" : "Government of India");
        const link = isPib ? "Open PIB release →" : isCurated ? "Open announcement →" : "Open gazette PDF →";
        return `
        <article class="policy-card">
          <div class="card-top">
            <span class="badge central">${badge}</span>
            <span class="policy-date">${esc(p.date ? new Date(p.date).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" }) : "")}</span>
          </div>
          <h3><a href="${esc(p.url)}" target="_blank" rel="noopener">${esc(p.title)}</a></h3>
          <p class="card-dept">${esc(dept)}</p>
          <div class="policy-meta">
            ${p.goNo ? `<span>${esc(p.goNo)}</span>` : ""}
            ${p.category ? `<span>${esc(p.category)}</span>` : ""}
          </div>
          <a class="card-link" href="${esc(p.url)}" target="_blank" rel="noopener">${link}</a>
        </article>`;
      }).join("");
    })
    .catch(() => {
      const section = document.querySelector(".central-preview");
      if (section) section.hidden = true;
    })
    .finally(sourceSettled);
})();
