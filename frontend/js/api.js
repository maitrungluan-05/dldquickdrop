(function (global) {
  const STORAGE_KEY = "dld_quickdrop_auth_v1";

  function _tr(key, vars, fallback) {
    if (global.QuickDropI18n && typeof global.QuickDropI18n.t === "function") {
      return global.QuickDropI18n.t(key, vars);
    }
    return fallback;
  }

  function loadAuth() {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      return raw ? JSON.parse(raw) : null;
    } catch (_e) {
      return null;
    }
  }

  function saveAuth(auth) {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(auth));
  }

  function clearAuth() {
    localStorage.removeItem(STORAGE_KEY);
  }

  function formatBytes(bytes) {
    if (!Number.isFinite(bytes) || bytes <= 0) return "0 B";
    const units = ["B", "KB", "MB", "GB"];
    let idx = 0;
    let val = bytes;
    while (val >= 1024 && idx < units.length - 1) {
      val /= 1024;
      idx += 1;
    }
    return `${val.toFixed(idx === 0 ? 0 : 1)} ${units[idx]}`;
  }

  function formatSpeed(bps) {
    if (!Number.isFinite(bps) || bps <= 0) return "";
    return `${formatBytes(bps)}/s`;
  }

  async function apiJson(url, options = {}) {
    const resp = await fetch(url, options);
    let data = null;
    try {
      data = await resp.json();
    } catch (_e) {
      data = null;
    }
    if (!resp.ok) {
      const errObj = data && data.error ? data.error : {};
      const err = new Error(
        errObj.message || _tr("api.err.request_failed", { status: resp.status }, `Request failed (${resp.status})`)
      );
      err.status = resp.status;
      err.code = errObj.code || "HTTP_ERROR";
      throw err;
    }
    return data;
  }

  function uploadFileWithProgress({ file, token, qualityMode = "original", onProgress }) {
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      const formData = new FormData();
      formData.append("source", "webapp");
      formData.append("quality_mode", qualityMode);
      formData.append("file", file, file.name);

      let startTime = performance.now();
      let lastLoaded = 0;
      let lastTime = startTime;

      xhr.open("POST", `/api/v1/upload?quality_mode=${encodeURIComponent(qualityMode)}`, true);
      xhr.setRequestHeader("Authorization", `Bearer ${token}`);
      xhr.timeout = 0;

      xhr.upload.onprogress = (ev) => {
        if (!ev.lengthComputable) return;
        const now = performance.now();
        const dt = Math.max(0.05, (now - lastTime) / 1000);
        const speed = (ev.loaded - lastLoaded) / dt;
        lastLoaded = ev.loaded;
        lastTime = now;
        const pct = Math.min(100, Math.round((ev.loaded / ev.total) * 100));
        if (onProgress) {
          onProgress({ loaded: ev.loaded, total: ev.total, percent: pct, speedBps: speed });
        }
      };

      xhr.onload = () => {
        let payload = null;
        try {
          payload = JSON.parse(xhr.responseText);
        } catch (_e) {
          payload = null;
        }
        if (xhr.status >= 200 && xhr.status < 300) {
          resolve(payload);
        } else {
          const errObj = payload && payload.error ? payload.error : {};
          const err = new Error(
            errObj.message || _tr("api.err.upload_failed", { status: xhr.status }, `Upload failed (${xhr.status})`)
          );
          err.status = xhr.status;
          err.code = errObj.code || "UPLOAD_FAILED";
          reject(err);
        }
      };

      xhr.onerror = () => {
        const err = new Error(
          _tr(
            "api.err.network_lost",
            null,
            "Network connection lost while uploading. Check Wi-Fi and Windows Receiver."
          )
        );
        err.code = "NETWORK_ERROR";
        reject(err);
      };

      xhr.onabort = () => {
        const err = new Error(_tr("api.err.upload_cancelled", null, "Upload cancelled."));
        err.code = "ABORTED";
        reject(err);
      };

      if (onProgress) {
        onProgress({ loaded: 0, total: file.size, percent: 0, speedBps: 0, xhr });
      }
      xhr.send(formData);
    });
  }

  async function downloadFileWithProgress({ url, token, filename, mimeType, onProgress }) {
    const resp = await fetch(url, {
      headers: token ? { Authorization: `Bearer ${token}` } : {}
    });
    if (!resp.ok) {
      let msg = _tr("api.err.download_failed", { status: resp.status }, `Download failed (${resp.status})`);
      try {
        const data = await resp.json();
        if (data && data.error && data.error.message) msg = data.error.message;
      } catch (_e) {}
      const err = new Error(msg);
      err.status = resp.status;
      throw err;
    }

    const total = Number(resp.headers.get("Content-Length") || 0);
    if (!resp.body || !resp.body.getReader) {
      const blob = await resp.blob();
      if (onProgress) onProgress({ loaded: blob.size, total: blob.size, percent: 100 });
      return new File([blob], filename, { type: mimeType || blob.type || "application/octet-stream" });
    }

    const reader = resp.body.getReader();
    const chunks = [];
    let received = 0;
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      chunks.push(value);
      received += value.byteLength;
      if (onProgress) {
        const pct = total > 0 ? Math.min(100, Math.round((received / total) * 100)) : 50;
        onProgress({ loaded: received, total, percent: pct });
      }
    }
    const blob = new Blob(chunks, { type: mimeType || "application/octet-stream" });
    if (onProgress) onProgress({ loaded: received, total: total || received, percent: 100 });
    return new File([blob], filename, { type: blob.type });
  }

  global.QuickDropAPI = {
    loadAuth,
    saveAuth,
    clearAuth,
    formatBytes,
    formatSpeed,
    apiJson,
    uploadFileWithProgress,
    downloadFileWithProgress
  };
})(window);
