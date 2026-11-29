(function () {
  const {
    loadAuth,
    saveAuth,
    clearAuth,
    formatBytes,
    formatSpeed,
    apiJson,
    uploadFileWithProgress,
    downloadFileWithProgress
  } = window.QuickDropAPI;
  const { t, onChange } = window.QuickDropI18n;

  const pcSubtitle = document.getElementById("pc-subtitle");
  const connDot = document.getElementById("conn-dot");
  const connLabel = document.getElementById("conn-label");
  const globalAlert = document.getElementById("global-alert");

  const pairNeededCard = document.getElementById("pair-needed-card");
  const manualCodeInput = document.getElementById("manual-code-input");
  const manualNameInput = document.getElementById("manual-name-input");
  const manualPairBtn = document.getElementById("manual-pair-btn");

  const modeTabs = document.getElementById("mode-tabs");
  const tabSendBtn = document.getElementById("tab-send-btn");
  const tabReceiveBtn = document.getElementById("tab-receive-btn");
  const incomingBadge = document.getElementById("incoming-badge");

  const uploaderCard = document.getElementById("uploader-card");
  const deviceBadge = document.getElementById("device-badge");
  const unpairBtn = document.getElementById("unpair-btn");
  const qualityOriginalBtn = document.getElementById("quality-original-btn");
  const qualityOptimizedBtn = document.getElementById("quality-optimized-btn");
  const dropzone = document.getElementById("dropzone");
  const fileInput = document.getElementById("file-input");
  const selectionSummary = document.getElementById("selection-summary");
  const selectionText = document.getElementById("selection-text");
  const clearBtn = document.getElementById("clear-btn");
  const sendBtn = document.getElementById("send-btn");
  const previewGrid = document.getElementById("preview-grid");

  const queueCard = document.getElementById("queue-card");
  const queueList = document.getElementById("queue-list");
  const retryFailedBtn = document.getElementById("retry-failed-btn");

  const receiveCard = document.getElementById("receive-card");
  const refreshReceiveBtn = document.getElementById("refresh-receive-btn");
  const receiveEmpty = document.getElementById("receive-empty");
  const receiveList = document.getElementById("receive-list");

  let currentAuth = null;
  let activeTab = "send";
  let qualityMode = "original";
  let stagedFiles = [];
  let queueItems = [];
  let activeUploads = 0;
  const MAX_CONCURRENT = 2;

  // Support deep-link /?receive=<transfer_id> from Windows Receive QR
  const urlParams = new URLSearchParams(window.location.search);
  if (urlParams.has("receive")) {
    activeTab = "receive";
    window.history.replaceState({}, document.title, "/");
  }

  let outboundTransfers = [];
  const downloadTokens = new Map(); // transfer_id -> dl_token
  const fileDownloadStates = new Map(); // file_id -> { status, progress, error, fileObj }
  const previewObjectUrls = new Map(); // file_id -> objectURL
  let deviceWs = null;
  let pollTimer = null;
  let lastStatusState = null;
  let lastVerifiedInfo = null;
  let lastAlertKey = null;
  let lastAlertType = null;

  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
  }

  function showAlert(type, msg) {
    lastAlertKey = null;
    lastAlertType = type;
    if (!msg) {
      globalAlert.classList.add("hidden");
      return;
    }
    globalAlert.className = `alert alert-${type}`;
    globalAlert.textContent = msg;
    globalAlert.classList.remove("hidden");
  }

  function showAlertKey(type, key) {
    showAlert(type, t(key));
    lastAlertKey = key;
  }

  function setStatus(online, labelKey, subKey, subVars) {
    lastStatusState = { online, labelKey, subKey, subVars };
    connDot.className = `dot ${online ? "online" : "offline"}`;
    connLabel.textContent = t(labelKey);
    if (subKey) pcSubtitle.textContent = t(subKey, subVars);
  }

  function renderDeviceBadge() {
    if (!lastVerifiedInfo) return;
    const maxText =
      Number(lastVerifiedInfo.max_file_size_mb) === 0
        ? t("web.send.badge_unlimited")
        : t("web.send.badge_mb", { mb: lastVerifiedInfo.max_file_size_mb });
    deviceBadge.textContent = t("web.send.badge", {
      device: lastVerifiedInfo.device_name,
      max: maxText
    });
  }

  function setQualityMode(mode) {
    qualityMode = mode === "optimized" ? "optimized" : "original";
    qualityOriginalBtn.classList.toggle("active", qualityMode === "original");
    qualityOptimizedBtn.classList.toggle("active", qualityMode === "optimized");
  }

  qualityOriginalBtn.addEventListener("click", () => setQualityMode("original"));
  qualityOptimizedBtn.addEventListener("click", () => setQualityMode("optimized"));

  function switchTab(tab) {
    activeTab = tab;
    tabSendBtn.classList.toggle("active", tab === "send");
    tabReceiveBtn.classList.toggle("active", tab === "receive");
    if (!currentAuth) return;
    uploaderCard.classList.toggle("hidden", tab !== "send");
    queueCard.classList.toggle("hidden", tab !== "send" || !queueItems.length);
    receiveCard.classList.toggle("hidden", tab !== "receive");
    if (tab === "receive") {
      fetchOutboundTransfers();
    }
  }

  tabSendBtn.addEventListener("click", () => switchTab("send"));
  tabReceiveBtn.addEventListener("click", () => switchTab("receive"));

  async function verifySession() {
    currentAuth = loadAuth();
    if (!currentAuth || !currentAuth.device_token) {
      lastVerifiedInfo = null;
      setStatus(false, "web.status.unpaired", "web.subtitle.unpaired");
      pairNeededCard.classList.remove("hidden");
      modeTabs.classList.add("hidden");
      uploaderCard.classList.add("hidden");
      receiveCard.classList.add("hidden");
      stopRealtimeSync();
      return;
    }

    try {
      const info = await apiJson("/api/v1/auth/verify", {
        headers: { Authorization: `Bearer ${currentAuth.device_token}` }
      });
      lastVerifiedInfo = info;
      setStatus(true, "web.status.connected", "web.subtitle.pc", { server_name: info.server_name });
      renderDeviceBadge();
      if (info.default_quality_mode) {
        setQualityMode(info.default_quality_mode);
      }
      pairNeededCard.classList.add("hidden");
      modeTabs.classList.remove("hidden");
      switchTab(activeTab);
      showAlert(null, "");
      startRealtimeSync();
      await fetchOutboundTransfers();
    } catch (err) {
      stopRealtimeSync();
      if (err.status === 401 || err.status === 403) {
        lastVerifiedInfo = null;
        setStatus(
          false,
          err.code === "DEVICE_DISCONNECTED" ? "web.status.paused" : "web.status.revoked",
          "web.subtitle.re_pair"
        );
        if (err.status === 401) {
          clearAuth();
          currentAuth = null;
        }
        pairNeededCard.classList.remove("hidden");
        modeTabs.classList.add("hidden");
        uploaderCard.classList.add("hidden");
        receiveCard.classList.add("hidden");
        showAlert("error", err.message);
      } else {
        setStatus(false, "web.status.offline", "web.subtitle.unreachable");
        showAlertKey("error", "web.err.unreachable");
      }
    }
  }

  function startRealtimeSync() {
    if (!currentAuth || !currentAuth.device_token) return;
    if (!deviceWs || deviceWs.readyState > 1) {
      const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
      const wsUrl = `${proto}//${window.location.host}/api/v1/device/ws?token=${encodeURIComponent(currentAuth.device_token)}`;
      try {
        deviceWs = new WebSocket(wsUrl);
        deviceWs.onmessage = (ev) => {
          try {
            const msg = JSON.parse(ev.data);
            if (msg && msg.type === "outbound_transfer_created") {
              if (!stagedFiles.length && activeUploads === 0) {
                switchTab("receive");
              } else {
                fetchOutboundTransfers();
              }
              showAlertKey("info", "web.alert.new_outbound");
            } else if (msg && msg.type && msg.type.startsWith("outbound_")) {
              fetchOutboundTransfers();
            } else if (msg && (msg.type === "device_revoked" || msg.type === "device_disconnected")) {
              verifySession();
            }
          } catch (_e) {}
        };
        deviceWs.onclose = () => {
          deviceWs = null;
        };
      } catch (_e) {}
    }
    if (!pollTimer) {
      pollTimer = setInterval(() => {
        if (currentAuth && currentAuth.device_token) {
          fetchOutboundTransfers();
        }
      }, 4000);
    }
  }

  function stopRealtimeSync() {
    if (deviceWs) {
      try { deviceWs.close(); } catch (_e) {}
      deviceWs = null;
    }
    if (pollTimer) {
      clearInterval(pollTimer);
      pollTimer = null;
    }
  }

  manualPairBtn.addEventListener("click", async () => {
    const code = manualCodeInput.value.trim();
    if (!code) {
      showAlertKey("error", "web.pair.err_no_code");
      return;
    }
    manualPairBtn.disabled = true;
    try {
      const data = await apiJson("/api/v1/pairing/claim", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          code,
          device_name: manualNameInput.value.trim() || "iPhone Safari",
          device_type: /iPhone|iPad/i.test(navigator.userAgent) ? "iOS" : "Browser"
        })
      });
      saveAuth(data);
      manualCodeInput.value = "";
      await verifySession();
    } catch (err) {
      showAlert("error", err.message);
    } finally {
      manualPairBtn.disabled = false;
    }
  });

  unpairBtn.addEventListener("click", () => {
    clearAuth();
    currentAuth = null;
    clearStagedFiles();
    stopRealtimeSync();
    verifySession();
  });

  // ---- Send to PC ----

  function clearStagedFiles() {
    stagedFiles.forEach((item) => {
      if (item.objectUrl) URL.revokeObjectURL(item.objectUrl);
    });
    stagedFiles = [];
    fileInput.value = "";
    renderStaged();
  }

  function addFiles(fileList) {
    const incoming = Array.from(fileList || []);
    if (!incoming.length) return;
    for (const file of incoming) {
      const isImage = file.type.startsWith("image/") || /\.(jpe?g|png|webp|gif)$/i.test(file.name);
      const objectUrl = isImage ? URL.createObjectURL(file) : null;
      stagedFiles.push({
        id: `${Date.now()}-${Math.random().toString(16).slice(2)}`,
        file,
        objectUrl
      });
    }
    renderStaged();
  }

  function renderStaged() {
    previewGrid.innerHTML = "";
    if (!stagedFiles.length) {
      selectionSummary.classList.add("hidden");
      return;
    }
    const totalBytes = stagedFiles.reduce((acc, s) => acc + s.file.size, 0);
    selectionText.textContent = t("web.sel.summary", {
      count: stagedFiles.length,
      size: formatBytes(totalBytes)
    });
    selectionSummary.classList.remove("hidden");

    stagedFiles.forEach((item) => {
      const card = document.createElement("div");
      card.className = "preview-item";

      if (item.objectUrl) {
        const img = document.createElement("img");
        img.className = "preview-thumb";
        img.src = item.objectUrl;
        img.alt = item.file.name;
        card.appendChild(img);
      } else {
        const badge = document.createElement("div");
        badge.className = "preview-thumb";
        const ext = (item.file.name.split(".").pop() || "FILE").toUpperCase().slice(0, 5);
        badge.textContent = ext;
        card.appendChild(badge);
      }

      const removeBtn = document.createElement("button");
      removeBtn.className = "remove-chip";
      removeBtn.type = "button";
      removeBtn.textContent = "×";
      removeBtn.addEventListener("click", () => {
        if (item.objectUrl) URL.revokeObjectURL(item.objectUrl);
        stagedFiles = stagedFiles.filter((s) => s.id !== item.id);
        renderStaged();
      });
      card.appendChild(removeBtn);

      const meta = document.createElement("div");
      meta.className = "preview-meta";
      const nameEl = document.createElement("div");
      nameEl.className = "preview-name";
      nameEl.textContent = item.file.name;
      const sizeEl = document.createElement("div");
      sizeEl.className = "preview-size";
      sizeEl.textContent = formatBytes(item.file.size);
      meta.appendChild(nameEl);
      meta.appendChild(sizeEl);
      card.appendChild(meta);

      previewGrid.appendChild(card);
    });
  }

  fileInput.addEventListener("change", (ev) => addFiles(ev.target.files));
  clearBtn.addEventListener("click", clearStagedFiles);

  ["dragenter", "dragover"].forEach((evt) => {
    dropzone.addEventListener(evt, (e) => {
      e.preventDefault();
      dropzone.classList.add("dragover");
    });
  });
  ["dragleave", "drop"].forEach((evt) => {
    dropzone.addEventListener(evt, (e) => {
      e.preventDefault();
      dropzone.classList.remove("dragover");
    });
  });
  dropzone.addEventListener("drop", (e) => {
    if (e.dataTransfer && e.dataTransfer.files) {
      addFiles(e.dataTransfer.files);
    }
  });

  function renderQueue() {
    if (!queueItems.length || activeTab !== "send") {
      queueCard.classList.add("hidden");
      return;
    }
    queueCard.classList.remove("hidden");
    const hasFailed = queueItems.some((q) => q.status === "failed");
    retryFailedBtn.classList.toggle("hidden", !hasFailed);

    queueList.innerHTML = "";
    queueItems.forEach((item) => {
      const box = document.createElement("div");
      box.className = "queue-item";

      const row = document.createElement("div");
      row.className = "queue-row";
      const title = document.createElement("div");
      title.className = "queue-name";
      title.textContent = item.file.name;
      row.appendChild(title);

      if (item.status === "uploading" && item.xhr) {
        const cancelBtn = document.createElement("button");
        cancelBtn.className = "btn btn-sm btn-danger";
        cancelBtn.type = "button";
        cancelBtn.textContent = t("common.cancel");
        cancelBtn.addEventListener("click", () => item.xhr && item.xhr.abort());
        row.appendChild(cancelBtn);
      }
      box.appendChild(row);

      const track = document.createElement("div");
      track.className = "progress-track";
      const fill = document.createElement("div");
      fill.className = `progress-fill ${item.status === "completed" ? "done" : item.status === "failed" ? "error" : ""}`;
      fill.style.width = `${item.progress}%`;
      track.appendChild(fill);
      box.appendChild(track);

      const detail = document.createElement("div");
      detail.className = "muted";
      detail.style.fontSize = "12px";
      if (item.status === "queued") {
        detail.textContent = t("web.queue.queued", { size: formatBytes(item.file.size) });
      } else if (item.status === "uploading") {
        const spd = item.speedBps > 0 ? ` · ${formatSpeed(item.speedBps)}` : "";
        detail.textContent = t("web.queue.uploading", {
          pct: item.progress,
          speed: spd,
          size: formatBytes(item.file.size)
        });
      } else if (item.status === "completed") {
        if (item.savedFirst) {
          const first = item.savedFirst;
          if (first.compression_ratio && first.compression_ratio > 0) {
            detail.textContent = t("web.queue.saved_opt", {
              storedAs: item.storedAs,
              orig: formatBytes(first.original_size_bytes),
              final: formatBytes(first.size_bytes),
              pct: Math.round(first.compression_ratio * 100)
            });
          } else {
            detail.textContent = t("web.queue.saved_orig", {
              storedAs: item.storedAs,
              size: formatBytes(first.size_bytes)
            });
          }
        } else {
          detail.textContent = t("web.queue.saved_fallback", { name: item.storedAs || item.file.name });
        }
      } else {
        detail.textContent = t("web.queue.failed", { err: item.error || t("web.queue.unknown_err") });
        detail.style.color = "#FCA5A5";
      }
      box.appendChild(detail);

      queueList.appendChild(box);
    });
  }

  function pumpQueue() {
    if (!currentAuth || !currentAuth.device_token) return;
    while (activeUploads < MAX_CONCURRENT) {
      const next = queueItems.find((q) => q.status === "queued");
      if (!next) break;
      next.status = "uploading";
      next.progress = 0;
      activeUploads += 1;
      renderQueue();

      uploadFileWithProgress({
        file: next.file,
        token: currentAuth.device_token,
        qualityMode: next.qualityMode || qualityMode,
        onProgress: ({ percent, speedBps, xhr }) => {
          if (xhr) next.xhr = xhr;
          next.progress = percent;
          next.speedBps = speedBps;
          renderQueue();
        }
      })
        .then((res) => {
          next.status = "completed";
          next.progress = 100;
          const first = res && res.files && res.files[0];
          if (first) {
            next.storedAs = `${first.category}/${first.stored_filename}`;
            next.savedFirst = first;
          }
        })
        .catch((err) => {
          next.status = "failed";
          next.error = err.message;
          if (err.status === 401 || err.status === 403) {
            verifySession();
          }
        })
        .finally(() => {
          next.xhr = null;
          activeUploads -= 1;
          renderQueue();
          pumpQueue();
        });
    }
  }

  sendBtn.addEventListener("click", () => {
    if (!stagedFiles.length) return;
    stagedFiles.forEach((s) => {
      if (s.objectUrl) URL.revokeObjectURL(s.objectUrl);
      queueItems.unshift({
        id: s.id,
        file: s.file,
        qualityMode,
        status: "queued",
        progress: 0,
        speedBps: 0,
        error: null,
        xhr: null,
        storedAs: null,
        summaryText: null
      });
    });
    stagedFiles = [];
    fileInput.value = "";
    renderStaged();
    renderQueue();
    pumpQueue();
  });

  retryFailedBtn.addEventListener("click", () => {
    queueItems.forEach((q) => {
      if (q.status === "failed") {
        q.status = "queued";
        q.progress = 0;
        q.error = null;
      }
    });
    renderQueue();
    pumpQueue();
  });

  // ---- Receive from PC ----

  refreshReceiveBtn.addEventListener("click", () => fetchOutboundTransfers());

  async function fetchOutboundTransfers() {
    if (!currentAuth || !currentAuth.device_token) return;
    try {
      const data = await apiJson("/api/v1/outbound/transfers", {
        headers: { Authorization: `Bearer ${currentAuth.device_token}` }
      });
      outboundTransfers = (data && data.transfers) || [];
      const pendingCount = outboundTransfers.filter((t) => t.status === "pending").length;
      incomingBadge.textContent = String(pendingCount);
      incomingBadge.classList.toggle("hidden", pendingCount === 0);
      if (activeTab === "receive") {
        renderReceiveList();
      }
    } catch (_e) {}
  }

  async function loadThumbPreview(fileId, imgEl) {
    if (previewObjectUrls.has(fileId)) {
      imgEl.src = previewObjectUrls.get(fileId);
      return;
    }
    try {
      const resp = await fetch(`/api/v1/outbound/files/${fileId}/preview`, {
        headers: { Authorization: `Bearer ${currentAuth.device_token}` }
      });
      if (!resp.ok) return;
      const blob = await resp.blob();
      const objUrl = URL.createObjectURL(blob);
      previewObjectUrls.set(fileId, objUrl);
      imgEl.src = objUrl;
    } catch (_e) {}
  }

  function triggerBrowserSave(fileObj) {
    const url = URL.createObjectURL(fileObj);
    const a = document.createElement("a");
    a.href = url;
    a.download = fileObj.name;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 4000);
  }

  async function downloadSingleFile(transferId, fileRec) {
    const dlState = fileDownloadStates.get(fileRec.id) || {};
    dlState.status = "downloading";
    dlState.progress = 0;
    dlState.error = null;
    fileDownloadStates.set(fileRec.id, dlState);
    renderReceiveList();

    const dlToken = downloadTokens.get(transferId);
    const url = dlToken
      ? `/api/v1/outbound/files/${fileRec.id}/download?dl_token=${encodeURIComponent(dlToken)}`
      : `/api/v1/outbound/files/${fileRec.id}/download`;

    try {
      const fileObj = await downloadFileWithProgress({
        url,
        token: currentAuth.device_token,
        filename: fileRec.stored_filename,
        mimeType: fileRec.mime_type,
        onProgress: ({ percent }) => {
          dlState.progress = percent;
          renderReceiveList();
        }
      });
      dlState.status = "downloaded";
      dlState.progress = 100;
      dlState.fileObj = fileObj;
      fileDownloadStates.set(fileRec.id, dlState);
      triggerBrowserSave(fileObj);
      renderReceiveList();
      fetchOutboundTransfers();
    } catch (err) {
      dlState.status = "failed";
      dlState.error = err.message;
      fileDownloadStates.set(fileRec.id, dlState);
      renderReceiveList();
    }
  }

  function renderReceiveList() {
    const visible = outboundTransfers.filter((t) => t.status !== "declined");
    receiveEmpty.classList.toggle("hidden", visible.length > 0);
    receiveList.innerHTML = "";

    visible.forEach((tr) => {
      const box = document.createElement("div");
      box.className = "transfer-card";

      const header = document.createElement("div");
      header.className = "transfer-header";

      const left = document.createElement("div");
      const title = document.createElement("div");
      title.style.fontWeight = "700";
      title.textContent = t("web.receive.card_title", {
        source: tr.source_device || "Windows PC",
        count: tr.total_files
      });

      const sub = document.createElement("div");
      sub.className = "muted";
      sub.style.fontSize = "12px";
      const savedBytes = Math.max(0, (tr.original_total_bytes || 0) - (tr.total_bytes || 0));
      if (tr.quality_mode === "optimized" && savedBytes > 0) {
        sub.textContent = t("web.receive.sub_opt_saved", {
          orig: formatBytes(tr.original_total_bytes),
          final: formatBytes(tr.total_bytes),
          saved: formatBytes(savedBytes)
        });
      } else {
        sub.textContent = t("web.receive.sub_mode", {
          mode: tr.quality_mode === "optimized" ? t("web.quality.opt_title") : t("web.quality.orig_title"),
          size: formatBytes(tr.total_bytes)
        });
      }
      left.appendChild(title);
      left.appendChild(sub);

      const tag = document.createElement("span");
      tag.className = `tag ${tr.status}`;
      tag.textContent = tr.status.toUpperCase();

      header.appendChild(left);
      header.appendChild(tag);
      box.appendChild(header);

      // File rows
      (tr.files || []).forEach((f) => {
        const row = document.createElement("div");
        row.className = "receive-file-row";

        if (f.category === "photos" && tr.status !== "cancelled") {
          const img = document.createElement("img");
          img.className = "receive-thumb";
          img.alt = f.stored_filename;
          loadThumbPreview(f.id, img);
          row.appendChild(img);
        } else {
          const badge = document.createElement("div");
          badge.className = "receive-thumb";
          badge.textContent = (f.extension || ".FILE").replace(".", "").toUpperCase().slice(0, 5);
          row.appendChild(badge);
        }

        const info = document.createElement("div");
        info.className = "receive-file-info";
        const fname = document.createElement("div");
        fname.className = "queue-name";
        fname.textContent = f.stored_filename;

        const fmeta = document.createElement("div");
        fmeta.className = "muted";
        fmeta.style.fontSize = "12px";
        const dlState = fileDownloadStates.get(f.id);
        let sizeText = formatBytes(f.size_bytes);
        if (f.compression_ratio && f.compression_ratio > 0) {
          sizeText = `${formatBytes(f.original_size_bytes)} → ${formatBytes(f.size_bytes)}`;
        }
        if (dlState && dlState.status === "downloading") {
          fmeta.textContent = t("web.receive.downloading", { size: sizeText, pct: dlState.progress });
        } else if (dlState && dlState.status === "failed") {
          fmeta.textContent = t("web.receive.error", { err: dlState.error });
          fmeta.style.color = "#FCA5A5";
        } else if (dlState && dlState.status === "downloaded") {
          fmeta.textContent = t("web.receive.downloaded", { size: sizeText });
        } else {
          fmeta.textContent = t("web.receive.cat_size", {
            cat: f.category.toUpperCase(),
            size: sizeText
          });
        }

        info.appendChild(fname);
        info.appendChild(fmeta);
        row.appendChild(info);

        if (tr.status === "accepted" || tr.status === "transferring" || tr.status === "completed") {
          const dlBtn = document.createElement("button");
          dlBtn.className = "btn btn-sm btn-primary";
          dlBtn.type = "button";
          dlBtn.textContent = t(dlState && dlState.status === "downloaded" ? "web.receive.resave" : "web.receive.download");
          dlBtn.disabled = !!(dlState && dlState.status === "downloading");
          dlBtn.addEventListener("click", () => downloadSingleFile(tr.id, f));
          row.appendChild(dlBtn);

          if (dlState && dlState.fileObj && navigator.canShare && navigator.canShare({ files: [dlState.fileObj] })) {
            const shareBtn = document.createElement("button");
            shareBtn.className = "btn btn-sm btn-primary";
            shareBtn.type = "button";
            shareBtn.textContent = t("web.receive.save_photos");
            shareBtn.addEventListener("click", () => {
              navigator.share({ files: [dlState.fileObj], title: f.stored_filename }).catch(() => {});
            });
            row.appendChild(shareBtn);
          }
        }

        box.appendChild(row);
      });

      // Transfer-level action buttons (1-tap Accept & Download)
      if (tr.status === "pending") {
        const actions = document.createElement("div");
        actions.className = "row-actions";

        const acceptBtn = document.createElement("button");
        acceptBtn.className = "btn btn-primary btn-sm";
        acceptBtn.type = "button";
        const fileList = tr.files || [];
        acceptBtn.textContent =
          fileList.length > 1
            ? t("web.receive.accept_all", { count: fileList.length })
            : t("web.receive.accept_one");
        acceptBtn.addEventListener("click", async () => {
          acceptBtn.disabled = true;
          acceptBtn.textContent = t("web.receive.downloading_btn");
          try {
            const res = await apiJson(`/api/v1/outbound/transfers/${tr.id}/accept`, {
              method: "POST",
              headers: { Authorization: `Bearer ${currentAuth.device_token}` }
            });
            if (res && res.download_token) {
              downloadTokens.set(tr.id, res.download_token);
            }
            const filesToGet = (res && res.transfer && res.transfer.files) || fileList;
            for (const f of filesToGet) {
              await downloadSingleFile(tr.id, f);
            }
            await fetchOutboundTransfers();
          } catch (err) {
            showAlert("error", err.message);
            acceptBtn.disabled = false;
            acceptBtn.textContent =
              fileList.length > 1
                ? t("web.receive.accept_all", { count: fileList.length })
                : t("web.receive.accept_one");
          }
        });

        const declineBtn = document.createElement("button");
        declineBtn.className = "btn btn-danger btn-sm";
        declineBtn.type = "button";
        declineBtn.textContent = t("web.receive.decline");
        declineBtn.addEventListener("click", async () => {
          declineBtn.disabled = true;
          try {
            await apiJson(`/api/v1/outbound/transfers/${tr.id}/decline`, {
              method: "POST",
              headers: { Authorization: `Bearer ${currentAuth.device_token}` }
            });
            await fetchOutboundTransfers();
          } catch (err) {
            showAlert("error", err.message);
          }
        });

        actions.appendChild(acceptBtn);
        actions.appendChild(declineBtn);
        box.appendChild(actions);
      } else if ((tr.status === "accepted" || tr.status === "transferring") && (tr.files || []).length > 1) {
        const actions = document.createElement("div");
        actions.className = "row-actions";
        const dlAllBtn = document.createElement("button");
        dlAllBtn.className = "btn btn-primary btn-sm";
        dlAllBtn.type = "button";
        dlAllBtn.textContent = t("web.receive.download_all");
        dlAllBtn.addEventListener("click", async () => {
          dlAllBtn.disabled = true;
          for (const f of tr.files || []) {
            await downloadSingleFile(tr.id, f);
          }
          dlAllBtn.disabled = false;
        });
        actions.appendChild(dlAllBtn);
        box.appendChild(actions);
      }

      receiveList.appendChild(box);
    });
  }

  onChange(() => {
    if (lastStatusState) {
      setStatus(
        lastStatusState.online,
        lastStatusState.labelKey,
        lastStatusState.subKey,
        lastStatusState.subVars
      );
    }
    renderDeviceBadge();
    renderStaged();
    renderQueue();
    if (activeTab === "receive") {
      renderReceiveList();
    }
    if (lastAlertKey && lastAlertType) {
      showAlertKey(lastAlertType, lastAlertKey);
    }
  });

  verifySession();
})();
