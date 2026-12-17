(() => {
  "use strict";

  const fa = new Intl.NumberFormat("fa-IR");

  const el = {
    modelPill: document.getElementById("modelPill"),
    modelPillText: document.getElementById("modelPillText"),
    brandModelName: document.getElementById("brandModelName"),
    imageModelSelect: document.getElementById("imageModelSelect"),
    modelModal: document.getElementById("modelModal"),
    modelModalBackdrop: document.getElementById("modelModalBackdrop"),
    modelModalClose: document.getElementById("modelModalClose"),
    modelList: document.getElementById("modelList"),
    modelDevice: document.getElementById("modelDevice"),
    rescanBtn: document.getElementById("rescanBtn"),
    progressText: document.getElementById("progressText"),
    countChips: document.getElementById("countChips"),
    progressTrack: document.getElementById("progressTrack"),
    progressBar: document.getElementById("progressBar"),
    progressPercent: document.getElementById("progressPercent"),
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
    tabReview: document.getElementById("tabReview"),
    tabBulk: document.getElementById("tabBulk"),
    bulkTabStatus: document.getElementById("bulkTabStatus"),
    reviewPanel: document.getElementById("reviewPanel"),
    bulkPanel: document.getElementById("bulkPanel"),
    bulkPlanner: document.getElementById("bulkPlanner"),
    bulkSelectedCount: document.getElementById("bulkSelectedCount"),
    bulkSelectAllBtn: document.getElementById("bulkSelectAllBtn"),
    bulkClearBtn: document.getElementById("bulkClearBtn"),
    bulkActionRemove: document.getElementById("bulkActionRemove"),
    bulkActionCopy: document.getElementById("bulkActionCopy"),
    bulkModelSelect: document.getElementById("bulkModelSelect"),
    bulkStartBtn: document.getElementById("bulkStartBtn"),
    bulkStartCount: document.getElementById("bulkStartCount"),
    bulkEmpty: document.getElementById("bulkEmpty"),
    bulkEmptyRescanBtn: document.getElementById("bulkEmptyRescanBtn"),
    bulkFilters: document.getElementById("bulkFilters"),
    bulkGrid: document.getElementById("bulkGrid"),
    bulkFilterEmpty: document.getElementById("bulkFilterEmpty"),
    bulkRunPanel: document.getElementById("bulkRunPanel"),
    bulkRunTitle: document.getElementById("bulkRunTitle"),
    bulkModelState: document.getElementById("bulkModelState"),
    bulkRunPercent: document.getElementById("bulkRunPercent"),
    bulkProgressTrack: document.getElementById("bulkProgressTrack"),
    bulkProgressBar: document.getElementById("bulkProgressBar"),
    bulkRunText: document.getElementById("bulkRunText"),
    bulkRunSub: document.getElementById("bulkRunSub"),
    bulkOriginalImage: document.getElementById("bulkOriginalImage"),
    bulkOriginalEmpty: document.getElementById("bulkOriginalEmpty"),
    bulkOriginalName: document.getElementById("bulkOriginalName"),
    bulkResultImage: document.getElementById("bulkResultImage"),
    bulkResultEmpty: document.getElementById("bulkResultEmpty"),
    bulkResultEmptyText: document.getElementById("bulkResultEmptyText"),
    bulkResultLabel: document.getElementById("bulkResultLabel"),
    bulkResultName: document.getElementById("bulkResultName"),
    bulkCurrentSpinner: document.getElementById("bulkCurrentSpinner"),
    bulkCurrentText: document.getElementById("bulkCurrentText"),
    bulkCancelBtn: document.getElementById("bulkCancelBtn"),
    bulkQueueList: document.getElementById("bulkQueueList"),
    bulkRunFooter: document.getElementById("bulkRunFooter"),
    bulkRunSummary: document.getElementById("bulkRunSummary"),
    bulkBackToGridBtn: document.getElementById("bulkBackToGridBtn"),
    bulkGoReviewBtn: document.getElementById("bulkGoReviewBtn"),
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
    models: [],
    defaultModel: "",
    deviceInfo: null,
    itemModels: {},
    modalOpen: false,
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
    flashHideTimer: null,
    toastTimer: null,
    modalCloseTimer: null,
    bulk: {
      activeTab: "review",
      activeIndex: 0,
      anchorIndex: null,
      selected: new Set(),
      plans: new Map(),
      filter: "all",
      filterSig: "",
      defaultAction: "remove",
      defaultModel: "",
      gridSig: "",
      queueSig: "",
      job: null,
      pollTimer: null,
      runVisible: false,
      finishedJobId: null,
      refreshing: false,
      originalImageSrc: "",
      resultImageSrc: "",
      resultIdentity: "",
    },
  };

  const DOWNLOADABLE_PHASES = new Set([
    "downloaded",
    "loading",
    "ready",
  ]);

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

  function formatBytes(bytes) {
    const value = Number(bytes) || 0;
    const mb = value / (1024 * 1024);
    const fmt = new Intl.NumberFormat("fa-IR", { maximumFractionDigits: 1 });
    if (mb >= 1024) {
      return `${fmt.format(mb / 1024)} گیگابایت`;
    }
    return `${fmt.format(mb)} مگابایت`;
  }

  function modelByKey(key) {
    if (!key) return null;
    return state.models.find((model) => model.key === key) || null;
  }

  function activeModel() {
    return (
      modelByKey(state.defaultModel) ||
      modelByKey(state.model && state.model.model) ||
      (state.models.length ? state.models[0] : null)
    );
  }

  function isModelUsable(model) {
    if (!model) return false;
    if (model.backend_available === false) return false;
    return DOWNLOADABLE_PHASES.has(model.state);
  }

  function selectedModelForItem(item) {
    if (!item) return null;
    if (item.status !== "pending" && item.model) {
      return modelByKey(item.model);
    }
    const stored = state.itemModels[item.path];
    const storedModel = modelByKey(stored);
    if (storedModel && isModelUsable(storedModel)) return storedModel;
    if (item.model) {
      const used = modelByKey(item.model);
      if (used && isModelUsable(used)) return used;
    }
    const def = activeModel();
    if (def && isModelUsable(def)) return def;
    return state.models.find((model) => isModelUsable(model)) || null;
  }

  function modelStatusText(model) {
    if (!model) return "";
    switch (model.state) {
      case "not_downloaded":
        return "دانلود نشده";
      case "downloading":
        return `در حال دانلود ${fa.format(Math.round(model.progress || 0))}٪`;
      case "downloaded":
        return "دانلود شده";
      case "loading":
        return "در حال بارگذاری…";
      case "ready":
        return "آماده";
      case "unsupported":
        return "نیازمند افزونه";
      case "error":
        return model.download_error ? "خطای دانلود" : "خطا در بارگذاری";
      default:
        return model.state || "";
    }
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
      const error = new Error(
        (payload && payload.error) || `خطای سرور (${response.status})`
      );
      error.status = response.status;
      error.payload = payload;
      throw error;
    }
    return payload;
  }

  function showToast(message, type = "info") {
    const wasShown = el.toast.classList.contains("show");
    el.toast.textContent = message;
    el.toast.className = `toast ${type}`;
    if (wasShown) {
      el.toast.classList.add("show");
    } else {
      void el.toast.offsetWidth;
      el.toast.classList.add("show");
    }
    clearTimeout(state.toastTimer);
    state.toastTimer = setTimeout(
      () => el.toast.classList.remove("show"),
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
    if (Array.isArray(payload.models)) {
      state.models = payload.models;
    }
    if (payload.default_model) {
      state.defaultModel = payload.default_model;
    } else if (payload.model && payload.model.model) {
      state.defaultModel = payload.model.model;
    }
    if (payload.device) {
      state.deviceInfo = payload.device;
    }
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
    refreshBulkUI();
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

    el.progressBar.style.transform = `scaleX(${percent / 100})`;
    if (el.progressPercent) {
      el.progressPercent.textContent = `${fa.format(percent)}٪`;
    }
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
    const model = activeModel();
    const fallback = state.model || {};
    const phase = model ? model.state : fallback.phase || fallback.state || "loading";
    const title = model ? model.title : fallback.title || fallback.model || "";

    let pillClass = "loading";
    let text = "در حال آماده‌سازی مدل…";
    let titleAttr = "مدیریت و دانلود مدل‌ها";

    if (phase === "ready") {
      pillClass = "ready";
      text = `مدل آماده: ${title}`;
    } else if (phase === "downloading") {
      pillClass = "loading";
      const progress = Math.round((model && model.progress) || fallback.progress || 0);
      text = `دانلود ${title} — ${fa.format(progress)}٪`;
      titleAttr = "کلیک برای مشاهدهٔ پیشرفت";
    } else if (phase === "loading") {
      pillClass = "loading";
      text = `در حال بارگذاری ${title}…`;
    } else if (phase === "downloaded") {
      pillClass = "ready";
      text = `مدل ${title} آمادهٔ بارگذاری است`;
    } else if (phase === "not_downloaded") {
      pillClass = "error";
      text = `مدل ${title} دانلود نشده — برای دانلود کلیک کنید`;
      titleAttr = "مدل دانلود نشده است؛ برای دانلود کلیک کنید.";
    } else if (phase === "unsupported") {
      pillClass = "error";
      text = `مدل ${title} نیاز به افزونهٔ اختیاری دارد`;
      titleAttr = (model && model.error) || "";
    } else if (phase === "error") {
      pillClass = "error";
      text = `خطا در مدل ${title} — تلاش دوباره`;
      titleAttr = (model && model.error) || fallback.error || "خطا";
    }

    el.modelPill.className = `model-pill ${pillClass}`;
    el.modelPillText.textContent = text;
    el.modelPill.title = titleAttr;
    if (el.brandModelName && state.defaultModel) {
      el.brandModelName.textContent = state.defaultModel;
    }

    if (state.modalOpen) {
      renderModelModal();
    } else {
      syncImageModelSelect(currentItem());
    }
    syncActions();
    ensureModelPolling();
    if (!isBulkRunning()) {
      refreshBulkUI();
    }
  }

  function makeEl(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  const DOWNLOAD_ICON_SVG = `
    <svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
      <path d="M12 3v12"></path>
      <path d="m7 11 5 5 5-5"></path>
      <path d="M5 21h14"></path>
    </svg>`;

  function makeTag(text, kind) {
    return makeEl("span", `model-tag ${kind}`, text);
  }

  function setModelInState(info) {
    if (!info || !info.key) return;
    const index = state.models.findIndex((model) => model.key === info.key);
    if (index >= 0) {
      state.models[index] = { ...state.models[index], ...info };
    } else {
      state.models.push(info);
    }
  }

  function makeModelCard(model) {
    const card = makeEl(
      "article",
      `model-card state-${model.state || "idle"}${model.is_default ? " is-default" : ""}`
    );

    const head = makeEl("div", "model-card-head");
    const info = makeEl("div", "model-card-info");
    const titleRow = makeEl("div", "model-title-row");
    titleRow.append(makeEl("h3", "model-title", model.title));
    if (model.is_default) titleRow.append(makeTag("پیش‌فرض فعلی", "default"));
    for (const tag of model.tags || []) {
      const kind =
        tag.includes("پیشنهادی")
          ? "accent"
          : tag.includes("PyTorch") || tag.includes("غیرتجاری")
            ? "warn"
            : "neutral";
      titleRow.append(makeTag(tag, kind));
    }
    info.append(titleRow);
    info.append(makeEl("p", "model-subtitle", model.subtitle || ""));
    head.append(info);

    const actions = makeEl("div", "model-card-actions");
    const state = model.state || "idle";
    const downloadFailed =
      state === "error" && model.download_state === "error" && !model.downloaded;
    const loadFailed = state === "error" && model.downloaded;

    if (state === "not_downloaded" || downloadFailed) {
      const btn = makeEl("button", "btn secondary model-download-btn");
      btn.type = "button";
      btn.innerHTML = DOWNLOAD_ICON_SVG;
      btn.append(document.createTextNode(downloadFailed ? "دانلود مجدد" : "دانلود"));
      btn.title = `دانلود مدل ${model.title} (${formatBytes(model.size_bytes)})`;
      btn.addEventListener("click", () => downloadModel(model.key));
      actions.append(btn);
    } else if (loadFailed) {
      const btn = makeEl("button", "btn secondary model-download-btn", "تلاش دوباره");
      btn.type = "button";
      btn.addEventListener("click", () => retryModel(model.key));
      actions.append(btn);
    } else if (state === "downloaded" || state === "loading" || state === "ready") {
      const btn = makeEl("button", "btn secondary", "");
      btn.type = "button";
      if (state === "downloaded" && model.is_default) {
        btn.textContent = "بارگذاری مدل";
        btn.addEventListener("click", () => retryModel(model.key));
      } else if (model.is_default) {
        btn.textContent =
          state === "ready" ? "پیش‌فرض فعلی" : "پیش‌فرض فعلی (در حال آماده‌سازی)";
        btn.disabled = true;
      } else {
        btn.textContent = "انتخاب به‌عنوان پیش‌فرض";
        btn.addEventListener("click", () => selectModel(model.key));
      }
      actions.append(btn);
    }
    head.append(actions);
    card.append(head);

    card.append(makeEl("p", "model-desc", model.description || ""));

    const meta = makeEl("div", "model-meta");
    meta.append(makeEl("span", "meta-pill", `حجم: ${formatBytes(model.size_bytes)}`));
    meta.append(
      makeEl("span", "meta-pill", `ورودی مدل: ${model.input_size || 1024}×${model.input_size || 1024}`)
    );
    meta.append(
      makeEl(
        "span",
        `meta-pill license${model.commercial_use === "yes" ? "" : " warn"}`,
        `مجوز: ${model.license}`
      )
    );
    if (model.loaded) {
      const device = (model.providers || []).join(" / ");
      meta.append(makeEl("span", "meta-pill device", device || "بارگذاری‌شده"));
    }
    card.append(meta);

    const statusRow = makeEl("div", "model-status-row");
    if (state === "downloading") {
      const progress = Math.max(0, Math.min(100, Number(model.progress) || 0));
      const wrap = makeEl("div", "model-progress-wrap");
      const line = makeEl("div", "model-progress-line");
      line.append(
        makeEl("span", "model-state-badge downloading", "در حال دانلود"),
        makeEl("span", "model-progress-text", `${fa.format(Math.round(progress))}٪`)
      );
      const track = makeEl("div", "model-progress-track");
      const bar = makeEl("div", "model-progress-bar");
      bar.style.transform = `scaleX(${progress / 100})`;
      track.append(bar);
      wrap.append(line, track);
      const sizes = makeEl(
        "span",
        "model-progress-bytes",
        `${formatBytes(model.downloaded_bytes)} از ${formatBytes(model.total_bytes)}`
      );
      wrap.append(sizes);
      statusRow.append(wrap);
    } else {
      statusRow.append(
        makeEl("span", `model-state-badge ${state}`, modelStatusText(model))
      );
      if (model.error) {
        statusRow.append(makeEl("span", "model-error", model.error));
      }
    }
    card.append(statusRow);

    if (model.license_note) {
      card.append(makeEl("p", "model-license-note", model.license_note));
    }
    if (model.notes) {
      card.append(makeEl("p", "model-notes", model.notes));
    }
    return card;
  }

  function renderModelDevice() {
    const info = state.deviceInfo || {};
    const providers = info.onnxruntime_providers || [];
    const cuda = Boolean(
      info.cuda_provider || providers.includes("CUDAExecutionProvider")
    );
    const parts = [];
    if (cuda) {
      const gpuId = Number(info.gpu_id || 0);
      parts.push(`GPU #${fa.format(gpuId)} (CUDA) در دسترس است`);
    } else {
      parts.push("پردازش روی CPU");
    }
    if (info.gpu_id !== undefined && info.gpu_id !== null && Number(info.gpu_id) !== 0) {
      parts.push(`GPU انتخابی: ${fa.format(Number(info.gpu_id))}`);
    }
    if (info.torch_installed) {
      parts.push("افزونهٔ PyTorch نصب است");
    } else {
      parts.push("برای مدل‌های HR افزونهٔ PyTorch لازم است");
    }
    if (info.requested_device && info.requested_device !== "auto") {
      parts.push(`تنظیم دستگاه: ${info.requested_device}`);
    }
    el.modelDevice.textContent = parts.join(" · ");
    el.modelDevice.classList.toggle("gpu", cuda);
  }

  function renderModelModal() {
    if (!state.modalOpen) return;
    renderModelDevice();
    if (!state.models.length) {
      el.modelList.replaceChildren(
        makeEl("p", "model-empty", "در حال دریافت فهرست مدل‌ها…")
      );
      return;
    }
    const fragment = document.createDocumentFragment();
    for (const model of state.models) {
      fragment.append(makeModelCard(model));
    }
    el.modelList.replaceChildren(fragment);
  }

  async function refreshModels() {
    try {
      const payload = await api("/api/models");
      state.models = payload.models || state.models;
      state.defaultModel = payload.default_model || state.defaultModel;
      state.deviceInfo = payload.device || state.deviceInfo;
      renderModel();
      if (state.modalOpen) renderModelModal();
      syncImageModelSelect(currentItem());
    } catch (_) {
      // Keep the last known list; the normal polling loop retries.
    }
  }

  function openModelModal() {
    clearTimeout(state.modalCloseTimer);
    state.modalOpen = true;
    el.modelModal.classList.remove("hidden", "closing");
    document.body.classList.add("modal-open");
    renderModelModal();
    refreshModels();
    el.modelModalClose.focus();
  }

  function closeModelModal() {
    if (!state.modalOpen) return;
    state.modalOpen = false;
    document.body.classList.remove("modal-open");
    el.modelModal.classList.add("closing");
    clearTimeout(state.modalCloseTimer);
    state.modalCloseTimer = setTimeout(() => {
      el.modelModal.classList.add("hidden");
      el.modelModal.classList.remove("closing");
    }, 220);
    syncImageModelSelect(currentItem());
    syncActions();
    if (el.modelPill) el.modelPill.focus();
  }

  async function downloadModel(key) {
    const model = modelByKey(key);
    if (!model) return;
    try {
      const payload = await api("/api/models/download", {
        method: "POST",
        body: JSON.stringify({ model: key }),
      });
      if (payload && payload.model) setModelInState(payload.model);
      renderModel();
      renderModelModal();
      ensureModelPolling();
      showToast("دانلود مدل آغاز شد.", "success");
    } catch (error) {
      showToast(error.message || "شروع دانلود ناموفق بود.", "error");
      if (error.payload && error.payload.model) {
        setModelInState(error.payload.model);
      }
      renderModel();
      renderModelModal();
    }
  }

  async function selectModel(key) {
    try {
      const payload = await api("/api/models/select", {
        method: "POST",
        body: JSON.stringify({ model: key }),
      });
      state.models = payload.models || state.models;
      state.defaultModel = payload.default_model || state.defaultModel;
      state.model = payload.model || state.model;
      renderModel();
      renderModelModal();
      syncImageModelSelect(currentItem());
      syncActions();
      showToast("مدل پیش‌فرض انتخاب شد.", "success");
      closeModelModal();
    } catch (error) {
      showToast(error.message || "انتخاب مدل ناموفق بود.", "error");
      if (error.payload && error.payload.model) {
        setModelInState(error.payload.model);
      }
      renderModelModal();
    }
  }

  function syncImageModelSelect(item) {
    if (!el.imageModelSelect) return;
    const pending = Boolean(item) && item.status === "pending";
    const selectable = state.models.length > 0 && state.models.some(isModelUsable);
    const selected = selectedModelForItem(item);
    const sig = JSON.stringify({
      disabled: state.busy || !pending || !selectable,
      selected: selected ? selected.key : "",
      models: state.models.map((m) => [
        m.key,
        m.state,
        m.downloaded,
        m.backend_available,
        m.title,
      ]),
    });
    if (el.imageModelSelect.dataset.sig !== sig) {
      el.imageModelSelect.dataset.sig = sig;
      if (!state.models.length) {
        const option = makeEl("option", "", "در حال بارگذاری مدل‌ها…");
        option.value = "";
        option.disabled = true;
        option.selected = true;
        el.imageModelSelect.replaceChildren(option);
      } else {
        const fragment = document.createDocumentFragment();
        for (const model of state.models) {
          const option = makeEl("option", "", model.title);
          option.value = model.key;
          const usable = isModelUsable(model);
          if (!usable) {
            option.disabled = true;
            const reason =
              model.state === "unsupported" ? "نیازمند افزونه" : "دانلود نشده";
            option.textContent = `${model.title} (${reason})`;
          } else if (model.state === "loading") {
            option.textContent = `${model.title} (در حال بارگذاری…)`;
          }
          if (selected && selected.key === model.key) option.selected = true;
          fragment.append(option);
        }
        el.imageModelSelect.replaceChildren(fragment);
      }
    }
    el.imageModelSelect.disabled = state.busy || !pending || !selectable;
    if (selected && isModelUsable(selected)) {
      el.imageModelSelect.value = selected.key;
    }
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
      const listRect = el.queueList.getBoundingClientRect();
      const itemRect = selected.getBoundingClientRect();
      if (itemRect.top < listRect.top) {
        el.queueList.scrollTop -= listRect.top - itemRect.top;
      } else if (itemRect.bottom > listRect.bottom) {
        el.queueList.scrollTop += itemRect.bottom - listRect.bottom;
      }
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
      syncImageModelSelect(null);
      return;
    }

    if (state.showDone || !item) {
      showStagePanel("done");
      resetFileInfo();
      el.filebar.classList.add("hidden");
      hideActions(true);
      resetImage();
      renderDoneStats();
      syncImageModelSelect(null);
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
    syncImageModelSelect(item);
    syncActions();
  }

  function renderStatusBadge(item) {
    if (item.status === "removed") {
      el.statusBadge.textContent = item.model_title
        ? `✓ پس‌زمینه حذف شد · ${item.model_title}`
        : "✓ پس‌زمینه حذف شد";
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
    const selected = selectedModelForItem(item);
    const modelReady = Boolean(selected) && isModelUsable(selected);
    const anyUsable = state.models.some(isModelUsable);
    const bulkBusy = isBulkRunning();

    el.removeBtn.disabled = state.busy || bulkBusy || !pending || !modelReady;
    el.skipBtn.disabled = state.busy || bulkBusy || !pending;
    el.resetBtn.disabled = state.busy || bulkBusy || !item || pending;
    el.removeBtn.title = bulkBusy
      ? "صف تغییر گروهی در حال اجراست"
      : pending && !modelReady
        ? "ابتدا یک مدل را دانلود و انتخاب کنید"
        : "";
    el.skipBtn.title = bulkBusy
      ? "صف تغییر گروهی در حال اجراست"
      : state.busy
        ? "در حال انجام عملیات"
        : "";
    if (el.imageModelSelect) {
      el.imageModelSelect.disabled =
        state.busy || bulkBusy || !pending || !anyUsable;
    }
    for (const button of el.queueFilters.querySelectorAll(".filter-btn")) {
      button.disabled = state.busy || bulkBusy;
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
    clearTimeout(state.flashHideTimer);
    el.resultFlash.classList.remove("pop");
    state.flashHideTimer = setTimeout(() => {
      if (!el.resultFlash.classList.contains("pop")) {
        el.resultFlash.classList.add("hidden");
      }
    }, 180);
  }

  function flashResult(message) {
    clearTimeout(state.flashTimer);
    clearTimeout(state.flashHideTimer);
    el.resultFlash.textContent = message;
    el.resultFlash.classList.remove("hidden", "pop");
    void el.resultFlash.offsetWidth;
    el.resultFlash.classList.add("pop");
    state.flashTimer = setTimeout(() => {
      el.resultFlash.classList.remove("pop");
      state.flashHideTimer = setTimeout(
        () => el.resultFlash.classList.add("hidden"),
        180
      );
    }, 2200);
  }

  // ------------------------------------------------------------------
  // Actions
  // ------------------------------------------------------------------

  async function processCurrent() {
    const item = currentItem();
    if (!item || item.status !== "pending" || state.busy) return;

    const model = selectedModelForItem(item);
    if (!model || !isModelUsable(model)) {
      showToast("برای این تصویر مدل آماده‌ای وجود ندارد؛ ابتدا یک مدل را دانلود کنید.", "warn");
      openModelModal();
      return;
    }

    clearAutoAdvance();
    hideFlash();
    state.busy = true;
    syncActions();
    showProcessing(
      "در حال حذف پس‌زمینه…",
      `پردازش با مدل ${model.title} انجام می‌شود. اگر مدل تازه انتخاب شده باشد، بارگذاری آن چند لحظه طول می‌کشد.`
    );
    startElapsed();

    try {
      const payload = await api("/api/process", {
        method: "POST",
        body: JSON.stringify({ path: item.path, model: model.key }),
      });
      replaceItem(payload.item);
      state.counts = payload.counts;
      state.busy = false;
      hideProcessing();
      renderProgress();
      renderQueue();
      renderCurrent();
      flashResult("✓ پس‌زمینه حذف و ذخیره شد");
      refreshModels();
      startAutoAdvance(item.path);
    } catch (error) {
      state.busy = false;
      hideProcessing();
      renderCurrent();
      showToast(error.message || "پردازش تصویر ناموفق بود.", "error");
      if (error.payload && error.payload.code === "model_not_downloaded") {
        refreshModels();
        openModelModal();
      }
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
    if (isBulkRunning()) {
      showToast("صف تغییر گروهی در حال اجراست؛ پس از پایان آن بازخوانی کنید.", "warn");
      return;
    }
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

  async function retryModel(key) {
    const target = key || state.defaultModel || (state.model && state.model.model);
    try {
      const payload = await api("/api/model/retry", {
        method: "POST",
        body: JSON.stringify({ model: target }),
      });
      if (Array.isArray(payload.models)) state.models = payload.models;
      if (payload.detail) setModelInState(payload.detail);
      if (payload.model) state.model = payload.model;
      renderModel();
      renderModelModal();
      syncImageModelSelect(currentItem());
      syncActions();
      ensureModelPolling();
      showToast("تلاش دوباره برای آماده‌سازی مدل آغاز شد.", "success");
    } catch (error) {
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

  function needsModelPolling() {
    if (
      state.models.some(
        (model) => model.state === "downloading" || model.state === "loading"
      )
    ) {
      return true;
    }
    return Boolean(state.model && state.model.state === "loading");
  }

  function ensureModelPolling() {
    if (!needsModelPolling()) {
      stopModelPolling();
      return;
    }
    if (state.modelPollTimer) return;
    state.modelPollTimer = setInterval(pollModelStatus, 1200);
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
      if (Array.isArray(payload.models)) {
        state.models = payload.models;
      }
      if (payload.default_model) {
        state.defaultModel = payload.default_model;
      }
      if (payload.counts) {
        state.counts = payload.counts;
        renderProgress();
      }
      renderModel();
      if (state.modalOpen) renderModelModal();
      syncImageModelSelect(currentItem());
      syncActions();
      if (!needsModelPolling()) {
        stopModelPolling();
      }
    } catch (_) {
      // Keep polling; the server may be busy starting up.
    }
  }

  // ------------------------------------------------------------------
  // Tabs and bulk change
  // ------------------------------------------------------------------

  function isBulkRunning() {
    return Boolean(state.bulk.job && state.bulk.job.state === "running");
  }

  function deviceLabel() {
    const info = state.deviceInfo || {};
    const providers = info.onnxruntime_providers || [];
    return info.cuda_provider || providers.includes("CUDAExecutionProvider")
      ? "GPU"
      : "CPU";
  }

  function switchTab(tab) {
    const isBulk = tab === "bulk";
    state.bulk.activeTab = isBulk ? "bulk" : "review";
    el.tabReview.classList.toggle("active", !isBulk);
    el.tabBulk.classList.toggle("active", isBulk);
    el.tabReview.setAttribute("aria-selected", String(!isBulk));
    el.tabBulk.setAttribute("aria-selected", String(isBulk));
    el.reviewPanel.classList.toggle("hidden", isBulk);
    el.bulkPanel.classList.toggle("hidden", !isBulk);

    const panel = isBulk ? el.bulkPanel : el.reviewPanel;
    panel.classList.remove("switching");
    void panel.offsetWidth;
    panel.classList.add("switching");

    if (isBulk) {
      if (isBulkRunning() || state.bulk.runVisible) {
        showBulkRunPanel(true);
      }
      refreshBulkUI();
    }
  }

  function ensureBulkDefaults() {
    const current = state.bulk.defaultModel
      ? modelByKey(state.bulk.defaultModel)
      : null;
    if (current && isModelUsable(current)) return;
    const active = activeModel();
    if (active && isModelUsable(active)) {
      state.bulk.defaultModel = active.key;
      return;
    }
    const usable = state.models.find((model) => isModelUsable(model));
    state.bulk.defaultModel = usable ? usable.key : "";
  }

  function bulkPlanFor(path) {
    const stored = state.bulk.plans.get(path);
    const action = stored ? stored.action : state.bulk.defaultAction;
    if (action === "copy") {
      return { action: "copy", model: null };
    }
    let modelKey = stored && stored.model ? stored.model : state.bulk.defaultModel;
    const model = modelKey ? modelByKey(modelKey) : null;
    if (!model || !isModelUsable(model)) {
      ensureBulkDefaults();
      modelKey = state.bulk.defaultModel;
    }
    return { action: "remove", model: modelKey || "" };
  }

  function bulkModelTitle(key) {
    const model = modelByKey(key);
    return model ? model.title : key || "";
  }

  function bulkFilterMatches(item) {
    return state.bulk.filter === "all" || item.status === state.bulk.filter;
  }

  function bulkVisibleEntries() {
    const entries = [];
    state.items.forEach((item, index) => {
      if (bulkFilterMatches(item)) entries.push({ item, index });
    });
    return entries;
  }

  function pruneBulkSelection() {
    const valid = new Set(state.items.map((item) => item.path));
    for (const path of Array.from(state.bulk.selected)) {
      if (!valid.has(path)) state.bulk.selected.delete(path);
    }
    for (const path of Array.from(state.bulk.plans.keys())) {
      if (!valid.has(path)) state.bulk.plans.delete(path);
    }
    const counts = state.counts || {};
    if (
      state.bulk.filter !== "all" &&
      (state.items.length === 0 || (counts[state.bulk.filter] || 0) === 0)
    ) {
      state.bulk.filter = "all";
    }
    if (!state.items.length) {
      state.bulk.activeIndex = 0;
      state.bulk.anchorIndex = null;
      return;
    }
    state.bulk.activeIndex = Math.max(
      0,
      Math.min(state.bulk.activeIndex, state.items.length - 1)
    );
    if (state.bulk.anchorIndex !== null) {
      state.bulk.anchorIndex = Math.max(
        0,
        Math.min(state.bulk.anchorIndex, state.items.length - 1)
      );
    }
    const visible = bulkVisibleEntries();
    if (visible.length && !visible.some((entry) => entry.index === state.bulk.activeIndex)) {
      state.bulk.activeIndex = visible[0].index;
    }
  }

  function makeBulkCard(item, index) {
    const card = document.createElement("button");
    card.type = "button";
    card.className = "bulk-card";
    card.dataset.index = String(index);
    card.dataset.path = item.path;
    card.setAttribute("role", "checkbox");
    card.setAttribute("aria-checked", "false");
    card.setAttribute("aria-label", `${item.name} — انتخاب تصویر`);
    card.tabIndex = index === state.bulk.activeIndex ? 0 : -1;

    const thumb = makeEl("span", "bulk-thumb");
    const img = document.createElement("img");
    img.src = item.src_url;
    img.alt = "";
    img.draggable = false;
    img.loading = "lazy";
    img.decoding = "async";
    thumb.append(img);

    const check = makeEl("span", "bulk-check", "✓");
    check.setAttribute("aria-hidden", "true");
    thumb.append(check);

    if (item.status === "removed" || item.status === "kept") {
      const badge = makeEl(
        "span",
        `bulk-card-status ${item.status}`,
        item.status === "removed" ? "حذف شد" : "کپی"
      );
      thumb.append(badge);
    }

    const body = makeEl("span", "bulk-card-body");
    const name = makeEl("span", "bulk-card-name", item.name);
    name.dir = "ltr";
    name.title = item.path;
    const planRow = makeEl("span", "bulk-card-plan");
    body.append(name, planRow);
    card.append(thumb, body);

    card.addEventListener("click", (event) => {
      handleBulkCardClick(index, event);
    });
    return card;
  }

  function syncBulkCards() {
    const cards = el.bulkGrid.querySelectorAll(".bulk-card");
    cards.forEach((card) => {
      const index = Number(card.dataset.index);
      const item = state.items[index];
      if (!item) return;
      const selected = state.bulk.selected.has(item.path);
      const plan = bulkPlanFor(item.path);
      card.classList.toggle("selected", selected);
      card.setAttribute("aria-checked", String(selected));
      card.tabIndex = index === state.bulk.activeIndex ? 0 : -1;

      const planRow = card.querySelector(".bulk-card-plan");
      if (!planRow) return;
      const planSig = `${plan.action}|${plan.model || ""}`;
      if (card.dataset.planSig === planSig) return;
      card.dataset.planSig = planSig;
      const nodes = [];
      nodes.push(
        makeEl(
          "span",
          `bulk-plan-chip ${plan.action}`,
          plan.action === "copy" ? "کپی بدون تغییر" : "حذف پس‌زمینه"
        )
      );
      if (plan.action === "remove") {
        const modelSpan = makeEl(
          "span",
          "bulk-plan-model",
          bulkModelTitle(plan.model) || "بدون مدل"
        );
        modelSpan.dir = "ltr";
        nodes.push(modelSpan);
      }
      planRow.replaceChildren(...nodes);
    });
  }

  function syncBulkModelSelect() {
    if (!el.bulkModelSelect) return;
    const sig = JSON.stringify({
      models: state.models.map((model) => [
        model.key,
        model.state,
        model.downloaded,
        model.backend_available,
        model.title,
      ]),
      selected: state.bulk.defaultModel,
    });
    if (el.bulkModelSelect.dataset.sig !== sig) {
      el.bulkModelSelect.dataset.sig = sig;
      if (!state.models.length) {
        const option = makeEl("option", "", "در حال بارگذاری مدل‌ها…");
        option.value = "";
        option.disabled = true;
        option.selected = true;
        el.bulkModelSelect.replaceChildren(option);
      } else {
        const fragment = document.createDocumentFragment();
        for (const model of state.models) {
          const option = makeEl("option", "", model.title);
          option.value = model.key;
          if (!isModelUsable(model)) {
            option.disabled = true;
            let reason = "دانلود نشده";
            if (model.state === "unsupported") reason = "نیازمند افزونه";
            else if (model.state === "downloading") {
              reason = `در حال دانلود ${fa.format(Math.round(model.progress || 0))}٪`;
            } else if (model.state === "loading") reason = "در حال بارگذاری…";
            option.textContent = `${model.title} (${reason})`;
          }
          if (state.bulk.defaultModel === model.key) option.selected = true;
          fragment.append(option);
        }
        el.bulkModelSelect.replaceChildren(fragment);
      }
    }
    const usable = state.models.some((model) => isModelUsable(model));
    el.bulkModelSelect.disabled = !usable || isBulkRunning();
    if (state.bulk.defaultModel) {
      el.bulkModelSelect.value = state.bulk.defaultModel;
    }
  }

  function syncBulkToolbar() {
    const count = state.bulk.selected.size;
    el.bulkSelectedCount.textContent = `${fa.format(count)} انتخاب‌شده`;
    el.bulkStartCount.textContent = fa.format(count);

    const isRemove = state.bulk.defaultAction === "remove";
    el.bulkActionRemove.classList.toggle("active", isRemove);
    el.bulkActionRemove.setAttribute("aria-pressed", String(isRemove));
    el.bulkActionCopy.classList.toggle("active", !isRemove);
    el.bulkActionCopy.setAttribute("aria-pressed", String(!isRemove));

    const running = isBulkRunning();
    el.bulkActionRemove.disabled = running || state.busy;
    el.bulkActionCopy.disabled = running || state.busy;
    const visible = bulkVisibleEntries();
    const allSelected =
      visible.length > 0 &&
      visible.every(({ item }) => state.bulk.selected.has(item.path));
    el.bulkSelectAllBtn.disabled =
      running || state.busy || visible.length === 0;
    el.bulkClearBtn.disabled = running || state.busy || count === 0;
    el.bulkSelectAllBtn.textContent = allSelected
      ? "لغو انتخاب همه"
      : "انتخاب همه";

    renderBulkFilters();

    let invalidModel = false;
    for (const path of state.bulk.selected) {
      const plan = bulkPlanFor(path);
      if (
        plan.action === "remove" &&
        (!plan.model || !isModelUsable(modelByKey(plan.model)))
      ) {
        invalidModel = true;
        break;
      }
    }

    const blocked = running || state.busy || count === 0 || invalidModel;
    el.bulkStartBtn.disabled = blocked;
    el.bulkStartBtn.title = invalidModel
      ? "برای تصاویر حذف پس‌زمینه یک مدل آماده انتخاب کنید"
      : running
        ? "صف در حال اجراست"
        : "";
  }

  function renderBulkFilters() {
    if (!el.bulkFilters) return;
    const counts = {
      all: state.counts.total || 0,
      pending: state.counts.pending || 0,
      removed: state.counts.removed || 0,
      kept: state.counts.kept || 0,
    };
    const disabled = isBulkRunning() || state.busy;
    const sig = JSON.stringify({
      counts,
      filter: state.bulk.filter,
      disabled,
    });
    if (el.bulkFilters.dataset.sig === sig) return;
    el.bulkFilters.dataset.sig = sig;
    const fragment = document.createDocumentFragment();
    for (const filter of FILTERS) {
      const button = document.createElement("button");
      button.type = "button";
      button.className =
        "filter-btn" + (state.bulk.filter === filter.key ? " active" : "");
      button.setAttribute(
        "aria-pressed",
        String(state.bulk.filter === filter.key)
      );
      button.disabled = disabled;
      button.append(document.createTextNode(filter.label));
      const count = document.createElement("span");
      count.className = "filter-num";
      count.textContent = fa.format(counts[filter.key] || 0);
      button.append(count);
      button.addEventListener("click", () => setBulkFilter(filter.key));
      fragment.append(button);
    }
    el.bulkFilters.replaceChildren(fragment);
  }

  function setBulkFilter(key) {
    if (isBulkRunning() || state.busy) return;
    const filter = FILTERS.find((item) => item.key === key);
    if (!filter) return;
    if (key !== "all" && (state.counts[key] || 0) === 0) {
      showToast(`تصویری با وضعیت «${filter.label}» وجود ندارد.`, "warn");
      return;
    }
    if (state.bulk.filter === key) return;
    state.bulk.filter = key;
    state.bulk.anchorIndex = null;
    const visible = bulkVisibleEntries();
    state.bulk.activeIndex = visible.length ? visible[0].index : 0;
    renderBulkGrid();
  }

  function syncBulkUI() {
    ensureBulkDefaults();
    syncBulkModelSelect();
    syncBulkCards();
    syncBulkToolbar();
  }

  function renderBulkGrid() {
    if (!el.bulkGrid) return;
    pruneBulkSelection();
    ensureBulkDefaults();
    const hasItems = state.items.length > 0;
    const visible = bulkVisibleEntries();
    const noImages = !hasItems;
    const noFilterMatch = hasItems && visible.length === 0;
    el.bulkEmpty.classList.toggle("hidden", !noImages);
    el.bulkFilterEmpty.classList.toggle("hidden", !noFilterMatch);
    el.bulkGrid.classList.toggle("hidden", noImages || noFilterMatch);

    const sig = JSON.stringify({
      filter: state.bulk.filter,
      items: visible.map(({ item }) => [
        item.path,
        item.src_url,
        item.status,
        item.out_url || "",
      ]),
    });
    if (state.bulk.gridSig !== sig) {
      state.bulk.gridSig = sig;
      if (noImages || noFilterMatch) {
        el.bulkGrid.replaceChildren();
      } else {
        const fragment = document.createDocumentFragment();
        visible.forEach(({ item, index }) => {
          fragment.append(makeBulkCard(item, index));
        });
        el.bulkGrid.replaceChildren(fragment);
      }
    }
    syncBulkUI();
  }

  function refreshBulkUI() {
    if (!el.bulkGrid) return;
    renderBulkGrid();
    updateBulkTabStatus();
  }

  function setBulkAction(action) {
    if (isBulkRunning()) return;
    ensureBulkDefaults();
    state.bulk.defaultAction = action;
    for (const path of state.bulk.selected) {
      state.bulk.plans.set(path, {
        action,
        model: action === "remove" ? state.bulk.defaultModel || "" : null,
      });
    }
    syncBulkUI();
  }

  function setBulkModel(key) {
    if (isBulkRunning()) return;
    ensureBulkDefaults();
    state.bulk.defaultModel = key;
    for (const path of state.bulk.selected) {
      const plan = bulkPlanFor(path);
      if (plan.action === "remove") {
        state.bulk.plans.set(path, { action: "remove", model: key });
      }
    }
    syncBulkUI();
  }

  function toggleSelectAll(force) {
    if (isBulkRunning()) return;
    const visible = bulkVisibleEntries();
    const all =
      visible.length > 0 &&
      visible.every(({ item }) => state.bulk.selected.has(item.path));
    const target = typeof force === "boolean" ? force : !all;
    if (target) {
      for (const { item } of visible) state.bulk.selected.add(item.path);
    } else {
      state.bulk.selected.clear();
    }
    syncBulkUI();
  }

  function handleBulkCardClick(index, event) {
    if (isBulkRunning()) return;
    const item = state.items[index];
    if (!item) return;
    if (event && event.shiftKey && state.bulk.anchorIndex !== null) {
      const visible = bulkVisibleEntries();
      const anchorPos = visible.findIndex(
        (entry) => entry.index === state.bulk.anchorIndex
      );
      const targetPos = visible.findIndex((entry) => entry.index === index);
      if (anchorPos >= 0 && targetPos >= 0) {
        const start = Math.min(anchorPos, targetPos);
        const end = Math.max(anchorPos, targetPos);
        for (let i = start; i <= end; i += 1) {
          state.bulk.selected.add(visible[i].item.path);
        }
      } else if (state.bulk.selected.has(item.path)) {
        state.bulk.selected.delete(item.path);
      } else {
        state.bulk.selected.add(item.path);
      }
    } else {
      if (state.bulk.selected.has(item.path)) {
        state.bulk.selected.delete(item.path);
      } else {
        state.bulk.selected.add(item.path);
      }
      state.bulk.anchorIndex = index;
    }
    state.bulk.activeIndex = index;
    syncBulkUI();
  }

  function bulkGridColumns() {
    const style = getComputedStyle(el.bulkGrid);
    const cols = style.gridTemplateColumns.split(" ").filter(Boolean).length;
    return Math.max(1, cols);
  }

  function focusBulkCard(index) {
    const card = el.bulkGrid.querySelector(
      `.bulk-card[data-index="${index}"]`
    );
    if (card) card.focus();
  }

  function handleBulkGridKeydown(event) {
    if (state.bulk.activeTab !== "bulk" || isBulkRunning()) return;
    const card = event.target.closest(".bulk-card");
    if (!card) return;
    const index = Number(card.dataset.index);
    const visible = bulkVisibleEntries();
    const currentPos = visible.findIndex((entry) => entry.index === index);
    if (!Number.isFinite(index) || currentPos < 0) return;

    const key = event.key;
    if (key === "a" || key === "A") {
      if (event.altKey) return;
      event.preventDefault();
      toggleSelectAll(event.ctrlKey || event.metaKey ? true : undefined);
      return;
    }
    if (key === "r" || key === "R" || key === "ی") {
      if (event.ctrlKey || event.metaKey || event.altKey) return;
      event.preventDefault();
      setBulkAction("remove");
      return;
    }
    if (key === "c" || key === "C" || key === "ز") {
      if (event.ctrlKey || event.metaKey || event.altKey) return;
      event.preventDefault();
      setBulkAction("copy");
      return;
    }

    const cols = bulkGridColumns();
    const total = visible.length;
    let nextPos = null;
    if (key === "ArrowLeft") nextPos = currentPos + 1;
    else if (key === "ArrowRight") nextPos = currentPos - 1;
    else if (key === "ArrowUp") nextPos = currentPos - cols;
    else if (key === "ArrowDown") nextPos = currentPos + cols;
    else if (key === "Home") nextPos = 0;
    else if (key === "End") nextPos = total - 1;
    else return;

    event.preventDefault();
    if (nextPos === null || nextPos < 0 || nextPos >= total) return;

    const nextIndex = visible[nextPos].index;
    const extend = event.shiftKey;
    if (extend) {
      let anchorPos = visible.findIndex(
        (entry) =>
          entry.index ===
          (state.bulk.anchorIndex === null ? index : state.bulk.anchorIndex)
      );
      if (anchorPos < 0) anchorPos = currentPos;
      const start = Math.min(anchorPos, nextPos);
      const end = Math.max(anchorPos, nextPos);
      for (let i = start; i <= end; i += 1) {
        state.bulk.selected.add(visible[i].item.path);
      }
    } else {
      state.bulk.anchorIndex = nextIndex;
    }
    state.bulk.activeIndex = nextIndex;
    syncBulkUI();
    focusBulkCard(nextIndex);
  }

  function updateBulkTabStatus() {
    if (!el.bulkTabStatus) return;
    const job = state.bulk.job;
    if (!state.bulk.runVisible || !job) {
      el.bulkTabStatus.classList.add("hidden");
      return;
    }
    el.bulkTabStatus.classList.remove("hidden");
    if (job.state === "running") {
      el.bulkTabStatus.classList.remove("done");
      el.bulkTabStatus.textContent = "در حال اجرا";
    } else if (job.state === "done") {
      el.bulkTabStatus.classList.add("done");
      el.bulkTabStatus.textContent = "انجام شد";
    } else if (job.state === "cancelled") {
      el.bulkTabStatus.classList.add("done");
      el.bulkTabStatus.textContent = "متوقف شد";
    } else {
      el.bulkTabStatus.classList.add("done");
      el.bulkTabStatus.textContent = "خطا";
    }
  }

  function bulkSummaryText(job) {
    const total = Number(job.total) || 0;
    const succeeded = Number(job.succeeded) || 0;
    const failed = Number(job.failed) || 0;
    if (job.state === "done") {
      let text = `${fa.format(succeeded)} از ${fa.format(total)} تصویر با موفقیت پردازش شد.`;
      if (failed > 0) text += ` ${fa.format(failed)} مورد خطا داشت.`;
      return text;
    }
    if (job.state === "cancelled") {
      return `صف متوقف شد؛ ${fa.format(Number(job.done) || 0)} از ${fa.format(total)} تصویر پردازش شد.`;
    }
    if (job.state === "error") {
      return job.error || job.message || "اجرای صف با خطا مواجه شد.";
    }
    return job.message || "";
  }

  function showBulkRunPanel(show) {
    el.bulkPlanner.classList.toggle("hidden", show);
    el.bulkRunPanel.classList.toggle("hidden", !show);
    state.bulk.runVisible = show;
    if (show) renderBulkRun();
    updateBulkTabStatus();
  }

  function renderBulkRun() {
    const job = state.bulk.job;
    if (!job) return;

    const total = Number(job.total) || 0;
    const done = Number(job.done) || 0;
    const failed = Number(job.failed) || 0;
    const percent = total > 0 ? Math.round((done / total) * 100) : 0;
    el.bulkProgressBar.style.transform = `scaleX(${percent / 100})`;
    el.bulkProgressTrack.setAttribute("aria-valuenow", String(percent));
    el.bulkRunPercent.textContent = `${fa.format(percent)}٪`;
    el.bulkRunText.textContent = total
      ? `${fa.format(done)} از ${fa.format(total)} تصویر`
      : "بدون تصویر";
    el.bulkRunSub.textContent =
      failed > 0
        ? `${fa.format(failed)} مورد خطا`
        : job.state === "running"
          ? "در حال پردازش"
          : "";

    if (job.state === "running") {
      el.bulkRunTitle.textContent = "در حال پردازش صف…";
    } else if (job.state === "done") {
      el.bulkRunTitle.textContent = "پردازش گروهی کامل شد";
    } else if (job.state === "cancelled") {
      el.bulkRunTitle.textContent = "صف متوقف شد";
    } else if (job.state === "error") {
      el.bulkRunTitle.textContent = "خطا در اجرای صف";
    } else {
      el.bulkRunTitle.textContent = "تغییر گروهی";
    }

    const anyRemove = job.items.some((item) => item.action === "remove");
    const loadedModel = job.model_loaded ? modelByKey(job.model_loaded) : null;
    const loadingModel = job.loading_model ? modelByKey(job.loading_model) : null;
    let chipText = "";
    let chipClass = "bulk-model-chip";
    if (loadingModel) {
      chipText = `در حال بارگذاری ${loadingModel.title} روی ${deviceLabel()}…`;
      chipClass += " loading";
    } else if (loadedModel) {
      chipText = `مدل ${loadedModel.title} روی ${deviceLabel()}`;
      chipClass += " loaded";
    } else if (job.state === "running" && anyRemove) {
      chipText = "در حال آماده‌سازی مدل";
    } else if (anyRemove && job.state !== "idle") {
      chipText = "مدل از حافظه آزاد شد";
      chipClass += " released";
    }
    if (chipText) {
      el.bulkModelState.textContent = chipText;
      el.bulkModelState.className = chipClass;
    } else {
      el.bulkModelState.classList.add("hidden");
    }

    const current =
      job.state === "running"
        ? job.items.find((item) => item.status === "processing")
        : null;
    const currentRow = el.bulkCurrentSpinner.closest(".bulk-current-row");
    if (currentRow) {
      currentRow.classList.toggle("is-finished", job.state !== "running");
    }
    if (job.state === "running") {
      if (current) {
        const actionLabel =
          current.action === "copy" ? "کپی بدون تغییر" : "حذف پس‌زمینه";
        let modelPart = "";
        if (current.action === "remove") {
          if (job.loading_model) {
            modelPart = ` · بارگذاری مدل ${bulkModelTitle(job.loading_model)}`;
          } else if (current.model_title || current.model) {
            modelPart = ` · ${current.model_title || bulkModelTitle(current.model)}`;
          }
        }
        el.bulkCurrentText.textContent = `${actionLabel} ${current.name}${modelPart}…`;
      } else {
        el.bulkCurrentText.textContent = "در حال آماده‌سازی صف…";
      }
      el.bulkCancelBtn.classList.remove("hidden");
      el.bulkCancelBtn.disabled = Boolean(job.cancel_requested);
      el.bulkCancelBtn.textContent = job.cancel_requested
        ? "در حال توقف…"
        : "توقف صف";
    } else {
      el.bulkCurrentText.textContent =
        bulkSummaryText(job) ||
        (job.state === "done" ? "پردازش کامل شد." : "صف پایان یافت.");
      el.bulkCancelBtn.classList.add("hidden");
    }

    const last = job.last_result;
    const original =
      last ||
      current ||
      (job.items.length
        ? job.items[Math.max(0, Math.min(job.items.length - 1, job.current_index))]
        : null);

    if (original && original.src_url) {
      el.bulkOriginalName.textContent = original.name || "";
      if (state.bulk.originalImageSrc !== original.src_url) {
        state.bulk.originalImageSrc = original.src_url;
        el.bulkOriginalImage.classList.remove("is-loaded");
        el.bulkOriginalImage.classList.remove("hidden");
        el.bulkOriginalImage.alt = original.name || "";
        el.bulkOriginalImage.src = original.src_url;
        el.bulkOriginalEmpty.textContent = "در حال بارگذاری تصویر…";
        el.bulkOriginalEmpty.classList.remove("hidden");
      }
    } else {
      el.bulkOriginalName.textContent = "";
      state.bulk.originalImageSrc = "";
      el.bulkOriginalImage.classList.add("hidden");
      el.bulkOriginalImage.classList.remove("is-loaded");
      el.bulkOriginalImage.removeAttribute("src");
      el.bulkOriginalEmpty.textContent = "در انتظار شروع…";
      el.bulkOriginalEmpty.classList.remove("hidden");
    }

    if (last && last.out_url) {
      el.bulkResultLabel.textContent =
        last.action === "copy" ? "آخرین کپی" : "آخرین نتیجه";
      el.bulkResultName.textContent = last.name || "";
      const identity = `${job.id}|${last.path}|${last.output || last.out_url}|${last.action}`;
      if (state.bulk.resultIdentity !== identity) {
        state.bulk.resultIdentity = identity;
        const resultUrl =
          last.action === "copy"
            ? last.src_url
            : freshUrl(last.out_url);
        state.bulk.resultImageSrc = resultUrl;
        el.bulkResultImage.classList.remove("is-loaded");
        el.bulkResultImage.classList.remove("hidden");
        el.bulkResultImage.alt = last.name || "";
        el.bulkResultImage.src = resultUrl;
        el.bulkResultEmpty.classList.remove("hidden");
        const spinner = el.bulkResultEmpty.querySelector(".spinner");
        if (spinner) spinner.classList.remove("hidden");
        el.bulkResultEmptyText.textContent = "در حال بارگذاری نتیجه…";
      }
    } else {
      el.bulkResultLabel.textContent = "آخرین نتیجه";
      el.bulkResultName.textContent = "";
      if (state.bulk.resultIdentity !== "") {
        state.bulk.resultIdentity = "";
        state.bulk.resultImageSrc = "";
        el.bulkResultImage.classList.add("hidden");
        el.bulkResultImage.classList.remove("is-loaded");
        el.bulkResultImage.removeAttribute("src");
      }
      if (!last) {
        el.bulkResultEmpty.classList.remove("hidden");
        const spinner = el.bulkResultEmpty.querySelector(".spinner");
        const waiting = job.state === "running";
        if (spinner) spinner.classList.toggle("hidden", !waiting);
        el.bulkResultEmptyText.textContent = waiting
          ? "در انتظار اولین نتیجه…"
          : failed > 0
            ? "نتیجه‌ای ساخته نشد."
            : "نتیجه‌ای برای نمایش نیست";
      }
    }

    const queueSig = JSON.stringify({
      id: job.id,
      state: job.state,
      current: job.current_index,
      items: job.items.map((item) => [
        item.path,
        item.status,
        item.error || "",
      ]),
    });
    if (state.bulk.queueSig !== queueSig) {
      state.bulk.queueSig = queueSig;
      const fragment = document.createDocumentFragment();
      job.items.forEach((item) => {
        const row = makeEl(
          "div",
          `bulk-queue-item ${item.status}${item.status === "processing" ? " current" : ""}`
        );
        row.append(makeEl("span", "bulk-queue-dot"));
        const info = makeEl("span", "bulk-queue-info");
        const name = makeEl("span", "bulk-queue-name", item.name);
        name.dir = "ltr";
        const meta = makeEl("span", "bulk-queue-meta");
        meta.append(
          makeEl(
            "span",
            "",
            item.action === "copy" ? "کپی بدون تغییر" : "حذف پس‌زمینه"
          )
        );
        if (item.action === "remove") {
          meta.append(
            makeEl(
              "span",
              "",
              `· ${item.model_title || item.model || ""}`
            )
          );
        }
        if (item.error) {
          meta.append(makeEl("span", "bulk-queue-error", item.error));
        }
        info.append(name, meta);
        row.append(info);
        const badgeText =
          item.status === "pending"
            ? "در انتظار"
            : item.status === "processing"
              ? "در حال پردازش"
              : item.status === "done"
                ? item.action === "copy"
                  ? "کپی شد"
                  : "حذف شد"
                : "خطا";
        row.append(makeEl("span", "bulk-queue-badge", badgeText));
        fragment.append(row);
      });
      el.bulkQueueList.replaceChildren(fragment);
      const currentQueueRow = el.bulkQueueList.querySelector(
        ".bulk-queue-item.current"
      );
      if (currentQueueRow) {
        const listRect = el.bulkQueueList.getBoundingClientRect();
        const rowRect = currentQueueRow.getBoundingClientRect();
        if (rowRect.top < listRect.top) {
          el.bulkQueueList.scrollTop -= listRect.top - rowRect.top;
        } else if (rowRect.bottom > listRect.bottom) {
          el.bulkQueueList.scrollTop += rowRect.bottom - listRect.bottom;
        }
      }
    }

    if (job.state === "running") {
      el.bulkRunFooter.classList.add("hidden");
    } else {
      el.bulkRunFooter.classList.remove("hidden");
      el.bulkRunSummary.textContent = bulkSummaryText(job);
      el.bulkRunSummary.classList.toggle("error", job.state === "error");
    }
  }

  function scheduleBulkPoll(delay = 320) {
    clearTimeout(state.bulk.pollTimer);
    state.bulk.pollTimer = setTimeout(pollBulkStatus, delay);
  }

  async function pollBulkStatus() {
    clearTimeout(state.bulk.pollTimer);
    state.bulk.pollTimer = null;
    let job;
    try {
      const payload = await api("/api/bulk/status");
      job = payload && payload.job;
    } catch (_) {
      if (isBulkRunning()) scheduleBulkPoll(800);
      return;
    }
    if (!job) return;
    state.bulk.job = job;
    if (job.state === "running") {
      renderBulkRun();
      updateBulkTabStatus();
      scheduleBulkPoll(350);
      return;
    }
    renderBulkRun();
    updateBulkTabStatus();
    if (state.bulk.finishedJobId !== job.id) {
      state.bulk.finishedJobId = job.id;
      refreshAfterBulkJob(job);
    }
  }

  async function refreshAfterBulkJob(job) {
    if (state.bulk.refreshing) return;
    state.bulk.refreshing = true;
    try {
      const payload = await api("/api/rescan", { method: "POST" });
      applyPayload(payload, true);
      await refreshModels();
      renderBulkRun();
      showToast(
        bulkSummaryText(job) || "صف تغییر گروهی تمام شد.",
        job.state === "error" ? "error" : "success"
      );
    } catch (error) {
      showToast(
        error.message || "به‌روزرسانی وضعیت پس از صف ناموفق بود.",
        "warn"
      );
    } finally {
      state.bulk.refreshing = false;
      renderBulkRun();
      syncBulkUI();
      syncActions();
      updateBulkTabStatus();
    }
  }

  async function startBulkJob() {
    if (isBulkRunning() || state.busy) return;
    const selectedItems = state.items.filter((item) =>
      state.bulk.selected.has(item.path)
    );
    if (!selectedItems.length) {
      showToast("حداقل یک تصویر را انتخاب کنید.", "warn");
      return;
    }
    const payloadItems = selectedItems.map((item) => {
      const plan = bulkPlanFor(item.path);
      return plan.action === "copy"
        ? { path: item.path, action: "copy" }
        : { path: item.path, action: "remove", model: plan.model };
    });
    for (const item of payloadItems) {
      if (
        item.action === "remove" &&
        (!item.model || !isModelUsable(modelByKey(item.model)))
      ) {
        showToast("برای حذف پس‌زمینه یک مدل آماده انتخاب کنید.", "warn");
        return;
      }
    }

    el.bulkStartBtn.disabled = true;
    el.bulkStartBtn.classList.add("loading");
    try {
      const response = await api("/api/bulk/start", {
        method: "POST",
        body: JSON.stringify({ items: payloadItems }),
      });
      const job = response && response.job;
      if (!job) throw new Error("پاسخ سرور نامعتبر بود.");
      state.bulk.job = job;
      state.bulk.finishedJobId = null;
      state.bulk.originalImageSrc = "";
      state.bulk.resultImageSrc = "";
      state.bulk.resultIdentity = "";
      state.bulk.queueSig = "";
      el.bulkOriginalImage.classList.add("hidden");
      el.bulkOriginalImage.classList.remove("is-loaded");
      el.bulkOriginalImage.removeAttribute("src");
      el.bulkResultImage.classList.add("hidden");
      el.bulkResultImage.classList.remove("is-loaded");
      el.bulkResultImage.removeAttribute("src");
      el.bulkResultEmpty.classList.remove("hidden");
      showBulkRunPanel(true);
      renderBulkRun();
      syncActions();
      scheduleBulkPoll();
    } catch (error) {
      showToast(error.message || "شروع صف ناموفق بود.", "error");
      if (error.payload && error.payload.code === "model_not_downloaded") {
        refreshModels();
      }
      syncBulkUI();
    } finally {
      el.bulkStartBtn.classList.remove("loading");
    }
  }

  async function cancelBulkJob() {
    if (!isBulkRunning()) return;
    el.bulkCancelBtn.disabled = true;
    el.bulkCancelBtn.textContent = "در حال توقف…";
    try {
      const payload = await api("/api/bulk/cancel", { method: "POST" });
      if (payload && payload.job) {
        state.bulk.job = payload.job;
        renderBulkRun();
        updateBulkTabStatus();
      }
    } catch (error) {
      showToast(error.message || "توقف صف ناموفق بود.", "error");
    }
  }

  function backToBulkGrid() {
    clearTimeout(state.bulk.pollTimer);
    state.bulk.pollTimer = null;
    state.bulk.job = null;
    state.bulk.runVisible = false;
    state.bulk.finishedJobId = null;
    state.bulk.selected.clear();
    state.bulk.plans.clear();
    state.bulk.queueSig = "";
    showBulkRunPanel(false);
    syncActions();
    refreshBulkUI();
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
  el.modelPill.addEventListener("click", openModelModal);
  el.modelModalClose.addEventListener("click", closeModelModal);
  el.modelModalBackdrop.addEventListener("click", closeModelModal);
  el.imageModelSelect.addEventListener("change", (event) => {
    const item = currentItem();
    if (!item) return;
    state.itemModels[item.path] = event.target.value;
    syncActions();
  });

  el.reviewBtn.addEventListener("click", () => {
    const entry = visibleEntries()[0];
    if (entry) {
      selectIndex(entry.index);
    } else {
      showToast("در فیلتر فعلی تصویری برای مرور نیست.", "warn");
    }
  });

  // Tabs
  el.tabReview.addEventListener("click", () => switchTab("review"));
  el.tabBulk.addEventListener("click", () => switchTab("bulk"));
  const tabList = el.tabReview.parentElement;
  if (tabList) {
    tabList.addEventListener("keydown", (event) => {
      let target = null;
      if (event.key === "Home") target = "review";
      else if (event.key === "End") target = "bulk";
      else if (event.key === "ArrowLeft" && state.bulk.activeTab === "review") {
        target = "bulk";
      } else if (event.key === "ArrowRight" && state.bulk.activeTab === "bulk") {
        target = "review";
      }
      if (!target) return;
      event.preventDefault();
      switchTab(target);
      (target === "bulk" ? el.tabBulk : el.tabReview).focus();
    });
  }

  // Bulk planner and queue
  el.bulkSelectAllBtn.addEventListener("click", () => toggleSelectAll());
  el.bulkClearBtn.addEventListener("click", () => {
    if (isBulkRunning()) return;
    state.bulk.selected.clear();
    syncBulkUI();
  });
  el.bulkActionRemove.addEventListener("click", () => setBulkAction("remove"));
  el.bulkActionCopy.addEventListener("click", () => setBulkAction("copy"));
  el.bulkModelSelect.addEventListener("change", (event) => {
    setBulkModel(event.target.value);
  });
  el.bulkStartBtn.addEventListener("click", startBulkJob);
  el.bulkEmptyRescanBtn.addEventListener("click", rescan);
  el.bulkGrid.addEventListener("keydown", handleBulkGridKeydown);
  el.bulkCancelBtn.addEventListener("click", cancelBulkJob);
  el.bulkBackToGridBtn.addEventListener("click", backToBulkGrid);
  el.bulkGoReviewBtn.addEventListener("click", () => switchTab("review"));

  el.bulkOriginalImage.addEventListener("load", () => {
    el.bulkOriginalImage.classList.add("is-loaded");
    el.bulkOriginalEmpty.classList.add("hidden");
  });
  el.bulkOriginalImage.addEventListener("error", () => {
    el.bulkOriginalImage.classList.add("hidden");
    el.bulkOriginalEmpty.textContent = "پیش‌نمایش این تصویر ممکن نیست.";
    el.bulkOriginalEmpty.classList.remove("hidden");
  });
  el.bulkResultImage.addEventListener("load", () => {
    el.bulkResultImage.classList.add("is-loaded");
    el.bulkResultEmpty.classList.add("hidden");
  });
  el.bulkResultImage.addEventListener("error", () => {
    el.bulkResultImage.classList.add("hidden");
    el.bulkResultEmpty.classList.remove("hidden");
    const spinner = el.bulkResultEmpty.querySelector(".spinner");
    if (spinner) spinner.classList.add("hidden");
    el.bulkResultEmptyText.textContent = "پیش‌نمایش نتیجه ممکن نیست.";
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
    if (state.modalOpen) {
      if (event.key === "Escape") {
        event.preventDefault();
        closeModelModal();
      }
      return;
    }
    const target = event.target;
    if (
      target &&
      (target.tagName === "INPUT" ||
        target.tagName === "TEXTAREA" ||
        target.tagName === "SELECT" ||
        target.isContentEditable)
    ) {
      return;
    }
    if (state.bulk.activeTab !== "review") {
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
    try {
      const payload = await api("/api/bulk/status");
      const job = payload && payload.job;
      if (job && job.state === "running") {
        state.bulk.job = job;
        state.bulk.runVisible = true;
        showBulkRunPanel(true);
        renderBulkRun();
        updateBulkTabStatus();
        scheduleBulkPoll(250);
      }
    } catch (_) {
      // Bulk endpoint unavailable; keep the planner usable.
    }
  }

  init();
})();
