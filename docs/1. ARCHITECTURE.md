# Previously On… — End-to-End Architecture, Tools & UI Blueprint

> [!IMPORTANT]
> **Selected Architecture (Option 1 — Production GCP Pattern):**
> - **Agent Runtime:** **Google ADK (`google-adk`)** Multi-Agent System deployed on **Vertex AI Agent Engine**.
> - **Web & API Tier:** **React + TypeScript + Tailwind Frontend** and **FastAPI Backend Proxy** containerized and deployed on **Google Cloud Run**.
> - **Media & State Persistence:** **Google Cloud Storage (`gs://`)** for `.webm` screen recordings and `.wav` synthesized voice recaps + **Firestore / SQLite JSON Store** for checkpoints, timestamped sticky notes, and open tab metadata.
> - **Capture Companion:** **Chrome Extension (Manifest V3)** + **Always-On-Top Picture-in-Picture (PiP) Floating Bar** for 1-click capture and live sticky notes over any tab.

---

## 1. Complete End-to-End Flow Diagram

```mermaid
sequenceDiagram
    autonumber
    actor User as Employee (Friday 5 PM / Mid-Day)
    participant Ext as Chrome Extension / Floating PiP Bar
    participant UI as React Web App (Cloud Run)
    participant API as FastAPI Backend Proxy (Cloud Run)
    participant GCS as Cloud Storage Bucket (gs://)
    participant ADK as Vertex AI Agent Engine (Google ADK)
    participant Gemini as Vertex AI Gemini 2.5 Flash & TTS

    rect rgb(30, 41, 59)
    Note over User,Ext: PHASE A: "FREEZE MY BRAIN" (Capture Moment)
    User->>Ext: Clicks "Freeze My Brain" on active workspace
    Ext->>Ext: Starts Screen + Mic Recording (MediaRecorder .webm)
    Ext->>Ext: Auto-captures open browser tabs (Titles + URLs)
    loop While rambling & switching tabs
        User->>Ext: Drops timestamped Sticky Notes (e.g., "@00:07 Fix Col D formula")
    end
    User->>Ext: Clicks "Stop & Freeze Context"
    Ext->>API: POST /api/checkpoints (Video .webm + Sticky Notes + Open Tabs)
    end

    rect rgb(15, 23, 42)
    Note over API,Gemini: PHASE B: CLOUD STORAGE & VERTEX AI AGENT ENGINE PROCESSING
    API->>GCS: Uploads raw .webm recording -> returns gs://bucket/clip.webm
    API->>ADK: Invokes Remote ADK Root Agent (gs:// URI + Sticky Notes + Tabs)
    ADK->>Gemini: 1. MultimodalCaptureAgent analyzes gs:// video + voice + notes
    Gemini-->>ADK: Returns structured Keyframes (timestamps), Checklist & Blocker Ping
    ADK->>Gemini: 2. AvatarDirectorAgent generates Persona Scripts + calls Gemini TTS
    Gemini-->>ADK: Returns expressive Audio (.wav) for selected Persona / 2-Host Show
    ADK-->>API: Returns full Episode JSON + Audio payload
    API->>GCS: Saves synthesized .wav audio & extracted keyframe PNGs
    end

    rect rgb(23, 37, 84)
    Note over User,Gemini: PHASE C: "PREVIOUSLY ON..." (Monday Morning Restoration)
    User->>UI: Opens "Previously On..." Dashboard on Monday morning
    UI->>API: GET /api/checkpoints/latest
    User->>UI: Selects AI Avatar Persona (Netflix Thriller / Zen / Sitcom / 2-Host)
    UI->>UI: Plays AI Avatar Voice Recap + Auto-Highlights Keyframes & Sticky Notes
    User->>UI: Asks follow-up in "Ask Friday-Me" Q&A ("Why was Tab 3 open?")
    UI->>API: POST /api/checkpoints/{id}/ask
    API->>ADK: 3. PastSelfQAAgent answers grounded in checkpoint memory
    ADK-->>UI: Live Avatar response + updated HITL Blocker Ping draft
    end
```

---

## 2. Google Cloud (GCP) & Google AI Products Stack

