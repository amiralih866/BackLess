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

    el.removeBtn.disabled = state.busy || !pending || !modelReady;
    el.skipBtn.disabled = state.busy || !pending;
    el.resetBtn.disabled = state.busy || !item || pending;
    el.removeBtn.title = pending && !modelReady
      ? "ابتدا یک مدل را دانلود و انتخاب کنید"
      : "";
    el.skipBtn.title = state.busy ? "در حال انجام عملیات" : "";
    if (el.imageModelSelect) {
      el.imageModelSelect.disabled = state.busy || !pending || !anyUsable;
    }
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
