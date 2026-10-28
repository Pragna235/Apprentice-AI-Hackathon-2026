// Background Service Worker for "Previously On..." Chrome Extension
// Executes real browser tab closing (chrome.tabs.remove) and multi-tab reopening (chrome.tabs.create)
// Commands arrive only from the dashboard page open in THIS browser (via content_bridge.js),
// so the extension can never act on another user's tabs.
const DASHBOARD_URL_PATTERNS = [
  "https://*.run.app/*",
  "http://localhost:*/*",
  "http://127.0.0.1:*/*",
];

// Private per-browser workspace ID: keeps each person's freezes separate without a sign-in.
async function getWorkspaceId() {
  const stored = await chrome.storage.local.get("workspaceId");
  if (stored && stored.workspaceId) return stored.workspaceId;
  const workspaceId = crypto.randomUUID() + "-" + crypto.randomUUID();
  await chrome.storage.local.set({ workspaceId });
  return workspaceId;
}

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
});

chrome.runtime.onStartup.addListener(() => {
  injectBridgeIntoOpenDashboards();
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
  } catch (e) {}
  return null;
}

async function executeBrowserAction(msg, senderTabId = null) {
  if (!msg || !msg.action) return { ok: false };

  if (msg.action === "PING_BRIDGE") {
    return { ok: true, bridgeActive: true };
  }

  if (msg.action === "GET_WORKSPACE_ID") {
    return { ok: true, workspaceId: await getWorkspaceId() };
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

  if (msg.action === "GROUP_TABS") {
    // Creates real Chrome tab groups: [{ name, color, tabs: [{ chromeTabId, url, title }] }]
    const groups = Array.isArray(msg.groups) ? msg.groups : [];
    const used = new Set(excludedIds);
    const results = [];
    for (const g of groups) {
      const tabIds = [];
      for (const item of g.tabs || []) {
        const target = await findMatchingOpenTab(item, used);
        if (target && target.id) {
          used.add(target.id);
          tabIds.push(target.id);
        }
      }
      if (tabIds.length === 0) {
        results.push({ id: g.id, name: g.name, groupedCount: 0 });
        continue;
      }
      try {
        const groupId = await chrome.tabs.group({ tabIds });
        await chrome.tabGroups.update(groupId, {
          title: g.name || "Group",
          color: g.color || "blue",
          collapsed: false,
        });
        results.push({ id: g.id, name: g.name, groupedCount: tabIds.length });
      } catch (e) {
        results.push({ id: g.id, name: g.name, groupedCount: 0, error: e.message });
      }
    }
    return { ok: true, results };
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
