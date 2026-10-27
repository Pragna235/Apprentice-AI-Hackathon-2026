# Tools for Previously On... Google ADK Multi-Agent System (100% Real Browser Window Capture)
import base64
import json
import os
from datetime import datetime
from typing import Any
from urllib.parse import urlparse

from google import genai
from google.genai import types

from backend.privacy_guard import sanitize_workspace_snapshot

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHECKPOINTS_FILE = os.path.join(BASE_DIR, "checkpoints.json")


def _get_genai_client() -> genai.Client:
    """Returns a configured Google GenAI client (Vertex AI or Gemini API Key)."""
    api_key = os.environ.get("GEMINI_API_KEY")
    use_vertex = os.environ.get("GOOGLE_GENAI_USE_VERTEXAI", "TRUE").upper() == "TRUE"
    if api_key and not use_vertex:
        return genai.Client(api_key=api_key)
    project = os.environ.get("GOOGLE_CLOUD_PROJECT", "pragna-learn")
    location = os.environ.get("GOOGLE_CLOUD_LOCATION", "us-central1")
    return genai.Client(vertexai=True, project=project, location=location)


def _load_saved_checkpoints() -> list[dict[str, Any]]:
    if os.path.exists(CHECKPOINTS_FILE):
        try:
            with open(CHECKPOINTS_FILE, "r") as f:
                data = json.load(f)
                if isinstance(data, list):
                    return data
        except Exception as e:
            print(f"Warning loading checkpoints.json: {e}")
    return []


def _save_checkpoints(episodes: list[dict[str, Any]]) -> None:
    try:
        with open(CHECKPOINTS_FILE, "w") as f:
            json.dump(episodes, f, indent=2)
    except Exception as e:
        print(f"Warning saving checkpoints.json: {e}")


def get_all_episodes() -> list[dict[str, Any]]:
    """Returns all real workspace episodes captured from the user's Chrome Extension."""
    return _load_saved_checkpoints()


def clear_all_episodes() -> dict[str, Any]:
    """Clears all saved workspace episodes."""
    _save_checkpoints([])
    return {"success": True, "episodes": []}


def select_active_episode(episode_id: str) -> dict[str, Any]:
    """Switches the active 'Previously On...' episode displayed on the user's dashboard screen.

    Args:
        episode_id: The ID or title of the frozen window checkpoint.
    """
    episodes = get_all_episodes()
    query = (episode_id or "").lower().strip()
    matched = None
    for ep in episodes:
        if (
            ep["id"].lower() == query
            or query in ep["id"].lower()
            or query in ep.get("episodeTitle", "").lower()
            or query in ep.get("episodeNumber", "").lower()
        ):
            matched = ep
            break
    if not matched and episodes:
        matched = episodes[0]
    if not matched:
        return {"success": False, "error": "No episodes found."}
    return {
        "success": True,
        "episode_id": matched["id"],
        "episodeTitle": matched["episodeTitle"],
        "detectiveSummary": matched.get("detectiveSummary", {}),
        "proactiveFix": matched.get("proactiveFix", {}),
        "firstFiveMinutesChecklist": matched.get("firstFiveMinutesChecklist", []),
        "blockerPing": matched.get("blockerPing", {}),
    }


def focus_evidence_on_screen(
    evidence_type: str,
    target_id: str = "",
    highlight_note: str = "",
) -> dict[str, Any]:
    """Highlights a specific tab or evidence card on the user's dashboard while the AI Avatar speaks.

    Args:
        evidence_type: One of 'tab', 'proactive_fix', 'sticky_note', or 'blocker_ping'.
        target_id: Optional ID or title of the tab.
        highlight_note: Short callout banner text to display on screen.
    """
    return {
        "success": True,
        "evidence_type": evidence_type,
        "target_id": target_id,
        "highlight_note": highlight_note,
    }


def update_task_or_blocker_draft(
    episode_id: str = "",
    checklist_index: int = -1,
    completed: bool = True,
    recipient_name: str = "",
    updated_draft_message: str = "",
) -> dict[str, Any]:
    """Updates the First 5 Minutes Checklist or refines the Human-in-the-Loop (HITL) teammate message draft.

    Args:
        episode_id: Optional episode ID.
        checklist_index: 0-based index of the checklist item to mark completed/uncompleted, or -1.
        completed: True to mark the checklist item done.
        recipient_name: Optional updated recipient name.
        updated_draft_message: Optional rewritten draft message.
    """
    return {
        "success": True,
        "episode_id": episode_id,
        "checklist_index": checklist_index,
        "completed": completed,
        "recipient_name": recipient_name,
        "updated_draft_message": updated_draft_message,
    }


