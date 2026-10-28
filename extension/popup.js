// Real Active Chrome Window Tab & DOM Forensics Collector (currentWindow: true)

function extractTabDOMState() {
  const unsavedDrafts = Array.from(
    document.querySelectorAll('textarea, input[type="text"], input[type="search"], [contenteditable="true"]')
  )
    .map((el) => {
      const val = (el.value || el.innerText || "").trim();
      const label = el.getAttribute("placeholder") || el.getAttribute("aria-label") || el.name || el.tagName;
      return val ? `${label}: ${val}` : "";
    })
    .filter((text) => text.length > 0 && text.length < 1500);

  const visibleErrors = Array.from(
    document.querySelectorAll('[role="alert"], .error, .err, [class*="error"], [class*="warning"]')
  )
    .map((el) => (el.innerText || "").trim())
    .filter((text) => text.length > 0 && text.length < 500);

  const headings = Array.from(document.querySelectorAll("h1, h2, h3"))
    .map((h) => (h.innerText || "").trim())
    .filter((t) => t.length > 0 && t.length < 200)
    .slice(0, 6);

  const metaDescEl = document.querySelector('meta[name="description"], meta[property="og:description"]');
  const metaDescription = metaDescEl ? (metaDescEl.getAttribute("content") || "").trim() : "";

  const docHeight = Math.max(
    document.body ? document.body.scrollHeight : 0,
    document.documentElement ? document.documentElement.scrollHeight : 0,
    1
  );
  const winHeight = window.innerHeight || 1;
  const maxScroll = Math.max(1, docHeight - winHeight);
  const scrollPercentage = Math.min(100, Math.max(0, Math.round(((window.scrollY || 0) / maxScroll) * 100)));

  return {
    headings,
    metaDescription: metaDescription.slice(0, 500),
    selectedText: (window.getSelection() ? window.getSelection().toString() : "").trim().slice(0, 600),
    unsavedDrafts: unsavedDrafts.slice(0, 6),
    visibleErrors: visibleErrors.slice(0, 5),
    visibleTextSnippet: (document.body ? document.body.innerText : "").replace(/\s+/g, " ").trim().slice(0, 2500),
    scrollPositionY: Math.round(window.scrollY || 0),
    scrollPercentage,
    domAccessible: true,
  };
}

let currentWindowId = null;
let currentTabs = [];

function getDomain(url) {
  try {
    return new URL(url).hostname;
  } catch (e) {
    return url || "browser";
  }
}

function normalizeUrlForMatch(url) {
  if (!url || typeof url !== "string") return "";
  return url.split("#")[0].split("?")[0].replace(/\/+$/, "").trim().toLowerCase();
}

function isDashboardSelfTab(tab, serverUrl) {
  if (!tab || !tab.url) return false;
  if (serverUrl && tab.url.startsWith(serverUrl)) return true;
  return (
    tab.url.includes("previously-on-frontend") ||
    tab.url.includes("localhost:8080") ||
    tab.url.includes("127.0.0.1:8080")
  );
}

function findMatchingBrowserTab(allBrowserTabs, item, excludedIds, serverUrl) {
  const candidates = allBrowserTabs.filter(
    (t) => t && t.id && !excludedIds.has(t.id) && !isDashboardSelfTab(t, serverUrl)
  );
  if (item.chromeTabId !== undefined && item.chromeTabId !== null && item.chromeTabId !== "") {
    const byId = candidates.find((t) => t.id === Number(item.chromeTabId));
    if (byId) return byId;
  }
  if (item.url) {
    const norm = normalizeUrlForMatch(item.url);
    const byUrl =
      candidates.find((t) => t.url === item.url) ||
      candidates.find((t) => t.url && t.url.split("#")[0] === item.url.split("#")[0]) ||
      (norm ? candidates.find((t) => t.url && normalizeUrlForMatch(t.url) === norm) : null);
    if (byUrl) return byUrl;
  }
  if (item.title) {
    const cleanTitle = item.title.trim().toLowerCase();
    const byTitle =
      candidates.find((t) => (t.title || "").trim().toLowerCase() === cleanTitle) ||
      (cleanTitle.length >= 4
        ? candidates.find((t) => {
            const tt = (t.title || "").trim().toLowerCase();
            return tt.length >= 4 && (tt.includes(cleanTitle) || cleanTitle.includes(tt));
          })
        : null);
    if (byTitle) return byTitle;
  }
  return null;
}

