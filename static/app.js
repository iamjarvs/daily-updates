(() => {
  const REVIEWED_KEY = "daily_updates_reviewed_v1";

  const state = {
    view: "all", // all | news_press | forums | reddit | linkedin | ai_field_intel | favourites | runs
    subSource: "all",
    favouritesOnly: false,
    days: "",
    sort: "published",
    query: "",
    layout: "cards", // cards | table
    hideReviewed: false,
    mentions: [],
    runs: [],
    stats: null,
    reviewedIds: loadReviewedSet(),
  };

  const VIEW_META = {
    all: {
      title: "All Brand Mentions",
      subtitle:
        "Third-party news coverage, tech forums, GitHub, Reddit, and LinkedIn posts — deduplicated with press syndications consolidated.",
      panelTitle: "Brand Mentions Feed",
      panelDesc: "Showing deduplicated third-party brand mentions only. Official company posts are automatically excluded.",
    },
    news_press: {
      title: "News & Press",
      subtitle:
        "Editorial coverage and press releases picked up by external publications, grouped to avoid syndication clutter.",
      panelTitle: "News & Press Coverage",
      panelDesc: "Syndicated press wires and partner pickups consolidated into a single card per announcement.",
    },
    forums: {
      title: "Tech Forums & GitHub",
      subtitle:
        "Direct brand mentions across Hacker News, NVIDIA Developer Forums, GitHub Issues & Discussions, Lobste.rs, Kubernetes Discuss, NANOG, and Network Engineering SE.",
      panelTitle: "Tech Forums & GitHub Mentions",
      panelDesc: "Practitioner and developer discussions referencing the platform across engineering communities.",
    },
    reddit: {
      title: "Reddit",
      subtitle: "Community discussions and threads mentioning the topic across external subreddits.",
      panelTitle: "Reddit Discussions",
      panelDesc: "External subreddit discussions only (official subreddits and accounts excluded).",
    },
    linkedin: {
      title: "LinkedIn",
      subtitle: "Third-party LinkedIn posts, partner announcements, and practitioner commentary (company posts excluded).",
      panelTitle: "LinkedIn Posts",
      panelDesc: "External LinkedIn commentary only (official company and team self-posts excluded).",
    },
    ai_field_intel: {
      title: "AI Fabric Field Intel",
      subtitle:
        "Practitioner discussions, DIY failures, bugs, and real-world lessons on automating networks for AI/GPU clusters — competitor marketing excluded.",
      panelTitle: "AI Cluster Network Automation — Field Intel",
      panelDesc: "Real operator pain points across RoCEv2, InfiniBand, Spectrum-X, SONiC, Cumulus, FRR, NVL72, and multi-tenant GPU networking.",
    },
    favourites: {
      title: "Favourites",
      subtitle: "Your starred mentions and AI Fabric Field Intel items, saved across devices for quick reference.",
      panelTitle: "Saved Favourites",
      panelDesc: "Click the star button on any card or table row to add or remove items from your favourites.",
    },
    community: {
      title: "Community & Social",
      subtitle: "All LinkedIn posts, Reddit threads, GitHub issues, and engineering forum discussions across both Brand Mentions and AI Fabric Field Intel.",
      panelTitle: "Community & Social Feed",
      panelDesc: "Showing all social and technical community items across both Brand Mentions and AI Fabric Field Intel.",
    },
    runs: {
      title: "Sync Runs",
      subtitle: "History of automated crawls, including items ingested, syndications merged, and duplicates skipped.",
      panelTitle: "Scheduled Sync History",
      panelDesc: "Audit log of every automated crawl pushed to this portal.",
    },
  };

  const els = {
    sidebar: document.getElementById("sidebar"),
    mainWrapper: document.getElementById("main-wrapper"),
    backdrop: document.getElementById("mobile-backdrop"),
    sidebarToggle: document.getElementById("sidebar-toggle-btn"),
    mobileClose: document.getElementById("mobile-close-btn"),
    searchInput: document.getElementById("global-search"),
    refreshBtn: document.getElementById("refresh-btn"),
    sourceFilterSelect: document.getElementById("source-filter-select"),
    sortSelect: document.getElementById("sort-select"),
    favouritesOnlyWrap: document.getElementById("favourites-only-wrap"),
    favouritesOnlyToggle: document.getElementById("favourites-only-toggle"),
    hideReviewedToggle: document.getElementById("hide-reviewed-toggle"),

    pageTitle: document.getElementById("page-title"),
    pageSubtitle: document.getElementById("page-subtitle"),
    breadcrumbCurrent: document.getElementById("breadcrumb-current"),
    panelTitle: document.getElementById("panel-title"),
    panelDesc: document.getElementById("panel-desc"),

    headerSyncText: document.getElementById("header-sync-text"),
    sidebarLastSync: document.getElementById("sidebar-last-sync"),

    kpiTotal: document.getElementById("kpi-total"),
    kpi24hBadge: document.getElementById("kpi-24h-badge"),
    kpiNews: document.getElementById("kpi-news"),
    kpiSyndicatedBadge: document.getElementById("kpi-syndicated-badge"),
    kpiIntel: document.getElementById("kpi-intel"),
    kpiIntelBadge: document.getElementById("kpi-intel-badge"),
    kpiCommunity: document.getElementById("kpi-community"),

    navCountAll: document.getElementById("nav-count-all"),
    navCountNews: document.getElementById("nav-count-news"),
    navCountForums: document.getElementById("nav-count-forums"),
    navCountReddit: document.getElementById("nav-count-reddit"),
    navCountLinkedin: document.getElementById("nav-count-linkedin"),
    navCountIntel: document.getElementById("nav-count-intel"),
    navCountFavourites: document.getElementById("nav-count-favourites"),
    navCountRuns: document.getElementById("nav-count-runs"),

    mentionsSection: document.getElementById("mentions-section"),
    mentionsLoading: document.getElementById("mentions-loading"),
    mentionsEmpty: document.getElementById("mentions-empty"),
    emptyStateCopy: document.getElementById("empty-state-copy"),
    mentionsCards: document.getElementById("mentions-cards"),
    mentionsTableWrap: document.getElementById("mentions-table-wrap"),
    mentionsTableBody: document.getElementById("mentions-table-body"),

    runsSection: document.getElementById("runs-section"),
    runsEmpty: document.getElementById("runs-empty"),
    runsTableWrap: document.getElementById("runs-table-wrap"),
    runsTableBody: document.getElementById("runs-table-body"),
  };

  function loadReviewedSet() {
    try {
      const raw = localStorage.getItem(REVIEWED_KEY);
      if (!raw) return new Set();
      return new Set(JSON.parse(raw));
    } catch {
      return new Set();
    }
  }

  function saveReviewedSet() {
    try {
      localStorage.setItem(REVIEWED_KEY, JSON.stringify([...state.reviewedIds]));
    } catch {
      // Ignore storage quota errors
    }
  }

  function toggleReviewed(id) {
    if (state.reviewedIds.has(id)) {
      state.reviewedIds.delete(id);
    } else {
      state.reviewedIds.add(id);
    }
    saveReviewedSet();
    renderMentions();
  }

  async function toggleFavourite(id) {
    const target = state.mentions.find((m) => m.id === id);
    if (!target) return;
    const prev = Boolean(target.is_favourite);
    const next = !prev;

    // Optimistic UI update
    target.is_favourite = next;
    if (state.stats) {
      state.stats.favourites_total = Math.max(0, (state.stats.favourites_total ?? 0) + (next ? 1 : -1));
      if (els.navCountFavourites) {
        els.navCountFavourites.textContent = state.stats.favourites_total;
      }
    }
    if (!next && (state.view === "favourites" || state.favouritesOnly)) {
      state.mentions = state.mentions.filter((m) => m.id !== id);
    }
    renderMentions();

    try {
      const res = await fetch(`/api/mentions/${id}/favourite`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ is_favourite: next }),
      });
      if (!res.ok) throw new Error("Failed to update favourite");
      const data = await res.json();
      if (state.stats && typeof data.favourites_total === "number") {
        state.stats.favourites_total = data.favourites_total;
        if (els.navCountFavourites) {
          els.navCountFavourites.textContent = data.favourites_total;
        }
      }
    } catch (err) {
      console.error(err);
      // Roll back by refreshing from server
      await refreshAll();
    }
  }

  function escapeHtml(value) {
    return String(value ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function formatDateUK(isoStr) {
    if (!isoStr) return "—";
    const dt = new Date(isoStr);
    if (Number.isNaN(dt.getTime())) return isoStr;
    return new Intl.DateTimeFormat("en-GB", {
      day: "2-digit",
      month: "short",
      year: "numeric",
    }).format(dt);
  }

  function formatDateTimeUK(isoStr) {
    if (!isoStr) return "—";
    const dt = new Date(isoStr);
    if (Number.isNaN(dt.getTime())) return isoStr;
    return new Intl.DateTimeFormat("en-GB", {
      day: "2-digit",
      month: "short",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      timeZone: "Europe/London",
    }).format(dt);
  }

  function formatRelative(isoStr) {
    if (!isoStr) return "Never";
    const dt = new Date(isoStr);
    if (Number.isNaN(dt.getTime())) return isoStr;
    const diffSec = Math.round((Date.now() - dt.getTime()) / 1000);
    if (diffSec < 60) return "Just now";
    const diffMin = Math.round(diffSec / 60);
    if (diffMin < 60) return `${diffMin}m ago`;
    const diffHr = Math.round(diffMin / 60);
    if (diffHr < 48) return `${diffHr}h ago`;
    const diffDay = Math.round(diffHr / 24);
    return `${diffDay}d ago`;
  }

  function sourceBadgeHtml(sourceType) {
    switch (sourceType) {
      case "press_release":
        return '<span class="badge badge-light-primary">Press Release</span>';
      case "news":
        return '<span class="badge badge-light-info">News</span>';
      case "reddit":
        return '<span class="badge badge-light-warning">Reddit</span>';
      case "linkedin":
        return '<span class="badge badge-light-success">LinkedIn</span>';
      case "hackernews":
        return '<span class="badge badge-light-warning">Hacker News</span>';
      case "nvidia_forum":
        return '<span class="badge badge-light-success">NVIDIA Forums</span>';
      case "github":
        return '<span class="badge badge-light-neutral">GitHub</span>';
      case "lobsters":
        return '<span class="badge badge-light-error">Lobste.rs</span>';
      case "k8s_discuss":
        return '<span class="badge badge-light-info">K8s Discuss</span>';
      case "nanog":
        return '<span class="badge badge-light-info">NANOG</span>';
      case "neteng_se":
        return '<span class="badge badge-light-info">NetEng SE</span>';
      case "forum":
        return '<span class="badge badge-light-neutral">Tech Forum</span>';
      default:
        return `<span class="badge badge-light-neutral">${escapeHtml(sourceType)}</span>`;
    }
  }

  function runStatusBadgeHtml(status) {
    if (status === "success") return '<span class="badge badge-light-success">Success</span>';
    if (status === "partial") return '<span class="badge badge-light-warning">Partial</span>';
    return '<span class="badge badge-light-error">Error</span>';
  }

  async function fetchStats() {
    const res = await fetch("/api/stats");
    if (!res.ok) throw new Error("Failed to load stats");
    state.stats = await res.json();
    renderStats();
  }

  async function fetchMentions() {
    els.mentionsLoading.classList.remove("hidden");
    els.mentionsEmpty.classList.add("hidden");
    els.mentionsCards.classList.add("hidden");
    els.mentionsTableWrap.classList.add("hidden");

    const params = new URLSearchParams();
    if (state.view === "favourites") {
      params.set("favourites_only", "true");
      if (state.subSource && state.subSource !== "all") {
        params.set("source", state.subSource);
      }
    } else if (state.view === "community") {
      params.set("source", state.subSource && state.subSource !== "all" ? state.subSource : "community");
      if (state.favouritesOnly) params.set("favourites_only", "true");
    } else if (state.view === "ai_field_intel") {
      params.set("category", "ai_field_intel");
      if (state.subSource && state.subSource !== "all") {
        params.set("source", state.subSource);
      }
      if (state.favouritesOnly) params.set("favourites_only", "true");
    } else if (state.view !== "runs") {
      params.set("category", "brand_mention");
      if (state.view === "forums") {
        params.set("source", state.subSource && state.subSource !== "all" ? state.subSource : "forums");
      } else if (state.view !== "all") {
        params.set("source", state.view);
      }
      if (state.favouritesOnly) params.set("favourites_only", "true");
    }
    if (state.days) params.set("days", state.days);
    if (state.query.trim()) params.set("q", state.query.trim());
    params.set("sort", state.sort);
    params.set("limit", "200");

    const res = await fetch(`/api/mentions?${params.toString()}`);
    if (!res.ok) throw new Error("Failed to load mentions");
    const data = await res.json();
    state.mentions = data.items || [];
    els.mentionsLoading.classList.add("hidden");
    renderMentions();
  }

  async function fetchRuns() {
    const res = await fetch("/api/runs?limit=50");
    if (!res.ok) throw new Error("Failed to load runs");
    const data = await res.json();
    state.runs = data.runs || [];
    renderRuns();
  }

  function renderStats() {
    const s = state.stats;
    if (!s) return;

    const brandTotal = s.brand_mentions_total ?? s.total_mentions ?? 0;
    const intelTotal = s.ai_field_intel_total ?? 0;
    const brandNews = s.news_and_press ?? 0;
    const brandForums = s.brand_forums_total ?? 0;
    const brandReddit = s.brand_by_source?.reddit ?? s.by_source?.reddit ?? 0;
    const brandLinkedin = s.brand_by_source?.linkedin ?? s.by_source?.linkedin ?? 0;
    const allCommunity = (s.all_forums_total ?? 0) + (s.by_source?.reddit ?? 0) + (s.by_source?.linkedin ?? 0);

    els.kpiTotal.textContent = brandTotal;
    els.kpi24hBadge.textContent = `+${s.brand_new_last_24h ?? s.new_last_24h ?? 0} in 24h`;
    els.kpiNews.textContent = brandNews;
    els.kpiSyndicatedBadge.textContent = `${s.syndicated_pickups_consolidated ?? 0} pickups grouped`;
    els.kpiIntel.textContent = intelTotal;
    els.kpiIntelBadge.textContent =
      (s.intel_new_last_24h ?? 0) > 0 ? `+${s.intel_new_last_24h} in 24h` : "Practitioner Signal";
    els.kpiCommunity.textContent = allCommunity;

    els.navCountAll.textContent = brandTotal;
    els.navCountNews.textContent = brandNews;
    els.navCountForums.textContent = brandForums;
    els.navCountReddit.textContent = brandReddit;
    els.navCountLinkedin.textContent = brandLinkedin;
    els.navCountIntel.textContent = intelTotal;
    if (els.navCountFavourites) {
      els.navCountFavourites.textContent = s.favourites_total ?? 0;
    }
    els.navCountRuns.textContent = s.total_runs ?? 0;

    if (s.latest_run && s.latest_run.completed_at) {
      els.headerSyncText.textContent = `Last sync ${formatRelative(s.latest_run.completed_at)}`;
      els.sidebarLastSync.textContent = `Last checked ${formatDateTimeUK(s.latest_run.completed_at)} UK`;
    } else {
      els.headerSyncText.textContent = "Awaiting first sync";
      els.sidebarLastSync.textContent = "Awaiting first sync run";
    }
  }

  function getFilteredMentions() {
    if (!state.hideReviewed) return state.mentions;
    return state.mentions.filter((item) => !state.reviewedIds.has(item.id));
  }

  function renderMentions() {
    const items = getFilteredMentions();
    if (!items.length) {
      els.mentionsCards.classList.add("hidden");
      els.mentionsTableWrap.classList.add("hidden");
      els.mentionsEmpty.classList.remove("hidden");
      if (state.query.trim()) {
        els.emptyStateCopy.textContent = `No mentions matched "${state.query.trim()}". Try broadening your search or timeframe.`;
      } else if (state.view === "favourites" || state.favouritesOnly) {
        els.emptyStateCopy.textContent = "No favourited posts in this view yet. Click the star button on any item to save it here.";
      } else if (state.hideReviewed && state.mentions.length > 0) {
        els.emptyStateCopy.textContent = "All mentions in this view have been marked as reviewed.";
      } else {
        els.emptyStateCopy.textContent =
          "New third-party mentions from news outlets, tech forums, Reddit, and LinkedIn will appear here after the next scheduled check.";
      }
      return;
    }

    els.mentionsEmpty.classList.add("hidden");

    if (state.layout === "table") {
      els.mentionsCards.classList.add("hidden");
      els.mentionsTableWrap.classList.remove("hidden");
      els.mentionsTableBody.innerHTML = items.map(renderMentionRow).join("");
    } else {
      els.mentionsTableWrap.classList.add("hidden");
      els.mentionsCards.classList.remove("hidden");
      els.mentionsCards.innerHTML = items.map(renderMentionCard).join("");
    }

    document.querySelectorAll("[data-review-id]").forEach((btn) => {
      btn.addEventListener("click", () => {
        toggleReviewed(Number(btn.getAttribute("data-review-id")));
      });
    });

    document.querySelectorAll("[data-fav-id]").forEach((btn) => {
      btn.addEventListener("click", () => {
        toggleFavourite(Number(btn.getAttribute("data-fav-id")));
      });
    });
  }

  function starIconSvg(filled) {
    return `<svg width="14" height="14" viewBox="0 0 24 24" fill="${filled ? "currentColor" : "none"}" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"></polygon></svg>`;
  }

  function renderMentionCard(item) {
    const isReviewed = state.reviewedIds.has(item.id);
    const isFav = Boolean(item.is_favourite);
    const also = item.also_listed_on || [];
    const authorHtml = item.author
      ? `<span class="meta-dot">•</span><span class="mention-author">By ${escapeHtml(item.author)}</span>`
      : "";
    const categoryPillHtml =
      state.view === "favourites" || state.view === "community"
        ? item.category === "ai_field_intel"
          ? '<span class="badge badge-light-warning">AI Field Intel</span>'
          : '<span class="badge badge-light-primary">Brand Mention</span>'
        : "";

    const syndicationHtml = also.length
      ? `
      <div class="syndication-box">
        <div class="syndication-label">Similar information also listed on ${also.length} ${also.length === 1 ? "site" : "sites"}:</div>
        <div class="syndication-pills">
          ${also
            .map(
              (s) => `
              <a class="syndication-pill" href="${escapeHtml(s.url)}" target="_blank" rel="noopener noreferrer">
                <span>${escapeHtml(s.site)}</span>
                <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                  <path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"></path>
                  <polyline points="15 3 21 3 21 9"></polyline>
                  <line x1="10" y1="14" x2="21" y2="3"></line>
                </svg>
              </a>`
            )
            .join("")}
        </div>
      </div>`
      : "";

    const tagsHtml = (item.tags || [])
      .map((tag) => `<span class="badge badge-light-neutral">#${escapeHtml(tag)}</span>`)
      .join("");

    return `
      <article class="mention-card ${isReviewed ? "reviewed" : ""} ${isFav ? "favourited" : ""}">
        <div class="mention-top-row">
          <div class="mention-meta-left">
            ${categoryPillHtml}
            ${sourceBadgeHtml(item.source_type)}
            <span class="mention-outlet">${escapeHtml(item.outlet)}</span>
            ${authorHtml}
          </div>
          <span class="mention-date" title="Discovered ${escapeHtml(formatDateTimeUK(item.discovered_at))} UK">
            Published ${escapeHtml(formatDateUK(item.published_at))}
          </span>
        </div>

        <h3 class="mention-headline">
          <a href="${escapeHtml(item.canonical_url)}" target="_blank" rel="noopener noreferrer">
            ${escapeHtml(item.title)}
          </a>
        </h3>

        ${item.summary ? `<p class="mention-summary">${escapeHtml(item.summary)}</p>` : ""}

        ${syndicationHtml}

        <div class="mention-footer">
          <div class="mention-tags">${tagsHtml}</div>
          <div class="mention-actions">
            <button type="button" class="fav-btn ${isFav ? "is-favourite" : ""}" data-fav-id="${item.id}" aria-pressed="${isFav}" title="${isFav ? "Remove from favourites" : "Add to favourites"}">
              ${starIconSvg(isFav)}
              <span>${isFav ? "Favourited" : "Favourite"}</span>
            </button>
            <button type="button" class="review-btn ${isReviewed ? "is-reviewed" : ""}" data-review-id="${item.id}">
              ${isReviewed ? "✓ Reviewed" : "Mark reviewed"}
            </button>
            <a class="action-link" href="${escapeHtml(item.canonical_url)}" target="_blank" rel="noopener noreferrer">
              Open source
              <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                <path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"></path>
                <polyline points="15 3 21 3 21 9"></polyline>
                <line x1="10" y1="14" x2="21" y2="3"></line>
              </svg>
            </a>
          </div>
        </div>
      </article>
    `;
  }

  function renderMentionRow(item) {
    const isReviewed = state.reviewedIds.has(item.id);
    const isFav = Boolean(item.is_favourite);
    const also = item.also_listed_on || [];
    const alsoSummary = also.length
      ? also
          .map(
            (s) =>
              `<a href="${escapeHtml(s.url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(s.site)}</a>`
          )
          .join(", ")
      : '<span class="mention-date">Single source</span>';

    return `
      <tr class="${isFav ? "row-favourited" : ""}">
        <td>${sourceBadgeHtml(item.source_type)}</td>
        <td>
          <a class="table-headline" href="${escapeHtml(item.canonical_url)}" target="_blank" rel="noopener noreferrer">
            ${escapeHtml(item.title)}
          </a>
          <div class="table-summary">${escapeHtml(item.summary || "")}</div>
        </td>
        <td>
          <div class="mention-outlet">${escapeHtml(item.outlet)}</div>
          ${item.author ? `<div class="mention-author">${escapeHtml(item.author)}</div>` : ""}
        </td>
        <td style="white-space: nowrap;">${escapeHtml(formatDateUK(item.published_at))}</td>
        <td>${alsoSummary}</td>
        <td>
          <div class="table-status-actions">
            <button type="button" class="fav-btn fav-btn-icon ${isFav ? "is-favourite" : ""}" data-fav-id="${item.id}" aria-pressed="${isFav}" title="${isFav ? "Remove from favourites" : "Add to favourites"}">
              ${starIconSvg(isFav)}
            </button>
            <button type="button" class="review-btn ${isReviewed ? "is-reviewed" : ""}" data-review-id="${item.id}">
              ${isReviewed ? "✓ Reviewed" : "Unread"}
            </button>
          </div>
        </td>
      </tr>
    `;
  }

  function renderRuns() {
    if (!state.runs.length) {
      els.runsTableWrap.classList.add("hidden");
      els.runsEmpty.classList.remove("hidden");
      return;
    }

    els.runsEmpty.classList.add("hidden");
    els.runsTableWrap.classList.remove("hidden");
    els.runsTableBody.innerHTML = state.runs
      .map((run) => {
        const sources = (run.sources_checked || [])
          .map((s) => `<span class="badge badge-light-neutral">${escapeHtml(s)}</span>`)
          .join(" ");
        return `
          <tr>
            <td><strong>#${run.id}</strong></td>
            <td style="white-space: nowrap;">${escapeHtml(formatDateTimeUK(run.completed_at))}</td>
            <td>${runStatusBadgeHtml(run.status)}</td>
            <td><div style="display:flex;flex-wrap:wrap;gap:4px;">${sources}</div></td>
            <td><strong>${run.new_mentions}</strong></td>
            <td>${run.syndications_merged}</td>
            <td>${run.duplicates_skipped}</td>
            <td style="max-width:340px;">${escapeHtml(run.notes || "—")}</td>
          </tr>
        `;
      })
      .join("");
  }

  function setView(viewName) {
    state.view = viewName;
    state.subSource = "all";
    if (els.sourceFilterSelect) {
      els.sourceFilterSelect.value = "all";
      const showSubFilter =
        viewName === "ai_field_intel" ||
        viewName === "forums" ||
        viewName === "favourites" ||
        viewName === "community";
      els.sourceFilterSelect.classList.toggle("hidden", !showSubFilter);
    }
    if (els.favouritesOnlyWrap) {
      els.favouritesOnlyWrap.classList.toggle("hidden", viewName === "favourites");
    }
    const meta = VIEW_META[viewName] || VIEW_META.all;
    els.pageTitle.textContent = meta.title;
    els.pageSubtitle.textContent = meta.subtitle;
    els.breadcrumbCurrent.textContent = meta.title;
    els.panelTitle.textContent = meta.panelTitle;
    if (els.panelDesc && meta.panelDesc) {
      els.panelDesc.textContent = meta.panelDesc;
    }

    document.querySelectorAll(".menu-item[data-view]").forEach((btn) => {
      const isActive = btn.getAttribute("data-view") === viewName;
      btn.classList.toggle("menu-item-active", isActive);
      btn.classList.toggle("menu-item-inactive", !isActive);
    });

    closeMobileSidebar();

    if (viewName === "runs") {
      els.mentionsSection.classList.add("hidden");
      els.runsSection.classList.remove("hidden");
      fetchRuns().catch(console.error);
    } else {
      els.runsSection.classList.add("hidden");
      els.mentionsSection.classList.remove("hidden");
      fetchMentions().catch(console.error);
    }
  }

  function closeMobileSidebar() {
    els.sidebar.classList.remove("mobile-open");
    els.backdrop.classList.remove("open");
  }

  function bindEvents() {
    document.querySelectorAll(".menu-item[data-view]").forEach((btn) => {
      btn.addEventListener("click", () => setView(btn.getAttribute("data-view")));
    });

    document.querySelectorAll("[data-jump-view]").forEach((card) => {
      card.addEventListener("click", () => setView(card.getAttribute("data-jump-view")));
    });

    if (els.sourceFilterSelect) {
      els.sourceFilterSelect.addEventListener("change", () => {
        state.subSource = els.sourceFilterSelect.value || "all";
        fetchMentions().catch(console.error);
      });
    }

    document.querySelector(".brand-lockup")?.addEventListener("click", (e) => {
      e.preventDefault();
      setView("all");
    });

    els.sidebarToggle.addEventListener("click", () => {
      if (window.innerWidth <= 960) {
        els.sidebar.classList.toggle("mobile-open");
        els.backdrop.classList.toggle("open");
      } else {
        els.sidebar.classList.toggle("collapsed");
        els.mainWrapper.classList.toggle("sidebar-collapsed");
      }
    });

    els.mobileClose.addEventListener("click", closeMobileSidebar);
    els.backdrop.addEventListener("click", closeMobileSidebar);

    let searchTimer = null;
    els.searchInput.addEventListener("input", () => {
      state.query = els.searchInput.value;
      clearTimeout(searchTimer);
      searchTimer = setTimeout(() => {
        if (state.view === "runs") setView("all");
        else fetchMentions().catch(console.error);
      }, 220);
    });

    document.addEventListener("keydown", (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        els.searchInput.focus();
      }
    });

    document.querySelectorAll("[data-days]").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll("[data-days]").forEach((b) => b.classList.remove("seg-active"));
        btn.classList.add("seg-active");
        state.days = btn.getAttribute("data-days") || "";
        fetchMentions().catch(console.error);
      });
    });

    document.querySelectorAll("[data-layout]").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll("[data-layout]").forEach((b) => b.classList.remove("seg-active"));
        btn.classList.add("seg-active");
        state.layout = btn.getAttribute("data-layout") || "cards";
        renderMentions();
      });
    });

    els.sortSelect.addEventListener("change", () => {
      state.sort = els.sortSelect.value;
      fetchMentions().catch(console.error);
    });

    if (els.favouritesOnlyToggle) {
      els.favouritesOnlyToggle.addEventListener("change", () => {
        state.favouritesOnly = els.favouritesOnlyToggle.checked;
        fetchMentions().catch(console.error);
      });
    }

    els.hideReviewedToggle.addEventListener("change", () => {
      state.hideReviewed = els.hideReviewedToggle.checked;
      renderMentions();
    });

    els.refreshBtn.addEventListener("click", () => {
      refreshAll();
    });
  }

  async function refreshAll() {
    try {
      await fetchStats();
      if (state.view === "runs") {
        await fetchRuns();
      } else {
        await fetchMentions();
      }
    } catch (err) {
      console.error(err);
    }
  }

  bindEvents();
  refreshAll();
})();