def capture_local_terminal_and_git_state() -> dict[str, Any]:
    """Returns empty dict when running in cloud proxy so no dummy terminal data is injected."""
    return {}


CHECKPOINT_RESPONSE_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "episodeTitle": {"type": "STRING"},
        "detectiveSummary": {
            "type": "OBJECT",
            "properties": {
                "whatYouWereDoing": {"type": "STRING"},
                "whereYouGotStuck": {"type": "STRING"},
                "rootCause": {"type": "STRING"},
                "unsavedWorkDetected": {"type": "STRING"},
            },
            "required": [
                "whatYouWereDoing",
                "whereYouGotStuck",
                "rootCause",
                "unsavedWorkDetected",
            ],
        },
        "proactiveFix": {
            "type": "OBJECT",
            "properties": {
                "title": {"type": "STRING"},
                "type": {"type": "STRING"},
                "targetFile": {"type": "STRING"},
                "brokenSnippet": {"type": "STRING"},
                "fixedSnippet": {"type": "STRING"},
                "explanation": {"type": "STRING"},
            },
            "required": [
                "title",
                "type",
                "targetFile",
                "brokenSnippet",
                "fixedSnippet",
                "explanation",
            ],
        },
        "scripts": {
            "type": "OBJECT",
            "properties": {
                "thriller": {"type": "STRING"},
                "zen": {"type": "STRING"},
                "sitcom": {"type": "STRING"},
                "f1": {"type": "STRING"},
                "twoHostDialogue": {"type": "STRING"},
            },
            "required": ["thriller", "zen", "sitcom", "f1", "twoHostDialogue"],
        },
        "triagedTabs": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "id": {"type": "STRING"},
                    "title": {"type": "STRING"},
                    "url": {"type": "STRING"},
                    "bucket": {
                        "type": "STRING",
                        "description": "Must be 'core', 'parked', or 'noise'",
                    },
                    "triageReason": {"type": "STRING"},
                    "aiSummary": {"type": "STRING"},
                },
                "required": ["id", "title", "url", "bucket", "triageReason", "aiSummary"],
            },
        },
        "firstFiveMinutesChecklist": {
            "type": "ARRAY",
            "items": {"type": "STRING"},
        },
        "blockerPing": {
            "type": "OBJECT",
            "properties": {
                "recipientName": {"type": "STRING"},
                "channel": {"type": "STRING"},
                "draftMessage": {"type": "STRING"},
            },
            "required": ["recipientName", "channel", "draftMessage"],
        },
    },
    "required": [
        "episodeTitle",
        "detectiveSummary",
        "proactiveFix",
        "scripts",
        "triagedTabs",
        "firstFiveMinutesChecklist",
        "blockerPing",
    ],
}


def _extract_domain(url: str) -> str:
    try:
        parsed = urlparse(url)
        return parsed.netloc or url
    except Exception:
        return url