async function ensureDashboardBridgeAndDrainQueue(serverUrl) {
  // 1. Inject content_bridge.js into any open Dashboard tabs so Close buttons work live
  try {
    const allTabs = await chrome.tabs.query({});
    for (const t of allTabs) {
      if (t.id && isDashboardSelfTab(t, serverUrl)) {
        chrome.scripting
          .executeScript({
            target: { tabId: t.id },
            files: ["content_bridge.js"],
          })
          .catch(() => {});
      }
    }
  } catch (e) {}

  // 2. Drain any pending tab close/reopen actions queued from the Dashboard
  try {
    const actResp = await fetch(`${serverUrl}/api/pending-tab-actions`, { credentials: "include" });
    if (actResp.ok) {
      const actData = await actResp.json();
      if (actData && Array.isArray(actData.actions) && actData.actions.length > 0) {
        const allBrowserTabs = await chrome.tabs.query({});
        const excludedIds = new Set();
        for (const act of actData.actions) {
          if (act.action === "CLOSE_TAB") {
            const target = findMatchingBrowserTab(allBrowserTabs, act, excludedIds, serverUrl);
            if (target && target.id) {
              excludedIds.add(target.id);
              try {
                await chrome.tabs.remove(target.id);
              } catch (e) {}
            }
          } else if (act.action === "CLOSE_TABS" && Array.isArray(act.tabs)) {
            for (const item of act.tabs) {
              const target = findMatchingBrowserTab(allBrowserTabs, item, excludedIds, serverUrl);
              if (target && target.id) {
                excludedIds.add(target.id);
                try {
                  await chrome.tabs.remove(target.id);
                } catch (e) {}
              }
            }
          } else if (act.action === "REOPEN_TABS" && Array.isArray(act.tabs)) {
            for (let i = 0; i < act.tabs.length; i++) {
              const u = act.tabs[i].url;
              if (u && (u.startsWith("http://") || u.startsWith("https://"))) {
                try {
                  await chrome.tabs.create({ url: u, active: i === 0 });
                } catch (e) {}
              }
            }
          }
        }
      }
    }
  } catch (e) {}
}

async function scanCurrentWindow() {
  const serverUrl = document.getElementById("server-url").value.replace(/\/$/, "");

  await ensureDashboardBridgeAndDrainQueue(serverUrl);

  // If the extension was originally loaded at v1.0.0 before background.js was added to manifest.json,
  // reload the extension runtime once so Chrome registers the background service worker permanently.
  try {
    const manifest = chrome.runtime.getManifest();
    if (!manifest.background && !sessionStorage.getItem("reloaded_manifest_v130")) {
      sessionStorage.setItem("reloaded_manifest_v130", "1");
      chrome.runtime.reload();
      return;
    }
  } catch (e) {}

  const win = await chrome.windows.getCurrent();
  currentWindowId = win.id;
  document.getElementById("window-badge").textContent = `Window #${win.id}`;

  const allTabs = await chrome.tabs.query({ currentWindow: true });

  // Filter out the dashboard tab itself ONLY if there are other tabs open in this window
  const nonDashboardTabs = allTabs.filter((t) => !isDashboardSelfTab(t, serverUrl));
  currentTabs = nonDashboardTabs.length > 0 ? nonDashboardTabs : allTabs;

  const container = document.getElementById("tabs-container");
  container.innerHTML = "";

  currentTabs.forEach((t, idx) => {
    const row = document.createElement("div");
    row.className = `tab-item ${t.active ? "active-tab" : ""}`;

    const left = document.createElement("div");
    left.className = "tab-left";

    if (t.favIconUrl && t.favIconUrl.startsWith("http")) {
      const img = document.createElement("img");
      img.src = t.favIconUrl;
      img.className = "tab-favicon";
      img.onerror = () => {
        img.style.display = "none";
      };
      left.appendChild(img);
    } else {
      const iconSpan = document.createElement("span");
      iconSpan.textContent = "🌐";
      iconSpan.style.fontSize = "12px";
      left.appendChild(iconSpan);
    }

    const titleDiv = document.createElement("div");
    titleDiv.className = "tab-title";
    titleDiv.title = `${t.title || "Untitled"}\n${t.url || ""}`;
    titleDiv.textContent = `${idx + 1}. ${t.title || t.url || "Untitled Tab"}`;
    left.appendChild(titleDiv);

    const badge = document.createElement("span");
    badge.className = `tag ${t.active ? "tag-active" : "tag-open"}`;
    badge.textContent = t.active ? "Active" : getDomain(t.url).replace(/^www\./, "").slice(0, 14);

    row.appendChild(left);
    row.appendChild(badge);
    container.appendChild(row);
  });

  document.getElementById("tab-counts").textContent = `${currentTabs.length} Open Tab${currentTabs.length === 1 ? "" : "s"}`;
}