| Layer | Google Product / Tool | Exact Role in *Previously On…* |
| :--- | :--- | :--- |
| **Agent Orchestration** | **Google ADK (`google-adk`)** | Orchestrates our 3 specialized sub-agents (`MultimodalCaptureAgent`, `AvatarDirectorAgent`, `PastSelfQAAgent`) and custom Python tools. |
| **Managed Agent Runtime** | **Vertex AI Agent Engine** (`ReasoningEngine`) | Hosts and runs the deployed Google ADK multi-agent system in production with session state and Cloud Trace observability. |
| **Multimodal Reasoning** | **Vertex AI — `gemini-2.5-flash`** | Reads the `gs://` `.webm` screen recording + spoken audio + sticky notes + tab list in a single multimodal pass and outputs strict JSON matching `checkpointSchema`. |
| **Expressive Avatar Voices** | **Gemini Speech Generation — `gemini-2.5-flash-preview-tts`** | Synthesizes natural studio voices using `prebuiltVoiceConfig` (*Charon*, *Aoede*, *Puck*) and 2-Host Morning Show banter using `multiSpeakerVoiceConfig` (*Puck* + *Kore*). |
| **App & Proxy Hosting** | **Google Cloud Run** | Hosts the containerized **React Frontend** + **FastAPI Backend Proxy** over HTTPS. |
| **Media Blob Storage** | **Google Cloud Storage (`gs://`)** | Persists uploaded `.webm` screen recordings and synthesized `.wav` audio files so Vertex AI Gemini can read `gs://` URIs directly without RPC payload bottlenecks. |
| **Container Build** | **Cloud Build & Artifact Registry** | Builds the Docker image for the Cloud Run service (`gcloud run deploy --source .`). |
| **Creative Audio/Visual Assets** | **MusicFX & ImageFX (Whisk)** | Generates the 5-second "Previously On…" TV synth intro sting and custom avatar/episode badges. |

---

## 3. Google ADK Multi-Agent System & Tools (`adk_agents/`)

Our Vertex AI Agent Engine deployment consists of a **Root Coordinator Agent** (`previously_on_coordinator`) and **3 Specialized Sub-Agents** equipped with custom ADK tools:

```mermaid
flowchart TD
    Root["previously_on_coordinator\n(ADK Root Agent on Vertex AI Agent Engine)"]
    
    Root --> Sub1["1. multimodal_capture_agent\n(Model: gemini-2.5-flash)"]
    Root --> Sub2["2. avatar_director_agent\n(Model: gemini-2.5-flash + TTS)"]
    Root --> Sub3["3. past_self_qa_agent\n(Model: gemini-2.5-flash)"]

    Sub1 --> T1["Tool: analyze_screen_checkpoint()\nReads gs:// video + sticky notes + open tabs\nExtracts exact timestamps, visual highlights, 3 micro-tasks & blocker ping"]
    Sub2 --> T2["Tool: generate_persona_scripts()\nWrites Thriller, Sitcom, Zen, Hype & 2-Host scripts"]
    Sub2 --> T3["Tool: synthesize_avatar_voice()\nCalls gemini-2.5-flash-preview-tts (Single & Multi-Speaker)"]
    Sub3 --> T4["Tool: query_checkpoint_memory()\nSearches past video keyframes, sticky notes & open URLs"]
    Sub3 --> T5["Tool: refine_blocker_ping()\nUpdates the HITL draft message for teammates"]
```

---

## 4. Chrome Extension + Floating Recorder (`extension/`)

How the user captures context without breaking flow:

1. **1-Click "Freeze My Brain" Trigger:**
   - Click the **Previously On… Chrome Extension** icon in the toolbar (or click **Freeze My Brain** inside the Web App).
   - Automatically snapshots the **Title & URL of all currently open tabs** in the window (`chrome.tabs.query`) so you don't even have to click through every tab if you're in a rush.
2. **Always-On-Top Floating Control Pill (Picture-in-Picture / Content Overlay):**
   - While screen + voice recording is active, a sleek floating widget stays pinned in the corner:
     - 🔴 **Live Recording Timer & Mic Waveform** (stop anytime—whether 15 seconds or 60 seconds).
     - 📝 **Quick Sticky Note Input:** Type a note (e.g., *"Wait for Vikram's Enterprise pricing reply"*) and press `Enter`. It attaches that sticky note to the **exact second** (`00:08`) of your recording!
     - ⏹️ **"Stop & Freeze" Button:** Immediately uploads the clip, sticky notes, and open tabs to the Cloud Run Backend Proxy.

---

## 5. How the Frontend Looks & Works (`frontend/`)

The React + Tailwind UI is designed like a **modern streaming platform meets a sleek developer command center** (Dark Cinema theme with neon accents):

### View 1: Top Safety Banner & Mode Bar
* **Compliance Guardrail Banner:** Always-visible badge confirming *"100% Synthetic Demo Mode — Do Not Capture Confidential/Internal Data"*, plus a dropdown to switch instantly between **Live Recorded Checkpoints** and the **3 Pre-Loaded Synthetic Scenarios** (*QuickCart Pricing Sheet*, *NovaPay Checkout API*, *FinPulse UX Flow*).

