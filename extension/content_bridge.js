// Content Script Bridge injected into the "Previously On..." Dashboard
// Keeps the Extension Service Worker awake and forwards Close/Reopen commands immediately.

if (!window.__PREVIOUSLY_ON_BRIDGE_INSTALLED) {
  window.__PREVIOUSLY_ON_BRIDGE_INSTALLED = true;

  let keepAlivePort = null;
  function connectPort() {
    try {
      keepAlivePort = chrome.runtime.connect({ name: "dashboard-keepalive" });
      keepAlivePort.onDisconnect.addListener(() => {
        keepAlivePort = null;
        setTimeout(connectPort, 1000);
      });
    } catch (e) {}
  }
  connectPort();

  window.addEventListener("message", (event) => {
    if (event.source !== window || !event.data || event.data.source !== "previously-on-dashboard") {
      return;
    }
    try {
      chrome.runtime.sendMessage(event.data, (response) => {
        const err = chrome.runtime.lastError;
        window.postMessage(
          {
            source: "previously-on-extension",
            requestId: event.data.requestId,
            action: event.data.action,
            response: err ? { ok: false, error: err.message } : response || { ok: true },
          },
          "*"
        );
      });
    } catch (e) {
      window.postMessage(
        {
          source: "previously-on-extension",
          requestId: event.data.requestId,
          action: event.data.action,
          response: { ok: false, error: e.message },
        },
        "*"
      );
    }
  });
}

document.documentElement.setAttribute("data-previously-on-extension", "active");
window.postMessage({ source: "previously-on-extension", action: "BRIDGE_READY" }, "*");
