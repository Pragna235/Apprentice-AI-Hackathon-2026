# Window-Scoped Tab Capture & ADK Agent Reasoning Mechanics

> [!IMPORTANT]
> **Strict Active-Window Isolation (`currentWindow: true`):**
> Clicking **"Freeze My Brain"** captures **only the currently active Chrome window** (`windowId: chrome.windows.WINDOW_ID_CURRENT`). If a user has multiple Chrome windows open (e.g., Window 1 with 20 work tabs and Window 2 with 20 personal or secondary-project tabs), **Window 2 is completely ignored and never read.** To capture Window 2 as its own separate episode, the user simply focuses Window 2 and clicks **"Freeze My Brain"** there.

---

## 1. Multi-Window Isolation & Episode Mapping

```mermaid
flowchart TD
    subgraph Browser ["User's Desktop Browser Session"]
        W1["🟢 Chrome Window 1 (ACTIVE — Focused)\n20 Open Tabs (Project A: QuickCart Pricing)"]
        W2["⚪ Chrome Window 2 (INACTIVE — Background)\n20 Open Tabs (Personal / Project B)"]
    end

    Click["User Clicks 'Freeze My Brain' in Window 1"] --> Query["chrome.tabs.query({ currentWindow: true })\nchrome.tabs.captureVisibleTab(WINDOW_ID_CURRENT)"]
    
    Query --> W1
    Query -. "Strictly Ignored (Zero Access)" .-> W2

    W1 --> Ep1["Saved as Episode #1:\n'QuickCart Pricing Launch'"]
    
    Note["If user wants Window 2 captured later:\nFocus Window 2 -> Click 'Freeze My Brain' -> Creates Episode #2"]
```

### Why Active-Window Scoping Matters
1. **Privacy & Data Safety by Design:** Unrelated or personal browser windows open in the background are never scanned or transmitted.
2. **One Window = One Project Episode:** Knowledge workers naturally separate projects by browser window. Scoping capture to `currentWindow: true` turns each window into a clean, self-contained **"Previously On…"** episode on the Monday Dashboard.

---

## 2. How the Extension Reads All Tabs in the Active Window (`< 200ms`)

No brittle custom parsers are needed. When **"Freeze My Brain"** is clicked, the Chrome Extension uses three native Chrome APIs to snapshot the active window:

### Step A: Query All Tabs in the Current Window
```javascript
// Fetches ONLY tabs in the currently focused Chrome window
const tabs = await chrome.tabs.query({ currentWindow: true });
```
This returns each tab's:
* `id`, `index`, `title`, and `url`
* `active` boolean (which tab the user is looking at right now)
* `lastAccessed` timestamp (giving the exact chronological order in which the user visited the tabs!)

### Step B: Parallel DOM & Unsaved-Input Extraction Across Open Tabs
For each accessible tab in `tabs`, `chrome.scripting.executeScript` runs a lightweight DOM reader in parallel:

```javascript
function extractTabDOMState() {
  // 1. Grab any unsaved/half-typed text in inputs, textareas, or chat/comment boxes
  const unsavedDrafts = Array.from(
    document.querySelectorAll('textarea, input[type="text"], [contenteditable="true"]')
  )
    .map((el) => (el.value || el.innerText || "").trim())
    .filter((text) => text.length > 0 && text.length < 2000);

  // 2. Grab visible error badges, stack traces, or broken spreadsheet formulas
  const visibleErrors = Array.from(
    document.querySelectorAll('[role="alert"], .error, .err, [class*="error"]')
  )
    .map((el) => (el.innerText || "").trim())
    .filter(Boolean);

  return {
    pageTitle: document.title,
    url: window.location.href,
    selectedText: window.getSelection()?.toString() || "",
    unsavedDrafts,
    visibleErrors,
    visibleTextSnippet: document.body?.innerText?.slice(0, 2500) || "",
    scrollPositionY: window.scrollY
  };
}
```

### Step C: Visual Snapshot + Optional Voice/Screen Recording
* **Default 1-Click Silent Mode:** Calls `chrome.tabs.captureVisibleTab(chrome.windows.WINDOW_ID_CURRENT, { format: "png" })` to grab a crisp screenshot of the active tab in the current window.
* **Optional Voice/Video Rant Mode:** Uses `MediaRecorder` + timestamped sticky notes if the user wants to talk through their thoughts.

---

## 3. How Google ADK Agents Understand "Where You Are Stuck" Without Manual Rules

We do **not** write manual `if/else` parsing code to understand the user's task. Instead, the `WorkspaceSnapshot` JSON (containing the current window's tabs sorted by `lastAccessed`, their `visibleTextSnippet`, `unsavedDrafts`, `visibleErrors`, `selectedText`, and the screenshot/video) is sent to our **Google ADK Multi-Agent Pipeline** on **Vertex AI Agent Engine**.

Because **`gemini-2.5-flash`** has a **1-million-token multimodal context window**, it reads all 20 tabs from the active window simultaneously:

| ADK Sub-Agent | Input Signals Used | Autonomous Output (via Strict `response_schema`) |
| :--- | :--- | :--- |
| **`workspace_detective_agent`** | Chronological `lastAccessed` tab order + `visibleTextSnippet` + `selectedText` + active screenshot/video | Infers the overarching goal, the exact tab/line where the user stopped, and the root cause of why they are stuck. |
| **`tab_triage_agent`** | All 20 tabs in the current window compared against the inferred goal | Splits the 20 tabs into **🎯 Core Context** (1-click reopen), **⏳ Parked Side-Quests**, and **🗑️ Noise / Safe to Close**. |
| **`proactive_prep_agent`** | Detected `visibleErrors` (e.g., `#VALUE!`, stack traces) + `unsavedDrafts` (half-typed chat/comments) | Pre-writes the **suggested code/formula fix** and completes the **Human-in-the-Loop (HITL) teammate message draft**. |
| **`avatar_director_agent`** | Structured outputs from Agents 1–3 + user's chosen Persona (*Thriller*, *Zen*, *Sitcom*, *2-Host*) | Generates the episode script and calls **`gemini-2.5-flash-preview-tts`** to synthesize the AI Avatar's voice recap. |

---

## 4. Dual Demo Support: Real Chrome Extension + Built-In Web Workspace Simulator

To guarantee a seamless developer and demo experience:
1. **Real Chrome Extension (`extension/`):** Captures your actual active Chrome window (`currentWindow: true`) in 1 click.
2. **Interactive Web Workspace Simulator (`frontend/`):** Includes a simulated multi-tab browser environment inside the web app pre-loaded with our 3 synthetic scenarios (*QuickCart Pricing Sheet*, *NovaPay Checkout API*, *FinPulse UX Flow*) so anyone testing via the Cloud Run URL can also edit live cells/drafts and trigger **"Freeze My Brain"** immediately.
