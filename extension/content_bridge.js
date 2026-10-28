// Content Script Bridge injected into the "Previously On..." Dashboard
// Keeps the Extension Service Worker awake and forwards Close/Reopen commands immediately.

(function () {
  function isExtensionContextValid() {
    try {
      return typeof chrome !== "undefined" && Boolean(chrome.runtime && chrome.runtime.id);
    } catch (e) {
      return false;
    }
  }

  if (!isExtensionContextValid()) {
    return;
  }

  // Remove any previous listener in this isolated world before attaching a fresh one
  if (window.__PREVIOUSLY_ON_MSG_HANDLER) {
    try {
      window.removeEventListener("message", window.__PREVIOUSLY_ON_MSG_HANDLER);
    } catch (e) {}
  }
  if (window.__PREVIOUSLY_ON_KEEPALIVE_TIMER) {
    try {
      clearInterval(window.__PREVIOUSLY_ON_KEEPALIVE_TIMER);
    } catch (e) {}
  }

  let keepAlivePort = null;

  function markBridgeReady() {
    try {
      if (document.documentElement) {
        document.documentElement.setAttribute("data-previously-on-extension", "active");
      }
      window.postMessage({ source: "previously-on-extension", action: "BRIDGE_READY" }, "*");
    } catch (e) {}
  }

  function connectKeepAlivePort() {
    if (!isExtensionContextValid()) return;
    try {
      keepAlivePort = chrome.runtime.connect({ name: "dashboard-keepalive" });
      markBridgeReady();
      keepAlivePort.onMessage.addListener((msg) => {
        if (msg && msg.requestId) {
          window.postMessage(
            {
              source: "previously-on-extension",
              requestId: msg.requestId,
              action: msg.action,
              response: msg.response || { ok: true },
            },
            "*"
          );
        }
      });
      keepAlivePort.onDisconnect.addListener(() => {
        keepAlivePort = null;
        if (isExtensionContextValid()) {
          setTimeout(connectKeepAlivePort, 1000);
        }
      });
    } catch (e) {}
  }

  connectKeepAlivePort();

  // Send periodic heartbeat messages over the port so Chrome MV3 never suspends background.js
  window.__PREVIOUSLY_ON_KEEPALIVE_TIMER = setInterval(() => {
    if (!isExtensionContextValid()) {
      clearInterval(window.__PREVIOUSLY_ON_KEEPALIVE_TIMER);
      return;
    }
    try {
      if (keepAlivePort) {
        keepAlivePort.postMessage({ action: "PING_BRIDGE" });
      } else {
        connectKeepAlivePort();
      }
    } catch (e) {
      connectKeepAlivePort();
    }
  }, 10000);

  function handleDashboardMessage(event) {
    if (event.source !== window || !event.data || event.data.source !== "previously-on-dashboard") {
      return;
    }

    // If this content script belongs to an older reloaded extension context, detach silently
    // so the newly injected content script can handle the message without interference.
    if (!isExtensionContextValid()) {
      window.removeEventListener("message", handleDashboardMessage);
      return;
    }

    const payload = event.data;
    try {
      chrome.runtime.sendMessage(payload, (response) => {
        const err = chrome.runtime.lastError;
        if (err && /invalidated/i.test(err.message || "")) {
          window.removeEventListener("message", handleDashboardMessage);
          return;
        }
        window.postMessage(
          {
            source: "previously-on-extension",
            requestId: payload.requestId,
            action: payload.action,
            response: err ? { ok: false, error: err.message } : response || { ok: true },
          },
          "*"
        );
      });
    } catch (e) {
      if (e && /invalidated/i.test(e.message || "")) {
        window.removeEventListener("message", handleDashboardMessage);
        return;
      }
      window.postMessage(
        {
          source: "previously-on-extension",
          requestId: payload.requestId,
          action: payload.action,
          response: { ok: false, error: e.message },
        },
        "*"
      );
    }
  }

  window.__PREVIOUSLY_ON_MSG_HANDLER = handleDashboardMessage;
  window.addEventListener("message", handleDashboardMessage);

  // Verify connection with background service worker right away
  try {
    chrome.runtime.sendMessage({ action: "PING_BRIDGE" }, (res) => {
      if (!chrome.runtime.lastError && res && res.ok) {
        markBridgeReady();
      }
    });
  } catch (e) {}

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", markBridgeReady, { once: true });
  } else {
    markBridgeReady();
  }
})();