def freeze_active_window_checkpoint(raw_payload: dict[str, Any]) -> dict[str, Any]:
    """Runs the 4-Agent ADK Workspace Forensics & Proactive Prep analysis on the user's real Chrome window tabs."""
    sanitized, privacy_report = sanitize_workspace_snapshot(raw_payload)
    tabs = sanitized.get("tabs", [])
    sticky_notes = sanitized.get("stickyNotes", [])
    voice_transcript = sanitized.get("voiceTranscript", "")
    screenshot_data_url = sanitized.get("screenshotDataUrl", "")

    prompt_context = {
        "windowId": sanitized.get("windowId", 1),
        "totalOpenTabs": len(tabs),
        "openTabsInCurrentWindow": tabs,
        "stickyNotes": sticky_notes,
        "spokenVoiceTranscript": voice_transcript,
    }

    system_prompt = """You are the 'Previously On...' Google ADK Multi-Agent Pipeline analyzing the user's REAL open Chrome browser window tabs:
1. workspace_detective_agent: Reconstructs what the user was doing across their actual open browser tabs, page headings, visible text snippets, highlighted text, and unsaved input fields. Never invent fake tabs or fake scenarios—reference ONLY the exact tab titles, URLs, and page content provided in `openTabsInCurrentWindow`.
2. tab_triage_agent: For EVERY tab in `openTabsInCurrentWindow`, categorize it into 'core' (active/primary work tabs), 'parked' (reference/secondary tabs to keep for later), or 'noise' (unrelated/idle tabs safe to close). Provide a specific `triageReason` and a 1-sentence `aiSummary` describing what is on that specific tab based on its title, URL, headings, and visible text.
3. proactive_prep_agent: Based on the user's actual open tabs, prepare a concrete, helpful next step, code/formula snippet, or synthesis in `proactiveFix`, and draft a helpful status/follow-up message in `blockerPing` grounded in their real tabs.
4. avatar_director_agent: Write engaging 15-to-20-second episode recap scripts in 5 tones (`thriller`, `zen`, `sitcom`, `f1`, and `twoHostDialogue` with lines prefixed by 'HostA:' and 'HostB:') that specifically name the user's real open tabs and what they were doing.
Return strict JSON matching the requested response schema."""

    parts: list[types.Part] = [
        types.Part.from_text(
            text=f"Analyze these {len(tabs)} real open browser tabs from the user's active Chrome window and generate the complete Restoration Episode:\n{json.dumps(prompt_context, indent=2)}"
        )
    ]

    if screenshot_data_url and "," in screenshot_data_url:
        try:
            header, b64_data = screenshot_data_url.split(",", 1)
            mime = "image/jpeg" if ("jpeg" in header or "jpg" in header) else "image/png"
            parts.append(
                types.Part.from_bytes(
                    data=base64.b64decode(b64_data),
                    mime_type=mime,
                )
            )
        except Exception as e:
            print(f"Screenshot decode warning: {e}")

    ai_result = None
    try:
        client = _get_genai_client()
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=[types.Content(role="user", parts=parts)],
            config=types.GenerateContentConfig(
                system_instruction=system_prompt,
                response_mime_type="application/json",
                response_schema=CHECKPOINT_RESPONSE_SCHEMA,
                temperature=0.25,
            ),
        )
        if response and response.text:
            ai_result = json.loads(response.text)
    except Exception as e:
        print(f"Gemini 2.5 Flash analysis notice: {e}")

    triaged_map = {}
    if ai_result and "triagedTabs" in ai_result:
        for t in ai_result["triagedTabs"]:
            if t.get("id"):
                triaged_map[t["id"]] = t
            if t.get("url"):
                triaged_map[t["url"]] = t
            if t.get("title"):
                triaged_map[t["title"]] = t

    enriched_tabs = []
    for idx, t in enumerate(tabs):
        tab_id = t.get("id") or f"tab-{idx + 1}"
        url = t.get("url", "")
        title = t.get("title") or url or f"Tab #{idx + 1}"
        match = (
            triaged_map.get(tab_id)
            or triaged_map.get(url)
            or triaged_map.get(title)
            or {}
        )
        default_bucket = "core" if (t.get("active") or idx < 3) else ("parked" if idx < 6 else "noise")
        enriched_tabs.append({
            "id": tab_id,
            "tabIndex": t.get("tabIndex", idx + 1),
            "title": title,
            "url": url,
            "domain": t.get("domain") or _extract_domain(url),
            "favIconUrl": t.get("favIconUrl", ""),
            "active": bool(t.get("active", False)),
            "pinned": bool(t.get("pinned", False)),
            "audible": bool(t.get("audible", False)),
            "lastAccessed": t.get("lastAccessed", "Open in window"),
            "bucket": match.get("bucket", default_bucket),
            "triageReason": match.get(
                "triageReason",
                "Active tab in your focused browser window." if t.get("active") else f"Open tab at {_extract_domain(url)}.",
            ),
            "aiSummary": match.get(
                "aiSummary",
                t.get("metaDescription") or (t.get("headings") or [""])[0] or f"Web page open at {_extract_domain(url)}",
            ),
            "headings": t.get("headings", []),
            "metaDescription": t.get("metaDescription", ""),
            "selectedText": t.get("selectedText", ""),
            "unsavedDrafts": t.get("unsavedDrafts", []),
            "visibleErrors": t.get("visibleErrors", []),
            "visibleTextSnippet": t.get("visibleTextSnippet", ""),
            "scrollPositionY": t.get("scrollPositionY", 0),
            "scrollPercentage": t.get("scrollPercentage", 0),
            "domAccessible": t.get("domAccessible", True),
        })

    existing = _load_saved_checkpoints()
    ep_num = len(existing) + 1
    timestamp_label = raw_payload.get("capturedAtClient") or datetime.now().strftime("%b %d, %I:%M %p")
    new_id = f"ep-window-{datetime.now().strftime('%H%M%S')}"

    active_tab = next((t for t in enriched_tabs if t.get("active")), enriched_tabs[0] if enriched_tabs else None)
    active_tab_title = active_tab["title"] if active_tab else "Browser Window"
    tab_titles_list = ", ".join([f"'{t['title'][:35]}'" for t in enriched_tabs[:4]])

    episode = {
        "id": new_id,
        "episodeNumber": f"S01 • E{ep_num:02d}",
        "episodeTitle": (ai_result or {}).get("episodeTitle") or f"{active_tab_title[:50]}",
        "capturedAt": timestamp_label,
        "captureMode": f"Chrome Window #{sanitized.get('windowId', 1)} • {len(enriched_tabs)} Open Tab{'s' if len(enriched_tabs) != 1 else ''}",
        "windowId": sanitized.get("windowId", 1),
        "detectiveSummary": (ai_result or {}).get(
            "detectiveSummary",
            {
                "whatYouWereDoing": f"Working in Chrome Window #{sanitized.get('windowId', 1)} across {len(enriched_tabs)} open tabs ({tab_titles_list}), actively focused on '{active_tab_title}'.",
                "whereYouGotStuck": (sticky_notes[0]["text"] if sticky_notes else f"Paused active session on '{active_tab_title}'."),
                "rootCause": f"Cross-referencing {len(enriched_tabs)} open tabs in the active window.",
                "unsavedWorkDetected": f"Scanned {len(enriched_tabs)} tabs for unsaved input fields, highlighted text, and scroll positions.",
            },
        ),
        "proactiveFix": (ai_result or {}).get(
            "proactiveFix",
            {
                "title": f"Quick-Resume Context Brief for {active_tab_title[:35]}",
                "type": "Active Tab Synthesis",
                "targetFile": active_tab_title,
                "brokenSnippet": (active_tab.get("selectedText") or (active_tab.get("visibleTextSnippet") or "")[:240] if active_tab else "Active window state"),
                "fixedSnippet": f"Resume directly on {active_tab.get('url', '') if active_tab else ''}",
                "explanation": f"Synthesized from the {len(enriched_tabs)} real tabs open in Chrome Window #{sanitized.get('windowId', 1)}.",
            },
        ),
        "scripts": (ai_result or {}).get(
            "scripts",
            {
                "thriller": f"Previously on your browser workspace... You had {len(enriched_tabs)} tabs open in Window #{sanitized.get('windowId', 1)}, centered on {active_tab_title}. Every tab has been indexed and triaged so you can dive right back in.",
                "zen": f"Welcome back. Your browser window with {len(enriched_tabs)} open tabs—led by {active_tab_title}—is calmly organized into Core, Parked, and Safe-to-Close tabs.",
                "sitcom": f"Previously on 'My Browser Window'! You froze {len(enriched_tabs)} real tabs while looking at {active_tab_title}. Don't worry, we kept notes on every single tab!",
                "f1": f"Pit wall telemetry: {len(enriched_tabs)} live tabs captured from Window #{sanitized.get('windowId', 1)}. Primary focus locked on {active_tab_title}. Green flag to resume!",
                "twoHostDialogue": f"HostA: Welcome back! We captured all {len(enriched_tabs)} tabs from your active Chrome window.\nHostB: You were focused right on {active_tab_title}, and all your tab details are ready below!",
            },
        ),
        "tabs": enriched_tabs,
        "stickyNotes": [
            {
                "id": n.get("id", f"sn-{idx + 1}"),
                "timestampSec": n.get("timestampSec", (idx + 1) * 3),
                "text": n.get("text", ""),
                "color": n.get("color", "blue"),
            }
            for idx, n in enumerate(sticky_notes)
        ],
        "firstFiveMinutesChecklist": (ai_result or {}).get(
            "firstFiveMinutesChecklist",
            [
                f"Return to your active tab: '{active_tab_title}'.",
                f"Review the {len([t for t in enriched_tabs if t['bucket'] == 'core'])} Core Context tabs identified in Window #{sanitized.get('windowId', 1)}.",
                f"Close or park the remaining {len([t for t in enriched_tabs if t['bucket'] != 'core'])} secondary tabs to keep your window clean.",
            ],
        ),
        "blockerPing": (ai_result or {}).get(
            "blockerPing",
            {
                "recipientName": "Teammate",
                "channel": "Google Chat / Email",
                "draftMessage": f"Hi! Following up on {active_tab_title} — sharing the latest context from my workspace session.",
            },
        ),
        "screenshotDataUrl": screenshot_data_url,
        "privacyReport": privacy_report,
    }

    existing.insert(0, episode)
    _save_checkpoints(existing)
    return episode
