const STATUS_LABELS = {
  complete: "مكتمل",
  missing_tmdb: "ناقص على TMDB",
  external_available: "متوفر بمصدر خارجي",
  pending_tmdb: "بانتظار TMDB",
  no_arabic_artwork: "بدون عمل فني عربي",
};

const state = {
  titles: [],
  updates: [],
  gaps: [],
  stats: {},
  recentIds: new Set(),
};

const els = {
  statsGrid: document.getElementById("statsGrid"),
  catalogGrid: document.getElementById("catalogGrid"),
  updatesList: document.getElementById("updatesList"),
  gapsList: document.getElementById("gapsList"),
  searchInput: document.getElementById("searchInput"),
  typeFilter: document.getElementById("typeFilter"),
  statusFilter: document.getElementById("statusFilter"),
  artFilter: document.getElementById("artFilter"),
  resultCount: document.getElementById("resultCount"),
  modeBanner: document.getElementById("modeBanner"),
};

async function loadJson(path) {
  const response = await fetch(path, { cache: "no-store" });
  if (!response.ok) throw new Error(`تعذر تحميل ${path}`);
  return response.json();
}

function formatDate(value) {
  if (!value) return "غير معروف";
  try {
    return new Intl.DateTimeFormat("ar-SA", {
      dateStyle: "medium",
      timeStyle: "short",
    }).format(new Date(value));
  } catch {
    return value;
  }
}

function titleOf(item) {
  return item.title_ar || item.title_en || "بدون عنوان";
}

function renderStats() {
  const stats = state.stats || {};
  const cards = [
    ["إجمالي العناوين", stats.total_titles ?? 0],
    ["تغطية البوستر العربي", `${stats.arabic_poster_coverage ?? 0} (${stats.arabic_poster_coverage_pct ?? 0}%)`],
    ["تغطية الـ Logo العربي", `${stats.arabic_logo_coverage ?? 0} (${stats.arabic_logo_coverage_pct ?? 0}%)`],
    ["فجوات TMDB", stats.gaps_count ?? 0],
  ];
  els.statsGrid.innerHTML = cards
    .map(([label, value]) => `<article class="stat"><span>${label}</span><strong>${value}</strong></article>`)
    .join("");
  const mode = stats.tmdb_enabled
    ? "وضع TMDB مفعّل: الفحص يشمل TMDB ومتجر Apple السعودي."
    : "وضع Apple العام: الفهرس يعمل الآن من المصادر السعودية العامة، ويكتمل فحص TMDB بعد إضافة المفتاح في أسرار المستودع.";
  els.modeBanner.textContent = `${mode} آخر تحديث: ${formatDate(stats.last_updated)}`;
}

function matchesSearch(item, query) {
  if (!query) return true;
  const hay = [item.title_ar, item.title_en, item.tmdb_id, item.itunes_id, item.appletv_id, item.year]
    .filter(Boolean)
    .join(" ")
    .toLowerCase();
  return hay.includes(query);
}

function filteredTitles() {
  const query = els.searchInput.value.trim().toLowerCase();
  const type = els.typeFilter.value;
  const status = els.statusFilter.value;
  const art = els.artFilter.value;
  return state.titles.filter((item) => {
    if (!matchesSearch(item, query)) return false;
    if (type !== "all" && item.media_type !== type) return false;
    if (status === "recent" && !state.recentIds.has(item.id)) return false;
    if (status !== "all" && status !== "recent" && item.status !== status) return false;
    if (art === "poster" && !(item.arabic_poster && item.arabic_poster.available)) return false;
    if (art === "logo" && !(item.arabic_logo && item.arabic_logo.available)) return false;
    return true;
  });
}

function badge(text, kind) {
  return `<span class="badge ${kind}">${text}</span>`;
}

