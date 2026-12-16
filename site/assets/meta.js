(() => {
  "use strict";
  const versionEl = document.getElementById("site-version");
  const runEl = document.getElementById("site-last-run");
  if (!versionEl && !runEl) return;

  function timeAgo(date) {
    const mins = Math.max(0, Math.round((Date.now() - date.getTime()) / 60000));
    if (mins < 60) return `${mins}m ago`;
    if (mins < 1440) return `${Math.round(mins / 60)}h ago`;
    return `${Math.round(mins / 1440)}d ago`;
  }

  fetch(`data/site-meta.json?t=${Date.now()}`, { cache: "no-store" })
    .then((response) => {
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      return response.json();
    })
    .then((meta) => {
      if (versionEl) {
        versionEl.textContent = `site v${meta.version}${meta.commit ? ` · ${meta.commit}` : ""}`;
      }
      if (runEl && meta.lastRun) {
        const date = new Date(meta.lastRun);
        if (!Number.isNaN(date.getTime())) {
          const exact = date.toLocaleString("en-IN", {
            day: "numeric",
            month: "short",
            year: "numeric",
            hour: "2-digit",
            minute: "2-digit",
            timeZone: "Asia/Kolkata",
            timeZoneName: "short",
          });
          runEl.textContent = `last run ${exact} (${timeAgo(date)})`;
          const parts = [];
          if (meta.catalogGeneratedAt) parts.push(`schemes ${meta.catalogGeneratedAt}`);
          if (meta.apPoliciesGeneratedAt) parts.push(`AP policies ${meta.apPoliciesGeneratedAt}`);
          if (meta.centralPoliciesGeneratedAt) parts.push(`central ${meta.centralPoliciesGeneratedAt}`);
          if (parts.length) runEl.title = parts.join(" · ");
        }
      }
    })
    .catch(() => {});
})();
