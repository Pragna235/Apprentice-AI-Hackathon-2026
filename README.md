# 📺 Previously On… — Your Personal Workspace Assistant
*Apprentice AI Hackathon 2026 · One-Page Overview*

Frontend Deployment Link - https://previously-on-frontend-788201958704.us-central1.run.app/#ws=cfd99706-d4ec-4823-a37e-727395e5f66c-fb871fd2-1ee1-42d8-bf47-35178ef3fd18

Submission Video link - https://drive.google.com/file/d/19ss9m8WDAWsKyWgaHU4BSMC0mlnCYBVk/view?usp=sharing

---

## 🧩 The Problem
You step away from work — for the evening, a weekend, or a packed afternoon of meetings — with **30+ browser tabs** open across docs, code reviews, bugs, chats, and dashboards. When you come back, you stare at a wall of tabs:

- *What was I working on, and which exact tab did I stop at?*
- *Which tabs belong to which project, and which are safe to close?*
- *What are my top priorities right now, and when will I find focus time to finish them?*

Rebuilding that mental context takes **15–30 minutes** of tab-hopping every single time.

## 💡 Our Solution
**Previously On…** works like the *"Previously on…"* recap at the start of a TV episode — built for your real browser workspace.

1. **❄️ Freeze (One Click):** Our Chrome Extension captures your open tabs, existing Chrome tab groups, a **snapshot of the screen you had open**, and your exact local timestamp & timezone.
2. **🧠 Understand (Time-Aware AI):** A **Google ADK** agent on **Vertex AI Agent Engine** (**Gemini 2.5 Flash** + **Gemini TTS**) analyzes your session at the exact hour/day you froze, categorizes every tab, proposes tab groups, and estimates focus time & deadlines for your next steps.
3. **📋 Resume & Act (Live Dashboard):**
   - 🎙️ **Spoken & Written Briefing:** Natural-voice + text summary of what you did, the last tab worked on, what was left in the middle, and deadlines.
   - ✅ **Priority Checklist + 📅 Calendar Focus Blocks:** Top tasks with persistent checkboxes and AI duration estimates (`~30m`, `~45m`). Click **📅 Block time** to pick a working-hour slot and schedule a focus block in **Google Calendar** (instant `@google.com` Calendar booking + optional OAuth live free/busy check).
   - 📸 **Screen When You Froze:** Top-left visual snapshot (with full-screen lightbox) of the exact tab on screen at freeze time.
   - 🗂️ **3 Tab Stacks + Real Browser Actions:** **Active** (shown in full), **Parked** (collapsed), and **Safe to Close** (collapsed) — focus, close, or batch-reopen tabs in your *real* Chrome window.
   - 🧩 **Reviewable AI Tab Grouping:** Reads your existing Chrome tab groups and suggests color-coded groups for loose tabs. Review every proposed tab, remove any misfits with **✕**, and click **Proceed to Group** to organize your live Chrome window.
   - 🗓️ **Freeze Calendar & History:** Jump back to any past freeze by date and time via the header calendar picker or **Home** view.

> **Result:** Back in flow — with tabs organized and focus time booked — in **under 1 minute** instead of 30.

## 🏗️ Architecture

```mermaid
flowchart LR
    A["🧩 Chrome Extension (MV3)<br/>Freeze · Screenshot · Tab & Group Control"] -- "Tabs + Groups + Snapshot<br/>+ Workspace ID" --> B["☁️ Cloud Run (FastAPI)<br/>Dashboard UI + API + WebSocket"]
    B -- "Analyze session" --> C["🤖 Vertex AI Agent Engine<br/>Google ADK Agent"]
    C -- "Structured reasoning" --> D["✨ Gemini 2.5 Flash"]
    B -- "Voice recap" --> E["🔊 Gemini TTS"]
    B -- "Per-workspace history" --> G["🗄️ Cloud Storage<br/>Private Episode Store"]
    B -- "Live updates" --> F["🖥️ React Dashboard"]
    F -- "Close / Reopen / Group tabs" --> A
    F -- "Book focus block" --> H["📅 Google Calendar"]
```

## 🛠️ Tools & Tech We Used

| Layer | Tool | What it does for us |
|---|---|---|
| **Browser** | Chrome Extension (Manifest V3) | Captures tabs, tab groups & screen snapshot; closes, reopens, and groups real Chrome tabs |
| **Frontend** | React + Tailwind CSS (Google light theme) | Dashboard with snapshot viewer, freeze calendar, tab stacks, group reviewer & slot picker |
| **Backend / API** | Python FastAPI on **Cloud Run** | Serves UI, manages WebSocket updates, persists checklist/group/calendar state |
| **AI Agent** | **Google ADK** on **Vertex AI Agent Engine** | Time-aware context synthesis, tab triage, group proposals, and task duration estimation |
| **Models** | **Gemini 2.5 Flash** · **Gemini TTS** | Structured JSON reasoning & summaries · natural spoken audio briefing |
| **Storage & Privacy** | **Cloud Storage** + Private Workspace IDs | Per-browser isolated storage (`gs://...`), sensitive-token scrubbing before AI calls |
| **Calendar** | **Google Calendar** (Template + FreeBusy/Events API) | Working-hour slot finder and 1-click focus-block scheduling from checklist items |

## 🌟 Why It Matters
- **Eliminates context-switching tax:** Instant visual, spoken, and actionable recap of any work session.
- **Closes the loop from insight to action:** Doesn't just summarize — closes clutter tabs, groups loose tabs in Chrome, and books focus time on your calendar.
- **Private & zero-friction:** Works immediately in your real browser with isolated per-browser workspaces.
