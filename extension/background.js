// Background Service Worker for "Previously On..." Chrome Extension
// Executes real browser tab closing (chrome.tabs.remove) and multi-tab reopening (chrome.tabs.create)

const DEFAULT_SERVER_URL = "https://previously-on-frontend-788201958704.us-central1.run.app";
const DASHBOARD_URL_PATTERNS = [
  "https://*.run.app/*",
  "http://localhost:*/*",
  "http://127.0.0.1:*/*",
];

function isDashboardUrl(url) {
  if (!url || typeof url !== "string") return false;
  return (
    url.includes("previously-on-frontend") ||
    url.includes("localhost:8080") ||
    url.includes("127.0.0.1:8080")
  );
}

function stripHash(url) {
  if (!url || typeof url !== "string") return "";
  return url.split("#")[0].replace(/\/+$/, "").trim();
}

function normalizeUrl(url) {
  if (!url || typeof url !== "string") return "";
  return url.split("#")[0].split("?")[0].replace(/\/+$/, "").trim().toLowerCase();
}

function extractHostname(url) {
  if (!url || typeof url !== "string") return "";
  try {
    return new URL(url).hostname.replace(/^www\./, "").toLowerCase();
  } catch (e) {
    return "";
  }
}

async function injectBridgeIntoOpenDashboards() {
  try {
    const tabs = await chrome.tabs.query({ url: DASHBOARD_URL_PATTERNS });
    for (const t of tabs) {
      if (t.id) {
        chrome.scripting
          .executeScript({
            target: { tabId: t.id },
            files: ["content_bridge.js"],
          })
          .catch(() => {});
      }
    }
  } catch (e) {}
}

chrome.runtime.onInstalled.addListener(() => {
  injectBridgeIntoOpenDashboards();
  pollPendingServerActions();
});

chrome.runtime.onStartup.addListener(() => {
  injectBridgeIntoOpenDashboards();
  pollPendingServerActions();
});

chrome.tabs.onUpdated.addListener((tabId, changeInfo, tab) => {
  if (tab && tab.url && isDashboardUrl(tab.url)) {
    if (changeInfo.status === "loading" || changeInfo.status === "complete") {
      chrome.scripting
        .executeScript({
          target: { tabId },
          files: ["content_bridge.js"],
        })
        .catch(() => {});
      pollPendingServerActions();
    }
  }
});

chrome.tabs.onActivated.addListener(async (activeInfo) => {
  try {
    const tab = await chrome.tabs.get(activeInfo.tabId);
    if (tab && tab.url && isDashboardUrl(tab.url)) {
      chrome.scripting
        .executeScript({
          target: { tabId: tab.id },
          files: ["content_bridge.js"],
        })
        .catch(() => {});
      pollPendingServerActions();
    }
  } catch (e) {}
});

async function findMatchingOpenTab(item, excludedTabIds = new Set()) {
  const chromeTabId = item && item.chromeTabId;
  const url = (item && item.url) || "";
  const title = (item && item.title) || "";
  const domain = (item && item.domain) || "";

  try {
    const allTabs = await chrome.tabs.query({});
    // Exclude the Previously On dashboard tab itself and any already-matched tabs
    const candidateTabs = allTabs.filter(
      (t) => t && t.id && !excludedTabIds.has(t.id) && !isDashboardUrl(t.url)
    );

    // 1. Exact Chrome Tab ID match
    if (chromeTabId !== undefined && chromeTabId !== null && chromeTabId !== "") {
      const numericId = Number(chromeTabId);
      if (!Number.isNaN(numericId)) {
        const idMatch = candidateTabs.find((t) => t.id === numericId);
        if (idMatch) return idMatch;
      }
    }

    // 2. Exact or normalized URL match
    if (url) {
      const targetNoHash = stripHash(url);
      const targetNorm = normalizeUrl(url);

      const urlMatch =
        candidateTabs.find((t) => t.url === url) ||
        candidateTabs.find((t) => t.url && stripHash(t.url) === targetNoHash) ||
        (targetNorm
          ? candidateTabs.find((t) => t.url && normalizeUrl(t.url) === targetNorm)
          : null);
      if (urlMatch) return urlMatch;
    }

    // 3. Exact or substring Title match
    if (title) {
      const cleanTitle = title.trim().toLowerCase();
      if (cleanTitle) {
        const exactTitleMatch = candidateTabs.find(
          (t) => (t.title || "").trim().toLowerCase() === cleanTitle
        );
        if (exactTitleMatch) return exactTitleMatch;

        if (cleanTitle.length >= 4) {
          const partialTitleMatch = candidateTabs.find((t) => {
            const tabTitle = (t.title || "").trim().toLowerCase();
            return (
              tabTitle.length >= 4 &&
              (tabTitle.includes(cleanTitle) || cleanTitle.includes(tabTitle))
            );
          });
          if (partialTitleMatch) return partialTitleMatch;
        }
      }
    }

    // 4. Hostname fallback match if URL or domain is provided
    const targetHost = extractHostname(url) || domain.replace(/^www\./, "").toLowerCase();
    if (targetHost && targetHost !== "browser" && targetHost !== "newtab") {
      const hostMatches = candidateTabs.filter(
        (t) => extractHostname(t.url) === targetHost
      );
      if (hostMatches.length > 0) {
        return hostMatches[0];
      }
    }
  } catch (e) {}
  return null;
}

