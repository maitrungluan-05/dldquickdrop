(function () {
  const { loadAuth, saveAuth, apiJson } = window.QuickDropAPI;

  const alertBox = document.getElementById("alert-box");
  const claimCard = document.getElementById("claim-card");
  const pairedCard = document.getElementById("paired-card");
  const codeInput = document.getElementById("pairing-code-input");
  const nameInput = document.getElementById("device-name-input");
  const claimBtn = document.getElementById("claim-btn");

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

  function showAlert(type, message) {
    alertBox.className = `alert alert-${type}`;
    alertBox.textContent = message;
    alertBox.classList.remove("hidden");
  }

  function renderPairedState(data) {
    lastPairedData = data;
    claimCard.classList.add("hidden");
    pairedCard.classList.remove("hidden");
    uploadUrlCode.textContent = data.upload_url;
    rawUrlCode.textContent = data.raw_upload_url;
    pullUrlCode.textContent = data.pull_url || data.upload_url.replace("/api/v1/upload", "/api/v1/outbound/shortcut/pull");
    if (data.fallback_upload_url && data.fallback_upload_url !== data.upload_url) {
      fallbackUploadUrlCode.textContent = data.fallback_upload_url;
      fallbackUrlGroup.classList.remove("hidden");
      mdnsBadge.textContent = `Zero-Config mDNS active (${data.mdns_hostname}) — stays connected even when your PC IP changes.`;
    } else {
      fallbackUrlGroup.classList.add("hidden");
      mdnsBadge.textContent = "Your token is saved in this browser for the Web Uploader fallback.";
    }
    const headerValue = `Bearer ${data.device_token}`;
    authHeaderCode.dataset.secret = headerValue;
    authHeaderCode.textContent = `Bearer ${data.device_token.slice(0, 10)}••••••••••••`;
    toggleSecretBtn.textContent = "Show";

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

  if (copyTemplateBtn) {
    copyTemplateBtn.addEventListener("click", async () => {
      if (!lastPairedData) return;
      const cfg = {
        send_to_pc_url: lastPairedData.upload_url,
        receive_from_pc_url: lastPairedData.pull_url || lastPairedData.upload_url.replace("/api/v1/upload", "/api/v1/outbound/shortcut/pull"),
        fallback_upload_url: lastPairedData.fallback_upload_url || lastPairedData.upload_url,
        headers: {
          Authorization: `Bearer ${lastPairedData.device_token}`
        },
        form_field: "file"
      };
      try {
        await navigator.clipboard.writeText(JSON.stringify(cfg, null, 2));
        copyTemplateBtn.textContent = "Copied Config JSON";
        setTimeout(() => { copyTemplateBtn.textContent = "Copy Pre-Configured Shortcut JSON"; }, 1600);
      } catch (_e) {
        showAlert("info", "Copy failed in browser.");
      }
    });
  }

  toggleSecretBtn.addEventListener("click", () => {
    const full = authHeaderCode.dataset.secret || "";
    if (!full) return;
    if (toggleSecretBtn.textContent === "Show") {
      authHeaderCode.textContent = full;
      toggleSecretBtn.textContent = "Hide";
    } else {
      authHeaderCode.textContent = `${full.slice(0, 17)}••••••••••••`;
      toggleSecretBtn.textContent = "Show";
    }
  });

  document.querySelectorAll(".copy-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const target = document.getElementById(btn.dataset.target);
      if (!target) return;
      const text = btn.dataset.secretCopy ? target.dataset.secret : target.textContent;
      try {
        await navigator.clipboard.writeText(text);
        const orig = btn.textContent;
        btn.textContent = "Copied";
        setTimeout(() => { btn.textContent = orig; }, 1400);
      } catch (_e) {
        showAlert("info", "Copy failed in browser — select the text manually to copy.");
      }
    });
  });

  async function submitClaim() {
    const code = codeInput.value.trim();
    const deviceName = nameInput.value.trim() || "iPhone";
    if (!code) {
      showAlert("error", "Enter or scan a pairing code from your Windows PC.");
      return;
    }

    claimBtn.disabled = true;
    claimBtn.textContent = "Pairing...";
    try {
      const result = await apiJson("/api/v1/pairing/claim", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          code,
          device_name: deviceName,
          device_type: /iPad/i.test(navigator.userAgent) ? "iPad" : (/iPhone/i.test(navigator.userAgent) ? "iPhone" : "Browser")
        })
      });
      saveAuth(result);
      showAlert("success", `Paired with ${result.server_name} successfully!`);
      renderPairedState(result);
    } catch (err) {
      showAlert("error", err.message);
    } finally {
      claimBtn.disabled = false;
      claimBtn.textContent = "Complete Pairing";
    }
  }

  claimBtn.addEventListener("click", submitClaim);

  // Read ?code=... from QR scan and strip it immediately from address bar
  const params = new URLSearchParams(window.location.search);
  const urlCode = params.get("code");
  if (urlCode) {
    codeInput.value = urlCode;
    window.history.replaceState({}, document.title, "/setup");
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
          showAlert("info", `Already paired to ${verified.server_name} as ${verified.device_name}.`);
        })
        .catch(() => {
          // Existing token invalid/revoked; allow fresh pairing
        });
    }
  }
})();
