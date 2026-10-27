// Background Service Worker for "Previously On..." Chrome Extension
// Executes real browser tab closing (chrome.tabs.remove) and multi-tab reopening (chrome.tabs.create)

const DEFAULT_SERVER_URL = "https://previously-on-frontend-788201958704.us-central1.run.app";

async function injectBridgeIntoOpenDashboards() {
  try {
    const tabs = await chrome.tabs.query({ url: ["https://*.run.app/*", "http://localhost:*/*"] });
    for (const t of tabs) {
      if (t.id) {
        chrome.scripting.executeScript({
          target: { tabId: t.id },
          files: ["content_bridge.js"],
        }).catch(() => {});
      }
    }
  } catch (e) {}
}

chrome.runtime.onInstalled.addListener(() => {
  injectBridgeIntoOpenDashboards();
});
chrome.runtime.onStartup.addListener(() => {
  injectBridgeIntoOpenDashboards();
});

async function findMatchingOpenTab(chromeTabId, url, title) {
  if (chromeTabId) {
    try {
      const tab = await chrome.tabs.get(Number(chromeTabId));
      if (tab) return tab;
    } catch (e) {}
  }
  try {
    const allTabs = await chrome.tabs.query({});
    // Exclude the Previously On dashboard tab itself from being accidentally matched
    const candidateTabs = allTabs.filter((t) => !(t.url && t.url.includes("previously-on-frontend")));

    if (url) {
      const noHash = url.split("#")[0];
      const noQuery = noHash.split("?")[0];
      const match =
        candidateTabs.find((t) => t.url === url) ||
        candidateTabs.find((t) => t.url && t.url.split("#")[0] === noHash) ||
        candidateTabs.find((t) => t.url && t.url.split("?")[0] === noQuery);
      if (match) return match;
    }
    if (title) {
      const cleanTitle = title.trim().toLowerCase();
      const titleMatch =
        candidateTabs.find((t) => (t.title || "").trim().toLowerCase() === cleanTitle) ||
        candidateTabs.find((t) => (t.title || "").toLowerCase().includes(cleanTitle));
      if (titleMatch) return titleMatch;
    }
  } catch (e) {}
  return null;
}

async function executeBrowserAction(msg) {
  if (!msg || !msg.action) return { ok: false };

  if (msg.action === "PING_BRIDGE") {
    return { ok: true, bridgeActive: true };
  }

  if (msg.action === "CLOSE_TAB") {
    const target = await findMatchingOpenTab(msg.chromeTabId, msg.url, msg.title);
    if (target && target.id) {
      await chrome.tabs.remove(target.id);
      return { ok: true, closedInBrowser: true, removedTabId: target.id };
    }
    return { ok: true, closedInBrowser: false, note: "Tab already closed or not found" };
  }

  if (msg.action === "CLOSE_TABS") {
    const items = Array.isArray(msg.tabs) ? msg.tabs : [];
    let closedCount = 0;
    for (const item of items) {
      const target = await findMatchingOpenTab(item.chromeTabId, item.url, item.title);
      if (target && target.id) {
        try {
          await chrome.tabs.remove(target.id);
          closedCount++;
        } catch (e) {}
      }
    }
    return { ok: true, closedCount };
  }

  if (msg.action === "OPEN_OR_FOCUS_TAB") {
    const existing = await findMatchingOpenTab(msg.chromeTabId, msg.url, msg.title);
    if (existing && existing.id) {
      await chrome.tabs.update(existing.id, { active: true });
      if (existing.windowId) {
        await chrome.windows.update(existing.windowId, { focused: true });
      }
      return { ok: true, mode: "focused_existing" };
    } else if (msg.url) {
      await chrome.tabs.create({ url: msg.url, active: true });
      return { ok: true, mode: "created_new" };
    }
    return { ok: false };
  }

  if (msg.action === "REOPEN_TABS") {
    const items = Array.isArray(msg.tabs) ? msg.tabs : [];
    const validUrls = items
      .map((x) => x.url)
      .filter((u) => u && (u.startsWith("http://") || u.startsWith("https://")));

    let openedCount = 0;
    for (let i = 0; i < validUrls.length; i++) {
      try {
        await chrome.tabs.create({
          url: validUrls[i],
          active: i === 0,
        });
        openedCount++;
      } catch (e) {}
    }
    return { ok: true, reopenedCount: openedCount };
  }

  return { ok: false, error: "Unknown action" };
}

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  executeBrowserAction(msg)
    .then((res) => sendResponse(res))
    .catch((err) => sendResponse({ ok: false, error: err.message }));
  return true;
});

// Keepalive port from content_bridge.js
chrome.runtime.onConnect.addListener((port) => {
  if (port.name === "dashboard-keepalive") {
    port.onMessage.addListener((msg) => {
      if (msg && msg.action) {
        executeBrowserAction(msg).then((res) => {
          try {
            port.postMessage({ requestId: msg.requestId, response: res });
          } catch (e) {}
        });
      }
    });
  }
});

// Poll server queue every 1.5s whenever a Dashboard tab is open so commands work even if content_scripts are restricted
setInterval(async () => {
  try {
    const dashTabs = await chrome.tabs.query({ url: ["https://*.run.app/*", "http://localhost:*/*"] });
    if (!dashTabs || dashTabs.length === 0) return;

    const resp = await fetch(`${DEFAULT_SERVER_URL}/api/pending-tab-actions`, {
      method: "GET",
      credentials: "include",
    });
    if (!resp.ok) return;
    const data = await resp.json();
    if (data && Array.isArray(data.actions) && data.actions.length > 0) {
      for (const act of data.actions) {
        await executeBrowserAction(act);
      }
    }
  } catch (e) {}
}, 1500);