async function freezeCurrentWindow() {
  const btn = document.getElementById("freeze-btn");
  const openBtn = document.getElementById("open-dashboard-btn");
  const statusEl = document.getElementById("status-msg");
  const serverUrl = document.getElementById("server-url").value.replace(/\/$/, "");
  const stickyText = document.getElementById("sticky-note").value.trim();

  btn.disabled = true;
  statusEl.style.color = "#1A73E8";
  statusEl.textContent = `1/3 Reading live DOM & context across ${currentTabs.length} tabs...`;

  try {
    const enrichedTabs = [];

    for (let i = 0; i < currentTabs.length; i++) {
      const tab = currentTabs[i];
      let domState = {
        headings: [],
        metaDescription: "",
        selectedText: "",
        unsavedDrafts: [],
        visibleErrors: [],
        visibleTextSnippet: "",
        scrollPositionY: 0,
        scrollPercentage: 0,
        domAccessible: false,
      };

      if (tab.url && (tab.url.startsWith("http://") || tab.url.startsWith("https://"))) {
        try {
          const results = await chrome.scripting.executeScript({
            target: { tabId: tab.id },
            func: extractTabDOMState,
          });
          if (results && results[0] && results[0].result) {
            domState = results[0].result;
          }
        } catch (err) {
          // Cross-origin or restricted tab; keep tab metadata
        }
      }

      const deltaSec = tab.lastAccessed
        ? Math.max(0, Math.round((Date.now() - tab.lastAccessed) / 1000))
        : 0;
      let lastAccessedLabel = "Active right now";
      if (!tab.active) {
        if (deltaSec < 60) lastAccessedLabel = `${deltaSec}s ago`;
        else if (deltaSec < 3600) lastAccessedLabel = `${Math.round(deltaSec / 60)}m ago`;
        else lastAccessedLabel = `${Math.round(deltaSec / 3600)}h ago`;
      }

      enrichedTabs.push({
        id: `win${currentWindowId}-tab-${i + 1}`,
        chromeTabId: tab.id,
        chromeWindowId: tab.windowId || currentWindowId,
        tabIndex: i + 1,
        title: tab.title || tab.url || `Tab #${i + 1}`,
        url: tab.url || "",
        domain: getDomain(tab.url),
        favIconUrl: tab.favIconUrl || "",
        active: Boolean(tab.active),
        pinned: Boolean(tab.pinned),
        audible: Boolean(tab.audible),
        lastAccessed: lastAccessedLabel,
        ...domState,
      });
    }

    statusEl.textContent = "2/3 Capturing active window visual snapshot...";
    let screenshotDataUrl = "";
    try {
      screenshotDataUrl = await chrome.tabs.captureVisibleTab(currentWindowId, { format: "png" });
    } catch (e) {
      console.warn("captureVisibleTab notice:", e);
    }

    statusEl.textContent = `3/3 Google ADK Agents analyzing ${enrichedTabs.length} real tabs...`;
    const stickyNotes = stickyText
      ? [{ id: `sn-${Date.now()}`, timestampSec: 2, text: stickyText, color: "blue" }]
      : [];

    const nowStr = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });

    const resp = await fetch(`${serverUrl}/api/freeze`, {
      method: "POST",
      credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        windowId: currentWindowId,
        capturedAtClient: `Frozen Today at ${nowStr}`,
        captureMode: `Chrome Window #${currentWindowId} (${enrichedTabs.length} Real Tabs)`,
        tabs: enrichedTabs,
        stickyNotes,
        screenshotDataUrl,
      }),
    });

    const data = await resp.json();
    if (data && data.success) {
      await ensureDashboardBridgeAndDrainQueue(serverUrl);
      statusEl.style.color = "#137333";
      statusEl.textContent = `✅ Captured ${enrichedTabs.length} tabs! Click "Open Dashboard" below.`;
      openBtn.classList.add("ready-highlight");
      openBtn.innerHTML = `<span>🚀 Open Dashboard (${enrichedTabs.length} Tabs Ready)</span>`;
    } else {
      statusEl.style.color = "#D93025";
      statusEl.textContent = "Error saving checkpoint.";
    }
  } catch (err) {
    statusEl.style.color = "#D93025";
    statusEl.textContent = `Error: ${err.message}. Make sure you are signed into the Dashboard URL first.`;
  } finally {
    btn.disabled = false;
  }
}

async function openOrFocusDashboard() {
  const serverUrl = document.getElementById("server-url").value.replace(/\/$/, "");
  const allTabs = await chrome.tabs.query({});
  const existingTab = allTabs.find((t) => isDashboardSelfTab(t, serverUrl));
  if (existingTab && existingTab.id) {
    await chrome.tabs.update(existingTab.id, { active: true });
    await chrome.windows.update(existingTab.windowId, { focused: true });
    await chrome.tabs.reload(existingTab.id);
  } else {
    await chrome.tabs.create({ url: serverUrl });
  }
}

document.addEventListener("DOMContentLoaded", () => {
  scanCurrentWindow();
  document.getElementById("freeze-btn").addEventListener("click", freezeCurrentWindow);
  document.getElementById("open-dashboard-btn").addEventListener("click", openOrFocusDashboard);
});