### View 2: "Freeze My Brain" Studio (Capture & Live Sticky Notes)
* **Big Glowing "Freeze My Brain" Button** + **Launch Floating PiP Recorder**.
* **Live Preview Canvas** showing your screen stream, real-time microphone audio bars, **Live Sticky Note Board** (add yellow/pink/cyan sticky notes stamped to the current second), and **Captured Open Tabs list**.
* **Fallback Uploader** to upload any existing `.webm`/`.mp4` or screenshots + voice note.

### View 3: "Roll the Recap" — The Monday Morning AI Avatar Dashboard
Split into an interactive 4-panel layout:

1. **Hero Stage: Interactive AI Avatar & Tone Switcher (Top Left)**
   - **Animated AI Avatar** with live audio waveform rings, reactive lip/expression animation, and subtitles as it speaks to you.
   - **Persona / Tone Selector Pills:**
     - 🎬 **Netflix Thriller Narrator** (*Charon* voice — dramatic *"Previously, on Friday at 5:14 PM..."*)
     - 🎙️ **2-Host Morning Show** (*Puck & Kore* multi-speaker banter)
     - 🧘 **Calm Zen Coach** (*Aoede* voice — stress-free step-by-step restoration)
     - ⚡ **F1 Pit Wall / Hype Bestie** (*Puck* voice — high-energy rapid briefing)
2. **Synchronized Visual Crime-Board & Sticky Notes (Top Right)**
   - As the AI Avatar speaks about timestamp `00:04` or `00:11`, the corresponding **extracted `<canvas>` HD Screenshot Card** and your **Sticky Note** automatically glow and zoom into focus!
   - Clicking any screenshot or sticky note jumps the video player to that exact second, and shows a **1-Click "Restore Saved Tabs"** button.
3. **First 5 Minutes Ignition Checklist + HITL Blocker Ping Editor (Bottom Left)**
   - **3 Interactive Micro-Tasks** with satisfying progress completion bars.
   - **Human-in-the-Loop (HITL) Teammate Ping Box:** Editable chat draft (e.g., to *Vikram*) with tone adjustment buttons and a **"Approve & Copy to Chat / Slack"** button.
4. **"Ask Friday-Me" Interactive Q&A Chat (Bottom Right)**
   - Powered by the `PastSelfQAAgent` on Vertex AI Agent Engine. Ask questions like *"Wait, what formula was breaking in Column D?"* or *"Rewrite the ping to Vikram to be more urgent"* and get instant answers grounded in your Friday recording.

---

## 6. Repository Directory Structure

```text
Apprentice-AI-Hackathon-2026/
├── adk_agents/                  # Deployed to Vertex AI Agent Engine
│   ├── __init__.py
│   ├── agent.py                 # root_agent + 3 sub-agents (Google ADK)
│   ├── schemas.py               # Strict checkpointSchema (Pydantic / GenAI Type)
│   ├── tools.py                 # Multimodal analysis, Gemini TTS & Memory tools
│   └── deploy_agent_engine.py   # Script to deploy root_agent to Vertex AI Agent Engine
├── backend/                     # FastAPI Proxy (Deployed to Cloud Run)
│   ├── main.py                  # REST API (/api/checkpoints, /api/tts, /api/ask)
│   ├── storage.py               # GCS (gs://) upload + local storage fallback
│   ├── agent_client.py          # Calls remote Vertex AI Agent Engine (or local Runner)
│   └── seed_episodes.py         # Pre-loaded 3 synthetic scenarios for instant demo
├── frontend/                    # React + TypeScript + Tailwind UI
│   ├── src/
│   │   ├── components/
│   │   │   ├── FreezeBrainRecorder.tsx   # Screen+Mic capture, PiP & Sticky Notes
│   │   │   ├── AvatarRecapStage.tsx      # Animated AI Avatar + Persona Audio Player
│   │   │   ├── VisualCrimeBoard.tsx      # <canvas> Keyframe Extractor + Sticky Notes
│   │   │   ├── ActionAndHitlPanel.tsx    # First 5 Mins Checklist + HITL Ping Editor
│   │   │   └── AskPastSelfChat.tsx       # Interactive Q&A with PastSelfQAAgent
│   │   └── App.tsx
├── extension/                   # Chrome Extension (Manifest V3)
│   ├── manifest.json
│   ├── popup.html & popup.js    # 1-Click Freeze + Open Tab Capture + Sticky Notes
│   └── content.js               # Floating on-page sticky note & recording indicator
├── Dockerfile                   # Multi-stage build (React static + FastAPI) for Cloud Run
└── deploy_cloud_run.sh          # 1-command deploy to Google Cloud Run
```
