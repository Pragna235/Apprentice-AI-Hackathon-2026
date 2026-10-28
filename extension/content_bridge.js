// Content Script Bridge injected into the "Previously On..." Dashboard
// Keeps the Extension Service Worker awake and forwards Close/Reopen commands immediately.
//
// This script may be injected several times (manifest + programmatic re-injection, and again after the
// extension is reloaded). Each copy takes a unique token; only the newest copy handles messages, so a stale
// copy left behind by a reloaded extension can never swallow commands.

(function () {
  const myToken = String(Date.now()) + "-" + Math.random().toString(36).slice(2);
  window.__PREVIOUSLY_ON_BRIDGE_TOKEN = myToken;

  function isCurrent() {
    return window.__PREVIOUSLY_ON_BRIDGE_TOKEN === myToken;
  }

  function contextAlive() {
    try {
      return Boolean(chrome.runtime && chrome.runtime.id);
    } catch (e) {
      return false;
    }
  }

  function connectPort() {
    if (!isCurrent() || !contextAlive()) return;
    try {
      const port = chrome.runtime.connect({ name: "dashboard-keepalive" });
      port.onDisconnect.addListener(() => {
        setTimeout(connectPort, 1000);
      });
    } catch (e) {}
  }
  connectPort();

  function reply(requestId, action, response) {
    window.postMessage({ source: "previously-on-extension", requestId, action, response }, "*");
  }

  window.addEventListener("message", (event) => {
    if (!isCurrent()) return;
    if (event.source !== window || !event.data || event.data.source !== "previously-on-dashboard") {
      return;
    }
    const { requestId, action } = event.data;
    if (!contextAlive()) {
      reply(requestId, action, {
        ok: false,
        error: "Extension was reloaded. Refresh this dashboard page to reconnect.",
      });
      return;
    }
    try {
      chrome.runtime.sendMessage(event.data, (response) => {
        const err = chrome.runtime.lastError;
        reply(requestId, action, err ? { ok: false, error: err.message } : response || { ok: true });
      });
    } catch (e) {
      reply(requestId, action, { ok: false, error: e.message });
    }
  });

  document.documentElement.setAttribute("data-previously-on-extension", "active");
  window.postMessage({ source: "previously-on-extension", action: "BRIDGE_READY" }, "*");
})();
