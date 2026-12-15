(() => {
  "use strict";

  const fa = new Intl.NumberFormat("fa-IR");

  const el = {
    modelPill: document.getElementById("modelPill"),
    modelPillText: document.getElementById("modelPillText"),
    rescanBtn: document.getElementById("rescanBtn"),
    progressText: document.getElementById("progressText"),
    countChips: document.getElementById("countChips"),
    progressTrack: document.getElementById("progressTrack"),
    progressBar: document.getElementById("progressBar"),
    stage: document.getElementById("stage"),
    previewImage: document.getElementById("previewImage"),
    stageEmpty: document.getElementById("stageEmpty"),
    stageDone: document.getElementById("stageDone"),
    stageOverlay: document.getElementById("stageOverlay"),
    overlayTitle: document.getElementById("overlayTitle"),
    overlaySub: document.getElementById("overlaySub"),
    overlayElapsed: document.getElementById("overlayElapsed"),
    resultFlash: document.getElementById("resultFlash"),
    statusBadge: document.getElementById("statusBadge"),
    filebar: document.getElementById("filebar"),
    fileDir: document.getElementById("fileDir"),
    fileName: document.getElementById("fileName"),
    outputLine: document.getElementById("outputLine"),
    outputPath: document.getElementById("outputPath"),
    actions: document.getElementById("actions"),
    removeBtn: document.getElementById("removeBtn"),
    skipBtn: document.getElementById("skipBtn"),
    resetBtn: document.getElementById("resetBtn"),
    hint: document.getElementById("hint"),
    queueList: document.getElementById("queueList"),
    queueFilters: document.getElementById("queueFilters"),
    queueCount: document.getElementById("queueCount"),
    doneStats: document.getElementById("doneStats"),
    reviewBtn: document.getElementById("reviewBtn"),
    doneRescanBtn: document.getElementById("doneRescanBtn"),
    emptyRescanBtn: document.getElementById("emptyRescanBtn"),
    toast: document.getElementById("toast"),
  };

  const STATUS_LABELS = {
    pending: "در انتظار",
    removed: "حذف شد",
    kept: "کپی شد",
  };

  const HINT_PENDING =
    "تصاویر JPG و BMP به‌صورت PNG ذخیره می‌شوند تا شفافیت حفظ شود. با کلیدهای <kbd>Y</kbd> و <kbd>N</kbd> هم می‌توانید انتخاب کنید.";
  const HINT_DONE =
    "این تصویر قبلاً بررسی شده است. برای پردازش دوباره، دکمه «تغییر تصمیم» را بزنید.";

  const FILTERS = [
    { key: "all", label: "همه" },
    { key: "pending", label: "در انتظار" },
    { key: "removed", label: "حذف‌شده" },
    { key: "kept", label: "کپی‌شده" },
  ];

  const state = {
    items: [],
    counts: { total: 0, pending: 0, removed: 0, kept: 0, done: 0 },
    model: { state: "idle", error: null, model: "" },
    index: -1,
    busy: false,
    showDone: false,
    empty: false,
    filter: "all",
    elapsedTimer: null,
    startedAt: 0,
    modelPollTimer: null,
    autoAdvanceTimer: null,
    flashTimer: null,
    toastTimer: null,
  };

  // ------------------------------------------------------------------
  // Helpers
  // ------------------------------------------------------------------

  function currentItem() {
    return state.index >= 0 && state.index < state.items.length
      ? state.items[state.index]
      : null;
  }

  function freshUrl(url) {
    if (!url) return "";
    return `${url}${url.includes("?") ? "&" : "?"}v=${Date.now()}`;
  }

  function formatDuration(totalSeconds) {
    const seconds = Math.max(0, totalSeconds);
    const minutes = Math.floor(seconds / 60);
    const rest = seconds % 60;
    if (minutes > 0) {
      return `${fa.format(minutes)} دقیقه و ${fa.format(rest)} ثانیه`;
    }
    return `${fa.format(rest)} ثانیه`;
  }

  async function api(url, options = {}) {
    const init = { ...options, headers: { ...(options.headers || {}) } };
    if (options.body) {
      init.headers["Content-Type"] = "application/json";
    }
    const response = await fetch(url, init);
    let payload = null;
    try {
      payload = await response.json();
    } catch (_) {
      payload = null;
    }
    if (!response.ok) {
      throw new Error(
        (payload && payload.error) || `خطای سرور (${response.status})`
      );
    }
    return payload;
  }

  function showToast(message, type = "info") {
    el.toast.textContent = message;
    el.toast.className = `toast ${type}`;
    clearTimeout(state.toastTimer);
    state.toastTimer = setTimeout(
      () => el.toast.classList.add("hidden"),
      type === "error" ? 9000 : 3500
    );
  }

  // ------------------------------------------------------------------
  // Rendering
  // ------------------------------------------------------------------

  function applyPayload(payload, selectPending = true) {
    state.items = Array.isArray(payload.items) ? payload.items : [];
    state.counts =
      payload.counts || {
        total: state.items.length,
        pending: state.items.length,
        removed: 0,
        kept: 0,
        done: 0,
      };
    state.model = payload.model || state.model;
    state.empty = state.items.length === 0;
    state.showDone = false;
    state.index = -1;

    if (state.empty) {
      state.filter = "all";
    } else {
      if (
        state.filter !== "all" &&
        !state.items.some((item) => item.status === state.filter)
      ) {
        state.filter = "all";
      }

      if (selectPending) {
        let selected = -1;
        if (state.filter !== "all") {
          selected = state.items.findIndex(
            (item) => item.status === state.filter
          );
        }
        if (selected < 0) {
          selected = state.items.findIndex(
            (item) => item.status === "pending"
          );
        }
        if (selected >= 0) {
          state.index = selected;
        } else {
          state.showDone = true;
        }
      }
    }

    renderProgress();
    renderModel();
    renderQueue();
    renderCurrent();
  }

  function replaceItem(updated) {
    const index = state.items.findIndex((item) => item.path === updated.path);
    if (index >= 0) {
      state.items[index] = updated;
    }
  }

  function ensureFilterHasItems() {
    if (state.filter === "all" || state.empty) return;
    if (!state.items.some((item) => item.status === state.filter)) {
      state.filter = "all";
    }
  }

  function renderProgress() {
    ensureFilterHasItems();
    const { total, done, pending, removed, kept } = state.counts;
    const percent = total > 0 ? Math.round((done / total) * 100) : 0;

    el.progressBar.style.width = `${percent}%`;
    el.progressTrack.setAttribute("aria-valuenow", String(percent));
    el.progressText.textContent =
      total === 0
        ? "تصویری برای بررسی نیست"
        : `${fa.format(done)} از ${fa.format(total)} تصویر بررسی شده`;

    const fragment = document.createDocumentFragment();
    fragment.append(
      makeChip("pending", `${fa.format(pending)} در انتظار`),
      makeChip("removed", `${fa.format(removed)} حذف‌شده`),
      makeChip("kept", `${fa.format(kept)} کپی‌شده`)
    );
    el.countChips.replaceChildren(fragment);
    renderFilters();
  }

  function makeChip(kind, text) {
    const chip = document.createElement("span");
    chip.className = `chip ${kind}`;
    const dot = document.createElement("i");
    chip.append(dot, document.createTextNode(text));
    return chip;
  }

  function renderModel() {
    const model = state.model || {};
    const modelState = model.state || "loading";
    el.modelPill.className = `model-pill ${modelState}`;

    const labels = {
      idle: "در انتظار آماده‌سازی مدل",
      loading: "در حال آماده‌سازی مدل…",
      ready: "مدل آماده است",
      error: "مدل آماده نشد — تلاش دوباره",
    };
    el.modelPillText.textContent = labels[modelState] || labels.loading;
    el.modelPill.title =
      modelState === "error" ? model.error || "خطا" : "وضعیت مدل";

    syncActions();
    ensureModelPolling();
  }

  function matchesFilter(item) {
    return state.filter === "all" || item.status === state.filter;
  }

  function visibleEntries() {
    const entries = [];
    state.items.forEach((item, index) => {
      if (matchesFilter(item)) {
        entries.push({ item, index });
      }
    });
    return entries;
  }

  function renderFilters() {
    const counts = {
      all: state.counts.total || 0,
      pending: state.counts.pending || 0,
      removed: state.counts.removed || 0,
      kept: state.counts.kept || 0,
    };

    const fragment = document.createDocumentFragment();
    for (const filter of FILTERS) {
      const button = document.createElement("button");
      button.type = "button";
      button.className =
        "filter-btn" + (state.filter === filter.key ? " active" : "");
      button.setAttribute("aria-pressed", String(state.filter === filter.key));
      button.disabled = state.busy;
      button.append(document.createTextNode(filter.label));

      const count = document.createElement("span");
      count.className = "filter-num";
      count.textContent = fa.format(counts[filter.key] || 0);
      button.append(count);

      button.addEventListener("click", () => setFilter(filter.key));
      fragment.append(button);
    }
    el.queueFilters.replaceChildren(fragment);
  }

  function setFilter(key) {
    if (state.busy || key === state.filter) return;
    const filter = FILTERS.find((item) => item.key === key);
    if (!filter) return;
    if (key !== "all" && (state.counts[key] || 0) === 0) {
      showToast(`تصویری با وضعیت «${filter.label}» وجود ندارد.`, "warn");
      return;
    }

    state.filter = key;
    renderFilters();

    const current = currentItem();
    if (state.showDone || state.empty || !current || !matchesFilter(current)) {
      const entry = visibleEntries()[0];
      if (entry) {
        selectIndex(entry.index);
      } else {
        renderQueue();
        showToast(`تصویری با وضعیت «${filter.label}» وجود ندارد.`, "warn");
      }
    } else {
      renderQueue();
    }
  }

  function renderQueue() {
    const total = state.items.length;
    const entries = visibleEntries();

    el.queueCount.textContent =
      total === 0
        ? "۰"
        : state.filter === "all"
          ? `${fa.format(total)} تصویر`
          : `${fa.format(entries.length)} از ${fa.format(total)}`;

    if (!entries.length) {
      const empty = document.createElement("div");
      empty.className = "queue-empty";
      empty.textContent =
        total === 0
          ? "فایل تصویری در پوشه media پیدا نشد."
          : "تصویری با این فیلتر وجود ندارد.";
      el.queueList.replaceChildren(empty);
      return;
    }

    const fragment = document.createDocumentFragment();
    for (const { item, index } of entries) {
      const button = document.createElement("button");
      button.type = "button";
      button.className =
        `queue-item status-${item.status}` +
        (index === state.index ? " selected" : "");
      button.title = item.path;
      button.addEventListener("click", () => selectIndex(index));

      const dot = document.createElement("span");
      dot.className = "qdot";

      const text = document.createElement("span");
      text.className = "qtext";

      const name = document.createElement("span");
      name.className = "qname";
      name.textContent = item.name;

      const dir = document.createElement("span");
      dir.className = "qdir";
      dir.textContent = item.dir ? `${item.dir}/` : "./";

      text.append(name, dir);

      const meta = document.createElement("span");
      meta.className = "qmeta";
      meta.textContent = STATUS_LABELS[item.status] || "";

      button.append(dot, text, meta);
      fragment.append(button);
    }

    el.queueList.replaceChildren(fragment);

    const selected = el.queueList.querySelector(".queue-item.selected");
    if (selected) {
      selected.scrollIntoView({ block: "nearest", inline: "nearest" });
    }
  }

  function renderCurrent() {
    const item = currentItem();
    if (!state.busy) {
      hideProcessing();
    }

    if (state.empty) {
      showStagePanel("empty");
      resetFileInfo();
      el.filebar.classList.add("hidden");
      hideActions(true);
      resetImage();
      return;
    }

    if (state.showDone || !item) {
      showStagePanel("done");
      resetFileInfo();
      el.filebar.classList.add("hidden");
      hideActions(true);
      resetImage();
      renderDoneStats();
      return;
    }

    showStagePanel(null);
    el.filebar.classList.remove("hidden");
    el.previewImage.classList.remove("hidden");

    const key = `${item.path}|${item.status}|${item.updated_at || ""}`;
    if (el.previewImage.dataset.key !== key) {
      el.previewImage.dataset.key = key;
      delete el.previewImage.dataset.errorKey;
      el.previewImage.classList.remove("is-loaded");
      el.previewImage.src =
        item.status === "pending"
          ? item.src_url
          : freshUrl(item.out_url || item.src_url);
    }
    el.previewImage.alt = item.name;

    el.fileDir.textContent = item.dir ? `${item.dir}/` : "";
    el.fileName.textContent = item.name;

    if (item.output) {
      el.outputLine.classList.remove("hidden");
      el.outputPath.textContent = item.output;
    } else {
      el.outputLine.classList.add("hidden");
      el.outputPath.textContent = "";
    }

    renderStatusBadge(item);
    renderActionsFor(item);
    syncActions();
  }

  function renderStatusBadge(item) {
    if (item.status === "removed") {
      el.statusBadge.textContent = "✓ پس‌زمینه حذف شد";
      el.statusBadge.className = "status-badge removed";
    } else if (item.status === "kept") {
      el.statusBadge.textContent = "کپی بدون تغییر";
      el.statusBadge.className = "status-badge kept";
    } else {
      el.statusBadge.className = "status-badge hidden";
    }
  }

  function renderActionsFor(item) {
    const pending = item.status === "pending";
    el.removeBtn.classList.toggle("hidden", !pending);
    el.skipBtn.classList.toggle("hidden", !pending);
    el.resetBtn.classList.toggle("hidden", pending);
    el.hint.innerHTML = pending ? HINT_PENDING : HINT_DONE;
    hideActions(false);
  }

  function renderDoneStats() {
    const { total, removed, kept } = state.counts;
    el.doneStats.innerHTML = `
      <div class="stat"><span class="stat-num">${fa.format(removed)}</span><span>حذف پس‌زمینه</span></div>
      <div class="stat"><span class="stat-num">${fa.format(kept)}</span><span>کپی بدون تغییر</span></div>
      <div class="stat"><span class="stat-num">${fa.format(total)}</span><span>کل تصاویر</span></div>
    `;
  }

  function showStagePanel(panel) {
    el.stageEmpty.classList.toggle("hidden", panel !== "empty");
    el.stageDone.classList.toggle("hidden", panel !== "done");
    el.previewImage.classList.toggle("hidden", panel !== null);
    if (panel !== null) {
      el.statusBadge.classList.add("hidden");
    }
  }

  function resetImage() {
    el.previewImage.classList.add("hidden");
    el.previewImage.classList.remove("is-loaded");
    delete el.previewImage.dataset.key;
    el.previewImage.removeAttribute("src");
  }

  function resetFileInfo() {
    el.fileDir.textContent = "";
    el.fileName.textContent = "—";
    el.outputLine.classList.add("hidden");
    el.outputPath.textContent = "";
  }

  function hideActions(hidden) {
    el.actions.classList.toggle("hidden", hidden);
    el.hint.classList.toggle("hidden", hidden);
  }

  function syncActions() {
    const item = currentItem();
    const pending =
      Boolean(item) && item.status === "pending" && !state.showDone && !state.empty;
    const ready = state.model.state === "ready";

    el.removeBtn.disabled = state.busy || !pending || !ready;
    el.skipBtn.disabled = state.busy || !pending;
    el.resetBtn.disabled = state.busy || !item || pending;
    el.removeBtn.title =
      pending && !ready ? "مدل هنوز آماده نیست" : "";
    el.skipBtn.title = state.busy ? "در حال انجام عملیات" : "";
    for (const button of el.queueFilters.querySelectorAll(".filter-btn")) {
      button.disabled = state.busy;
    }
  }

  // ------------------------------------------------------------------
  // Navigation
  // ------------------------------------------------------------------

  function selectIndex(index) {
    if (state.busy) return;
    if (index < 0 || index >= state.items.length) return;
    clearAutoAdvance();
    hideFlash();
    state.index = index;
    state.showDone = false;
    state.empty = false;
    renderQueue();
    renderCurrent();
  }

  function showCompletion() {
    clearAutoAdvance();
    hideFlash();
    state.showDone = true;
    state.index = -1;
    state.empty = false;
    renderQueue();
    renderCurrent();
    renderProgress();
  }

  function findNextPending(fromIndex) {
    const total = state.items.length;
    for (let step = 1; step <= total; step += 1) {
      const index = (fromIndex + step) % total;
      if (state.items[index].status === "pending") {
        return index;
      }
    }
    return -1;
  }

  function startAutoAdvance(path) {
    clearAutoAdvance();
    if (state.filter !== "all" && state.filter !== "pending") {
      return;
    }
    state.autoAdvanceTimer = setTimeout(() => {
      state.autoAdvanceTimer = null;
      const current = currentItem();
      if (!current || current.path !== path) return;
      if (current.status === "pending") return;
      const next = findNextPending(state.index);
      if (next >= 0) {
        selectIndex(next);
      } else {
        showCompletion();
      }
    }, 1250);
  }

  function clearAutoAdvance() {
    if (state.autoAdvanceTimer) {
      clearTimeout(state.autoAdvanceTimer);
      state.autoAdvanceTimer = null;
    }
  }

  function hideFlash() {
    clearTimeout(state.flashTimer);
    el.resultFlash.classList.add("hidden");
  }

  function flashResult(message) {
    el.resultFlash.textContent = message;
    el.resultFlash.classList.remove("hidden", "pop");
    void el.resultFlash.offsetWidth;
    el.resultFlash.classList.add("pop");
    clearTimeout(state.flashTimer);
    state.flashTimer = setTimeout(
      () => el.resultFlash.classList.add("hidden"),
      2200
    );
  }

  // ------------------------------------------------------------------
  // Actions
  // ------------------------------------------------------------------

  async function processCurrent() {
    const item = currentItem();
    if (!item || item.status !== "pending" || state.busy) return;

    if (state.model.state !== "ready") {
      showToast("مدل هنوز آماده نیست؛ کمی صبر کنید و دوباره تلاش کنید.", "warn");
      return;
    }

    clearAutoAdvance();
    hideFlash();
    state.busy = true;
    syncActions();
    showProcessing(
      "در حال حذف پس‌زمینه…",
      "پردازش روی CPU انجام می‌شود. بار اول ممکن است مدل دانلود شود و چند دقیقه طول بکشد."
    );
    startElapsed();

    try {
      const payload = await api("/api/process", {
        method: "POST",
        body: JSON.stringify({ path: item.path }),
      });
      replaceItem(payload.item);
      state.counts = payload.counts;
      state.busy = false;
      hideProcessing();
      renderProgress();
      renderQueue();
      renderCurrent();
      flashResult("✓ پس‌زمینه حذف و ذخیره شد");
      startAutoAdvance(item.path);
    } catch (error) {
      state.busy = false;
      hideProcessing();
      renderCurrent();
      showToast(error.message || "پردازش تصویر ناموفق بود.", "error");
    } finally {
      stopElapsed();
      syncActions();
    }
  }

  async function skipCurrent() {
    const item = currentItem();
    if (!item || item.status !== "pending" || state.busy) return;

    clearAutoAdvance();
    hideFlash();
    state.busy = true;
    syncActions();
    showProcessing(
      "در حال کپی فایل اصلی…",
      "تصویر بدون هیچ تغییری در پوشه export کپی می‌شود."
    );

    try {
      const payload = await api("/api/skip", {
        method: "POST",
        body: JSON.stringify({ path: item.path }),
      });
      replaceItem(payload.item);
      state.counts = payload.counts;
      state.busy = false;
      hideProcessing();
      renderProgress();
      renderQueue();
      renderCurrent();
      flashResult("✓ فایل اصلی در export کپی شد");
      startAutoAdvance(item.path);
    } catch (error) {
      state.busy = false;
      hideProcessing();
      renderCurrent();
      showToast(error.message || "کپی فایل ناموفق بود.", "error");
    } finally {
      syncActions();
    }
  }

  async function resetCurrent() {
    const item = currentItem();
    if (!item || item.status === "pending" || state.busy) return;

    const confirmed = window.confirm(
      "تصمیم این تصویر پاک شود؟ فایل خروجی ذخیره‌شده هم حذف می‌شود."
    );
    if (!confirmed) return;

    clearAutoAdvance();
    hideFlash();
    state.busy = true;
    syncActions();

    try {
      const payload = await api("/api/reset", {
        method: "POST",
        body: JSON.stringify({ path: item.path }),
      });
      replaceItem(payload.item);
      state.counts = payload.counts;
      state.busy = false;
      renderProgress();
      renderQueue();
      renderCurrent();
      showToast("تصویر به حالت «در انتظار» برگشت.", "success");
    } catch (error) {
      state.busy = false;
      renderCurrent();
      showToast(error.message || "تغییر وضعیت ناموفق بود.", "error");
    } finally {
      syncActions();
    }
  }

  async function rescan() {
    if (state.busy) return;
    clearAutoAdvance();
    setRescanBusy(true);
    try {
      const payload = await api("/api/rescan", { method: "POST" });
      applyPayload(payload, true);
      showToast("فهرست تصاویر بازخوانی شد.", "success");
    } catch (error) {
      showToast(error.message || "بازخوانی پوشه ناموفق بود.", "error");
    } finally {
      setRescanBusy(false);
    }
  }

  function setRescanBusy(busy) {
    for (const button of [el.rescanBtn, el.emptyRescanBtn, el.doneRescanBtn]) {
      if (!button) continue;
      button.disabled = busy;
      button.classList.toggle("loading", busy);
    }
  }

  async function retryModel() {
    if (state.model.state !== "error") return;
    state.model = { ...state.model, state: "loading" };
    renderModel();
    try {
      const payload = await api("/api/model/retry", { method: "POST" });
      state.model = payload.model;
      renderModel();
      ensureModelPolling();
    } catch (error) {
      state.model = { ...state.model, state: "error" };
      renderModel();
      showToast(error.message || "آماده‌سازی مدل ناموفق بود.", "error");
    }
  }

  // ------------------------------------------------------------------
  // Processing overlay & model polling
  // ------------------------------------------------------------------

  function showProcessing(title, subtitle) {
    el.overlayTitle.textContent = title;
    el.overlaySub.textContent = subtitle;
    el.overlayElapsed.textContent = "";
    el.stageOverlay.classList.remove("hidden");
  }

  function hideProcessing() {
    el.stageOverlay.classList.add("hidden");
  }

  function startElapsed() {
    stopElapsed();
    state.startedAt = Date.now();
    updateElapsed();
    state.elapsedTimer = setInterval(updateElapsed, 1000);
  }

  function updateElapsed() {
    const seconds = Math.floor((Date.now() - state.startedAt) / 1000);
    el.overlayElapsed.textContent = `زمان سپری‌شده: ${formatDuration(seconds)}`;
  }

  function stopElapsed() {
    if (state.elapsedTimer) {
      clearInterval(state.elapsedTimer);
      state.elapsedTimer = null;
    }
  }

  function ensureModelPolling() {
    if (state.model.state !== "loading") {
      stopModelPolling();
      return;
    }
    if (state.modelPollTimer) return;
    state.modelPollTimer = setInterval(pollModelStatus, 1500);
  }

  function stopModelPolling() {
    if (state.modelPollTimer) {
      clearInterval(state.modelPollTimer);
      state.modelPollTimer = null;
    }
  }

  async function pollModelStatus() {
    try {
      const payload = await api("/api/status");
      state.model = payload.model || state.model;
      if (payload.counts) {
        state.counts = payload.counts;
        renderProgress();
      }
      renderModel();
      if (state.model.state !== "loading") {
        stopModelPolling();
      }
    } catch (_) {
      // Keep polling; the server may be busy starting up.
    }
  }

  // ------------------------------------------------------------------
  // Wiring
  // ------------------------------------------------------------------

  el.removeBtn.addEventListener("click", processCurrent);
  el.skipBtn.addEventListener("click", skipCurrent);
  el.resetBtn.addEventListener("click", resetCurrent);
  el.rescanBtn.addEventListener("click", rescan);
  el.emptyRescanBtn.addEventListener("click", rescan);
  el.doneRescanBtn.addEventListener("click", rescan);
  el.modelPill.addEventListener("click", retryModel);

  el.reviewBtn.addEventListener("click", () => {
    const entry = visibleEntries()[0];
    if (entry) {
      selectIndex(entry.index);
    } else {
      showToast("در فیلتر فعلی تصویری برای مرور نیست.", "warn");
    }
  });

  el.previewImage.addEventListener("load", () => {
    el.previewImage.classList.add("is-loaded");
  });

  el.previewImage.addEventListener("error", () => {
    const key = el.previewImage.dataset.key;
    if (key && el.previewImage.dataset.errorKey !== key) {
      el.previewImage.dataset.errorKey = key;
      showToast("پیش‌نمایش این تصویر در مرورگر ممکن نیست.", "warn");
    }
  });

  document.addEventListener("keydown", (event) => {
    if (
      event.defaultPrevented ||
      event.ctrlKey ||
      event.metaKey ||
      event.altKey ||
      event.repeat
    ) {
      return;
    }
    const target = event.target;
    if (
      target &&
      (target.tagName === "INPUT" ||
        target.tagName === "TEXTAREA" ||
        target.isContentEditable)
    ) {
      return;
    }

    if (["y", "Y", "ی"].includes(event.key)) {
      event.preventDefault();
      processCurrent();
    } else if (["n", "N", "ن"].includes(event.key)) {
      event.preventDefault();
      skipCurrent();
    }
  });

  async function init() {
    try {
      const payload = await api("/api/state");
      applyPayload(payload, true);
    } catch (error) {
      el.progressText.textContent = "خطا در اتصال به سرور";
      showToast(`اتصال به سرور برقرار نشد: ${error.message}`, "error");
    }
  }

  init();
})();