async function executeBrowserAction(msg, senderTabId = null) {
  if (!msg || !msg.action) return { ok: false };

  if (msg.action === "PING_BRIDGE") {
    return { ok: true, bridgeActive: true };
  }

  const excludedIds = new Set();
  if (senderTabId) excludedIds.add(senderTabId);

  if (msg.action === "CLOSE_TAB") {
    const target = await findMatchingOpenTab(msg, excludedIds);
    if (target && target.id) {
      try {
        await chrome.tabs.remove(target.id);
        return { ok: true, closedInBrowser: true, removedTabId: target.id };
      } catch (e) {
        return { ok: false, closedInBrowser: false, error: e.message };
      }
    }
    return { ok: true, closedInBrowser: false, note: "Tab already closed or not found" };
  }

  if (msg.action === "CLOSE_TABS") {
    const items = Array.isArray(msg.tabs) ? msg.tabs : [];
    let closedCount = 0;
    const removedIds = [];
    for (const item of items) {
      const target = await findMatchingOpenTab(item, excludedIds);
      if (target && target.id) {
        excludedIds.add(target.id);
        try {
          await chrome.tabs.remove(target.id);
          closedCount++;
          removedIds.push(target.id);
        } catch (e) {}
      }
    }
    return { ok: true, closedInBrowser: closedCount > 0, closedCount, removedIds };
  }

  if (msg.action === "OPEN_OR_FOCUS_TAB") {
    const existing = await findMatchingOpenTab(msg, excludedIds);
    if (existing && existing.id) {
      await chrome.tabs.update(existing.id, { active: true });
      if (existing.windowId) {
        await chrome.windows.update(existing.windowId, { focused: true });
      }
      return { ok: true, mode: "focused_existing", tabId: existing.id };
    } else if (msg.url) {
      const created = await chrome.tabs.create({ url: msg.url, active: true });
      return { ok: true, mode: "created_new", tabId: created ? created.id : null };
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
  const senderTabId = sender && sender.tab ? sender.tab.id : null;
  executeBrowserAction(msg, senderTabId)
    .then((res) => sendResponse(res))
    .catch((err) => sendResponse({ ok: false, error: err.message }));
  return true;
});

// Keepalive port from content_bridge.js
chrome.runtime.onConnect.addListener((port) => {
  if (port.name === "dashboard-keepalive") {
    const senderTabId = port.sender && port.sender.tab ? port.sender.tab.id : null;
    port.onMessage.addListener((msg) => {
      if (msg && msg.action) {
        executeBrowserAction(msg, senderTabId).then((res) => {
          try {
            if (msg.requestId) {
              port.postMessage({ requestId: msg.requestId, action: msg.action, response: res });
            }
          } catch (e) {}
        });
      }
    });
  }
});

async function pollPendingServerActions() {
  try {
    const dashTabs = await chrome.tabs.query({ url: DASHBOARD_URL_PATTERNS });
    const origins = new Set([DEFAULT_SERVER_URL]);
    if (dashTabs && dashTabs.length > 0) {
      for (const dt of dashTabs) {
        if (dt.url) {
          try {
            origins.add(new URL(dt.url).origin);
          } catch (e) {}
        }
      }
    } else {
      return;
    }

    for (const origin of origins) {
      try {
        const resp = await fetch(`${origin}/api/pending-tab-actions`, {
          method: "GET",
          credentials: "include",
        });
        if (!resp.ok) continue;
        const data = await resp.json();
        if (data && Array.isArray(data.actions) && data.actions.length > 0) {
          for (const act of data.actions) {
            await executeBrowserAction(act);
          }
        }
      } catch (e) {}
    }
  } catch (e) {}
}

// Poll server queue every 1.2s whenever a Dashboard tab is open
setInterval(pollPendingServerActions, 1200);
