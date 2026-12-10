(() => {
  "use strict";

  const $ = (selector) => document.querySelector(selector);
  const esc = (value) => String(value ?? "")
    .replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;").replaceAll("'", "&#039;");

  const slug = new URLSearchParams(location.search).get("slug");
  const root = $("#detail-root");

  function dateLabel(value) {
    if (!value) return "";
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return value;
    return date.toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
  }

  function section(title, html) {
    if (!html || !html.trim()) return "";
    return `<section class="detail-section"><h2>${esc(title)}</h2><div class="prose">${html}</div></section>`;
  }

  function render(detail) {
    document.title = `${detail.name} — AP Scheme Hub`;
    $("#crumb-name").textContent = detail.name;

    const isAp = detail.level === "Andhra Pradesh";
    const facts = [
      ["Level", detail.level],
      ["Ministry", detail.ministry],
      ["Department", detail.department],
      ["Scheme type", detail.schemeType],
      ["Available in", detail.states?.length ? detail.states.join(", ") : "All India"],
      ["For", detail.targets?.length ? detail.targets.join(", ") : detail.schemeFor],
      ["DBT", detail.dbt ? "Direct Benefit Transfer" : "Not marked as DBT"],
      ["Open date", dateLabel(detail.openDate)],
      ["Close date", dateLabel(detail.closeDate)],
    ].filter(([, value]) => value);

    const tags = (detail.tags || []).map((tag) => `<span class="tag">${esc(tag)}</span>`).join("");
    const categories = (detail.categories || []).map((cat) => `<span class="badge soft">${esc(cat)}</span>`).join("");

    const application = (detail.application || []).map((entry) => `
      <section class="detail-section">
        <h2>How to apply — ${esc(entry.mode || "application process")}</h2>
        <div class="prose">${entry.html}</div>
      </section>`).join("");

    const faqs = (detail.faqs || []).map((faq) => `
      <details class="faq">
        <summary>${esc(faq.q)}</summary>
        <div class="prose">${faq.a}</div>
      </details>`).join("");

    const references = (detail.references || []).length ? `
      <section class="detail-section">
        <h2>Sources & references</h2>
        <div class="prose">
          <ul>${detail.references.map((ref) => `<li><a href="${esc(ref.url)}" target="_blank" rel="noopener">${esc(ref.title)} ↗</a></li>`).join("")}</ul>
        </div>
      </section>` : "";

    root.innerHTML = `
      <div class="detail-hero">
        <div class="detail-badges">
          <span class="badge ${isAp ? "ap" : "central"}">${esc(detail.level)}</span>
          ${categories}
        </div>
        <h1>${esc(detail.name)}</h1>
        <p class="detail-sub">${esc(detail.ministry || detail.department || "Government scheme")}</p>
        <div class="tag-list">${tags}</div>
      </div>

      <div class="detail-layout">
        <div class="detail-main">
          ${section("Overview", detail.detailedHtml)}
          ${section("Benefits", detail.benefitsHtml)}
          ${section("Eligibility", detail.eligibilityHtml)}
          ${section("Exclusions", detail.exclusionsHtml)}
          ${application}
          ${section("Documents required", detail.documentsHtml)}
          ${faqs ? `<section class="detail-section"><h2>Frequently asked questions</h2>${faqs}</section>` : ""}
          ${references}
        </div>

        <aside class="detail-side">
          <div class="side-card">
            <h3>At a glance</h3>
            <dl class="fact-list">
              ${facts.map(([label, value]) => `<div><dt>${esc(label)}</dt><dd>${esc(value)}</dd></div>`).join("")}
            </dl>
            <a class="button" href="${esc(detail.officialUrl)}" target="_blank" rel="noopener">Open on myScheme ↗</a>
            <p class="side-note">Official record on the Government of India’s myScheme portal.</p>
          </div>

          <div class="side-card apply-box">
            <h3>Check before you apply</h3>
            <p>Eligibility and deadlines can change. Use the official eligibility checker and confirm with the department.</p>
            <a class="button secondary" href="https://rules.myscheme.gov.in/en/check-eligibility/${encodeURIComponent(detail.slug)}/?source=myscheme&theme=light" target="_blank" rel="noopener">Check eligibility ↗</a>
          </div>

          <div class="side-card">
            <h3>Source</h3>
            <p class="side-note">Scheme data is compiled from myScheme. This page is an independent guide and is not an official government page.</p>
          </div>
        </aside>
      </div>`;
  }

  function error(message) {
    root.innerHTML = `<div class="detail-section error-page"><h1>Scheme not found</h1><p class="prose">${esc(message)}</p><a class="button" href="index.html#schemes">Browse all schemes</a></div>`;
  }

  if (!slug) {
    error("No scheme was selected.");
  } else {
    fetch(`data/schemes/${encodeURIComponent(slug)}.json`)
      .then((response) => {
        if (!response.ok) throw new Error(`Could not load ${slug}`);
        return response.json();
      })
      .then(render)
      .catch((err) => {
        console.error(err);
        error("This scheme could not be loaded. It may not be in the current catalogue.");
      });
  }

  $("#nav-toggle").addEventListener("click", () => {
    const nav = $("#site-nav");
    nav.classList.toggle("open");
    $("#nav-toggle").setAttribute("aria-expanded", nav.classList.contains("open"));
  });
})();