function renderCatalog() {
  const items = filteredTitles();
  els.resultCount.textContent = `${items.length} نتيجة`;
  if (!items.length) {
    els.catalogGrid.innerHTML = `<p class="empty">لا توجد نتائج مطابقة للبحث أو التصفية الحالية.</p>`;
    return;
  }
  els.catalogGrid.innerHTML = items
    .map((item) => {
      const poster = item.arabic_poster || {};
      const logo = item.arabic_logo || {};
      const posterUrl = item.display_poster_url || poster.url;
      const logoUrl = item.display_logo_url || logo.url;
      const status = STATUS_LABELS[item.status] || item.status_ar || item.status;
      const res = poster.available && poster.width && poster.height
        ? `${poster.width}×${poster.height}`
        : posterUrl
          ? "صورة العرض متاحة"
          : "دقة غير معروفة";
      const posterStyle = posterUrl ? `style="background-image:url('${posterUrl}')"` : "";
      return `
        <article class="card">
          <div class="poster" ${posterStyle}>
            <div class="badges">
              ${badge(item.media_type === "tv" ? "مسلسل" : "فيلم", "warn")}
              ${badge(status, item.status === "complete" ? "ok" : item.status === "missing_tmdb" ? "miss" : "warn")}
              ${poster.available ? badge("بوستر", "ok") : badge("بدون بوستر", "miss")}
              ${logo.available ? badge("Logo", "ok") : badge("بدون Logo", "miss")}
            </div>
          </div>
          <div class="card-body">
            <h3>${titleOf(item)}</h3>
            <div class="meta">${item.title_en || ""} ${item.year ? "· " + item.year : ""}</div>
            <div class="meta">${res}${item.tmdb_id ? " · TMDB " + item.tmdb_id : ""}</div>
            <div class="logo-row">${logo.available && logoUrl ? `<img src="${logoUrl}" alt="شعار ${titleOf(item)}" />` : "<span class='meta'>لا يوجد شعار عربي</span>"}</div>
            <div class="links">
              ${item.tmdb_url ? `<a href="${item.tmdb_url}" target="_blank" rel="noreferrer">TMDB</a>` : ""}
              ${item.tmdb_images_url ? `<a href="${item.tmdb_images_url}" target="_blank" rel="noreferrer">صور TMDB</a>` : ""}
              ${item.apple_url ? `<a href="${item.apple_url}" target="_blank" rel="noreferrer">Apple</a>` : ""}
            </div>
          </div>
        </article>
      `;
    })
    .join("");
}

function renderUpdates() {
  if (!state.updates.length) {
    els.updatesList.innerHTML = `<li class="update">لا توجد تحديثات بعد.</li>`;
    return;
  }
  els.updatesList.innerHTML = state.updates
    .slice(0, 20)
    .map(
      (item) => `
      <li class="update">
        <strong>${item.title_ar || item.title_en || item.id}</strong>
        <div class="meta">${item.message_ar || item.type} · ${formatDate(item.detected_at)}</div>
      </li>`
    )
    .join("");
}

function renderGaps() {
  if (!state.gaps.length) {
    els.gapsList.innerHTML = `<p class="empty">لا توجد فجوات مسجلة حالياً.</p>`;
    return;
  }
  els.gapsList.innerHTML = state.gaps
    .slice(0, 12)
    .map(
      (item) => `
      <article class="gap">
        <strong>${item.title_ar || item.title_en}</strong>
        <div class="meta">${item.reason || ""} · أولوية ${item.priority}</div>
        <div class="links">
          ${item.tmdb_images_url ? `<a href="${item.tmdb_images_url}" target="_blank" rel="noreferrer">رفع/صور TMDB</a>` : ""}
          ${item.apple_url ? `<a href="${item.apple_url}" target="_blank" rel="noreferrer">المصدر الخارجي</a>` : ""}
        </div>
      </article>`
    )
    .join("");
}

function renderAll() {
  renderStats();
  renderCatalog();
  renderUpdates();
  renderGaps();
}

async function boot() {
  try {
    const [catalog, stats, updates, gaps] = await Promise.all([
      loadJson("data/catalog.json"),
      loadJson("data/stats.json"),
      loadJson("data/recent_updates.json"),
      loadJson("data/gaps.json"),
    ]);
    state.titles = catalog.titles || [];
    state.stats = stats || {};
    state.updates = updates.updates || [];
    state.gaps = gaps.gaps || [];
    state.recentIds = new Set(state.updates.map((item) => item.id).filter(Boolean));
    renderAll();
  } catch (error) {
    els.modeBanner.textContent = error.message;
  }
}

["input", "change"].forEach((eventName) => {
  els.searchInput.addEventListener(eventName, renderCatalog);
  els.typeFilter.addEventListener(eventName, renderCatalog);
  els.statusFilter.addEventListener(eventName, renderCatalog);
  els.artFilter.addEventListener(eventName, renderCatalog);
});

boot();
