(function () {
  const { loadAuth, saveAuth, apiJson } = window.QuickDropAPI;
  const { t, onChange } = window.QuickDropI18n;

  const RECEIVE_SHORTCUT_NAME = "Nhận DLD QuickDrop";
  const CLIENT_ID_STORAGE_KEY = "dld_quickdrop_client_id";
  const DEFAULT_SEND_URL = "https://www.icloud.com/shortcuts/725a987f70404d0c88237c4c6081879f";
  const DEFAULT_RECEIVE_URL = "https://www.icloud.com/shortcuts/ec8bb834639446908c85e6113285720d";

  function getOrCreateClientId() {
    try {
      let cid = localStorage.getItem(CLIENT_ID_STORAGE_KEY) || "";
      if (cid && /^[A-Za-z0-9_-]{8,128}$/.test(cid)) {
        return cid;
      }
      if (window.crypto && typeof window.crypto.randomUUID === "function") {
        cid = window.crypto.randomUUID().replace(/-/g, "");
      } else {
        cid = `dldcid_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 12)}`;
      }
      localStorage.setItem(CLIENT_ID_STORAGE_KEY, cid);
      return cid;
    } catch (_e) {
      return "";
    }
  }

  const alertBox = document.getElementById("alert-box");
  const claimCard = document.getElementById("claim-card");
  const pairedCard = document.getElementById("paired-card");
  const codeInput = document.getElementById("pairing-code-input");
  const nameInput = document.getElementById("device-name-input");
  const claimBtn = document.getElementById("claim-btn");

  const installSendBtn = document.getElementById("install-send-shortcut-btn");
  const installReceiveBtn = document.getElementById("install-receive-shortcut-btn");
  const downloadConfigBtn = document.getElementById("download-config-json-btn");
  const autoSaveBtn = document.getElementById("auto-save-shortcut-btn");
  const copyTokenFallbackBtn = document.getElementById("copy-token-fallback-btn");

  const uploadUrlCode = document.getElementById("upload-url-code");
  const fallbackUrlGroup = document.getElementById("fallback-url-group");
  const fallbackUploadUrlCode = document.getElementById("fallback-upload-url-code");
  const mdnsBadge = document.getElementById("mdns-badge");
  const authHeaderCode = document.getElementById("auth-header-code");
  const pullUrlCode = document.getElementById("pull-url-code");
  const rawUrlCode = document.getElementById("raw-url-code");
  const pushTopicGroup = document.getElementById("push-topic-group");
  const pushTopicCode = document.getElementById("push-topic-code");
  const toggleSecretBtn = document.getElementById("toggle-secret-btn");
  const copyTemplateBtn = document.getElementById("copy-template-btn");
  let lastPairedData = null;
  let secretVisible = false;
  let lastAlertKey = null;
  let lastAlertVars = null;
  let lastAlertType = null;

  function showAlert(type, message) {
    lastAlertKey = null;
    lastAlertVars = null;
    lastAlertType = type;
    alertBox.className = `alert alert-${type}`;
    alertBox.textContent = message;
    alertBox.classList.remove("hidden");
  }

  function showAlertKey(type, key, vars) {
    showAlert(type, t(key, vars));
    lastAlertKey = key;
    lastAlertVars = vars || null;
  }

  function buildShortcutConfigHref(rawToken, primaryUrl, mdnsUrl) {
    const cleanUrl = (primaryUrl || window.location.origin).trim().replace(/\/+$/, "");
    const cleanMdns = (mdnsUrl || cleanUrl).trim().replace(/\/+$/, "");
    const configJson = JSON.stringify({
      token: `Bearer ${rawToken}`,
      url: cleanUrl,
      ip_url: cleanUrl,
      mdns_url: cleanMdns,
      upload_url: `${cleanUrl}/api/v1/upload`
    });
    const shortcutUrl =
      `shortcuts://run-shortcut?name=${encodeURIComponent(RECEIVE_SHORTCUT_NAME)}` +
      `&input=text&text=${encodeURIComponent(configJson)}`;
    return { href: shortcutUrl, configJson };
  }

  function updatePairedBadges() {
    if (!lastPairedData) return;
    const data = lastPairedData;
    const baseUrl = (data.base_url || window.location.origin).replace(/\/+$/, "");
    if (data.fallback_upload_url && data.fallback_upload_url !== data.upload_url) {
      mdnsBadge.textContent = t("setup.paired.mdns_active", { host: data.mdns_hostname });
    } else {
      mdnsBadge.textContent = t("setup.paired.mdns_fallback", { url: baseUrl });
    }
    toggleSecretBtn.textContent = t(secretVisible ? "common.hide" : "common.show");
  }

  function renderPairedState(data) {
    lastPairedData = data;
    claimCard.classList.add("hidden");
    pairedCard.classList.remove("hidden");
    uploadUrlCode.textContent = data.upload_url;
    rawUrlCode.textContent = data.raw_upload_url;
    pullUrlCode.textContent =
      data.pull_url || data.upload_url.replace("/api/v1/upload", "/api/v1/outbound/shortcut/pull");

    const baseUrl = (data.base_url || window.location.origin).replace(/\/+$/, "");
    if (data.fallback_upload_url && data.fallback_upload_url !== data.upload_url) {
      fallbackUploadUrlCode.textContent = data.fallback_upload_url;
      fallbackUrlGroup.classList.remove("hidden");
    } else {
      fallbackUrlGroup.classList.add("hidden");
    }

    const headerValue = `Bearer ${data.device_token}`;
    authHeaderCode.dataset.secret = headerValue;
    secretVisible = false;
    authHeaderCode.textContent = `Bearer ${data.device_token.slice(0, 10)}••••••••••••`;
    updatePairedBadges();

    if (installSendBtn) {
      installSendBtn.setAttribute(
        "href",
        typeof SHORTCUT_SEND_URL !== "undefined" ? SHORTCUT_SEND_URL : DEFAULT_SEND_URL
      );
    }
    if (installReceiveBtn) {
      installReceiveBtn.setAttribute(
        "href",
        typeof SHORTCUT_RECEIVE_URL !== "undefined" ? SHORTCUT_RECEIVE_URL : DEFAULT_RECEIVE_URL
      );
    }
    if (downloadConfigBtn && data.device_token) {
      downloadConfigBtn.setAttribute(
        "href",
        `/api/v1/pair/config.json?token=${encodeURIComponent(data.device_token)}`
      );
    }
    if (autoSaveBtn && data.device_token) {
      const shortcutBaseUrl = (data.fallback_base_url || baseUrl).replace(/\/+$/, "");
      const { href, configJson } = buildShortcutConfigHref(data.device_token, shortcutBaseUrl, baseUrl);
      autoSaveBtn.setAttribute("href", href);
      autoSaveBtn.dataset.configJson = configJson;
    }

    if (pushTopicGroup && pushTopicCode) {
      if (data.push_notify_enabled && data.push_topic_name) {
        pushTopicCode.textContent = data.push_topic_name;
        pushTopicGroup.classList.remove("hidden");
      } else {
        pushTopicCode.textContent = "";
        pushTopicGroup.classList.add("hidden");
      }
    }
  }

  if (autoSaveBtn) {
    autoSaveBtn.addEventListener("click", (event) => {
      const targetHref = autoSaveBtn.getAttribute("href") || "";
      if (targetHref.startsWith("shortcuts://") && autoSaveBtn.dataset.configJson) {
        event.preventDefault();
        window.location.href = targetHref;
      }
    });
  }

  if (copyTokenFallbackBtn) {
    copyTokenFallbackBtn.addEventListener("click", async () => {
      const full = authHeaderCode.dataset.secret || "";
      if (!full) return;
      try {
        await navigator.clipboard.writeText(full);
        copyTokenFallbackBtn.textContent = t("setup.step2.copied_token");
        setTimeout(() => {
          copyTokenFallbackBtn.textContent = t("setup.step2.copy_token_btn");
        }, 1800);
      } catch (_e) {
        showAlertKey("info", "setup.step2.copy_token_fail");
      }
    });
  }

  if (copyTemplateBtn) {
    copyTemplateBtn.addEventListener("click", async () => {
      if (!lastPairedData) return;
      const baseUrl = (lastPairedData.base_url || window.location.origin).replace(/\/+$/, "");
      const cfg = {
        token: `Bearer ${lastPairedData.device_token}`,
        url: baseUrl,
        send_to_pc_url: lastPairedData.upload_url,
        receive_from_pc_url:
          lastPairedData.pull_url ||
          lastPairedData.upload_url.replace("/api/v1/upload", "/api/v1/outbound/shortcut/pull"),
        fallback_upload_url: lastPairedData.fallback_upload_url || lastPairedData.upload_url
      };
      try {
        await navigator.clipboard.writeText(JSON.stringify(cfg, null, 2));
        copyTemplateBtn.textContent = t("setup.adv.copied_json");
        setTimeout(() => {
          copyTemplateBtn.textContent = t("setup.adv.copy_json");
        }, 1600);
      } catch (_e) {
        showAlertKey("info", "common.copy_failed_manual");
      }
    });
  }

  toggleSecretBtn.addEventListener("click", () => {
    const full = authHeaderCode.dataset.secret || "";
    if (!full) return;
    if (!secretVisible) {
      authHeaderCode.textContent = full;
      secretVisible = true;
    } else {
      authHeaderCode.textContent = `${full.slice(0, 17)}••••••••••••`;
      secretVisible = false;
    }
    toggleSecretBtn.textContent = t(secretVisible ? "common.hide" : "common.show");
  });

  document.querySelectorAll(".copy-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const target = document.getElementById(btn.dataset.target);
      if (!target) return;
      const text = btn.dataset.secretCopy ? target.dataset.secret : target.textContent;
      try {
        await navigator.clipboard.writeText(text);
        btn.textContent = t("common.copied");
        setTimeout(() => {
          btn.textContent = t("common.copy");
        }, 1400);
      } catch (_e) {
        showAlertKey("info", "common.copy_failed_manual");
      }
    });
  });

  async function submitClaim() {
    const code = codeInput.value.trim();
    const deviceName = nameInput.value.trim() || "iPhone";
    if (!code) {
      showAlertKey("error", "setup.claim.err_no_code");
      return;
    }

    claimBtn.disabled = true;
    claimBtn.textContent = t("setup.claim.pairing");
    showAlertKey("info", "setup.claim.waiting_approval");
    try {
      const result = await apiJson("/api/v1/pairing/claim", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          code,
          device_name: deviceName,
          device_type: /iPad/i.test(navigator.userAgent)
            ? "iPad"
            : /iPhone/i.test(navigator.userAgent)
            ? "iPhone"
            : "Browser",
          client_id: getOrCreateClientId()
        })
      });
      saveAuth(result);
      showAlertKey("success", "setup.claim.success", { server_name: result.server_name });
      renderPairedState(result);
    } catch (err) {
      showAlert("error", err.message);
    } finally {
      claimBtn.disabled = false;
      claimBtn.textContent = t("setup.claim.btn");
    }
  }

  claimBtn.addEventListener("click", submitClaim);

  onChange(() => {
    updatePairedBadges();
    if (lastAlertKey && lastAlertType) {
      showAlertKey(lastAlertType, lastAlertKey, lastAlertVars);
    }
    if (claimBtn.disabled) {
      claimBtn.textContent = t("setup.claim.pairing");
    }
  });

  // Read ?code=... from QR scan and strip it immediately from address bar
  const params = new URLSearchParams(window.location.search);
  const urlCode = params.get("code");
  if (urlCode) {
    codeInput.value = urlCode;
    window.history.replaceState({}, document.title, window.location.pathname || "/setup");
    // Auto-claim for 1-scan QR experience
    submitClaim();
  } else {
    const existing = loadAuth();
    if (existing && existing.device_token) {
      apiJson("/api/v1/auth/verify", {
        headers: { Authorization: `Bearer ${existing.device_token}` }
      })
        .then((verified) => {
          renderPairedState({ ...existing, ...verified });
          showAlertKey("info", "setup.claim.existing", {
            server_name: verified.server_name,
            device_name: verified.device_name
          });
        })
        .catch(() => {
          // Existing token invalid/revoked; allow fresh pairing
        });
    }
  }
})();
