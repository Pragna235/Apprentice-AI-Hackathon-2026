# Tools for Previously On... Google ADK Multi-Agent System (Concise Personal Assistant & 3-Stack Tab Triage)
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


def remove_tabs_from_episode(episode_id: str, tab_ids: list[str]) -> dict[str, Any]:
    """Removes closed tabs from a saved episode checkpoint."""
    episodes = _load_saved_checkpoints()
    remove_set = set(tab_ids or [])
    updated_ep = None
    for ep in episodes:
        if ep.get("id") == episode_id:
            ep["tabs"] = [t for t in ep.get("tabs", []) if t.get("id") not in remove_set]
            updated_ep = ep
            break
    _save_checkpoints(episodes)
    return {"success": True, "episode": updated_ep}


def save_episode_audio_cache(episode_id: str, audio_base64: str, mime_type: str = "audio/wav") -> None:
    """Caches synthesized TTS audio on the episode so subsequent plays are instantaneous."""
    episodes = _load_saved_checkpoints()
    for ep in episodes:
        if ep.get("id") == episode_id:
            ep["audioBase64"] = audio_base64
            ep["audioMimeType"] = mime_type
            break
    _save_checkpoints(episodes)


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
    """Highlights a specific tab or evidence card on the user's dashboard.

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
    """Updates the Plan of Action checklist or refines the follow-up message draft.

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
        "episodeTitle": {
            "type": "STRING",
            "description": "Short 4-to-6 word title for the actual project/task the user was working on.",
        },
        "assistantScript": {
            "type": "STRING",
            "description": "35-to-50 word Personal Assistant Monday-morning briefing speaking directly to the employee. NEVER mention 'clearing tabs', 'stacking tabs', or 'removing duplicates'. Instead state: (1) What project you were working on and the exact last tab you worked on before freezing, (2) Which specific tabs/docs/code were left unfinished in the middle, and (3) What needs to be done next and any hard deadlines or urgent blockers.",
        },
        "detectiveSummary": {
            "type": "OBJECT",
            "properties": {
                "whatYouWereDoing": {
                    "type": "STRING",
                    "description": "1 concise sentence (max 16 words): What you were working on and the exact last tab you touched.",
                },
                "whereYouGotStuck": {
                    "type": "STRING",
                    "description": "1 concise sentence (max 18 words): Specific tabs/docs/code left unfinished in the middle that still need work.",
                },
                "rootCause": {
                    "type": "STRING",
                    "description": "1 concise sentence (max 16 words): Any hard deadlines, urgent blockers, errors, or 1:1 follow-ups spotted across the tabs.",
                },
                "unsavedWorkDetected": {
                    "type": "STRING",
                    "description": "1 concise phrase (max 14 words) on any unsaved inputs, active edits, or open forms.",
                },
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
                "title": {"type": "STRING", "description": "Short 4-6 word title for the prepared solution or next step."},
                "type": {"type": "STRING"},
                "targetFile": {"type": "STRING"},
                "brokenSnippet": {"type": "STRING"},
                "fixedSnippet": {
                    "type": "STRING",
                    "description": "Concise ready-to-use code fix, formula, or draft completion (max 4 lines).",
                },
                "explanation": {
                    "type": "STRING",
                    "description": "1 short sentence (max 14 words).",
                },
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
        "triagedTabs": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "id": {"type": "STRING"},
                    "bucket": {
                        "type": "STRING",
                        "description": "Must be 'core' (Active Tabs - strictly max 5 tabs where the user left work in the middle!), 'parked' (Parked reference tabs), or 'noise' (Safe to close).",
                    },
                    "aiSummary": {
                        "type": "STRING",
                        "description": "Ultra-concise 1-line note (max 10 words) on where the user left off in this tab.",
                    },
                },
                "required": ["id", "bucket", "aiSummary"],
            },
        },
        "firstFiveMinutesChecklist": {
            "type": "ARRAY",
            "description": "3 to 4 concrete, high-priority 'Things To Be Done' checklist items (max 12 words each) naming the exact task/tab to finish and any deadline.",
            "items": {"type": "STRING"},
        },
        "blockerPing": {
            "type": "OBJECT",
            "properties": {
                "recipientName": {"type": "STRING"},
                "channel": {"type": "STRING"},
                "draftMessage": {
                    "type": "STRING",
                    "description": "1-2 short sentences max.",
                },
            },
            "required": ["recipientName", "channel", "draftMessage"],
        },
    },
    "required": [
        "episodeTitle",
        "assistantScript",
        "detectiveSummary",
        "proactiveFix",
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
    """Runs the 4-Agent ADK analysis on the user's real Chrome window tabs with strict conciseness."""
    sanitized, privacy_report = sanitize_workspace_snapshot(raw_payload)
    tabs = sanitized.get("tabs", [])
    sticky_notes = sanitized.get("stickyNotes", [])
    voice_transcript = sanitized.get("voiceTranscript", "")
    screenshot_data_url = sanitized.get("screenshotDataUrl", "")

    # Send compact tab representation to Gemini for fast, ultra-concise inference
    compact_tabs_for_prompt = [
        {
            "id": t.get("id") or f"tab-{i + 1}",
            "title": t.get("title", ""),
            "url": t.get("url", ""),
            "active": bool(t.get("active", False)),
            "lastAccessed": t.get("lastAccessed", ""),
            "headings": (t.get("headings") or [])[:3],
            "selectedText": (t.get("selectedText") or "")[:200],
            "unsavedDrafts": (t.get("unsavedDrafts") or [])[:2],
            "snippet": (t.get("visibleTextSnippet") or "")[:350],
        }
        for i, t in enumerate(tabs)
    ]

    prompt_context = {
        "windowId": sanitized.get("windowId", 1),
        "totalOpenTabs": len(tabs),
        "openTabsInCurrentWindow": compact_tabs_for_prompt,
        "stickyNotes": sticky_notes,
        "spokenVoiceTranscript": voice_transcript,
    }

    system_prompt = """You are an employee's sharp, executive Personal Assistant for 'Previously On...'.
Imagine the employee logged out on Friday with many tabs open and just logged in on Monday morning. They do not want to read through 35 tabs—they want to know:
1. What did I do and what was the exact LAST tab I worked on before freezing?
2. Which specific tabs/documents/code did I leave in the middle that still need work?
3. What is to be done next, and does anything have a hard deadline or urgent blocker?

STRICT RULES:
- NEVER talk about our app's implementation! NEVER say things like "I've cleared out old tabs and duplicates", "I've stacked your tabs", or "I've isolated your core work".
- In `assistantScript` (35-50 words max), speak directly to the employee about their actual work: name the last tab they worked on, the tasks left in the middle across their active tabs, what needs to be done first, and any deadlines/urgent blockers spotted.
- In `firstFiveMinutesChecklist`, list 3 to 4 concrete 'Things To Be Done' in priority order (mentioning deadlines/target tabs).
- Keep all fields ultra-concise (1 short sentence per field, 10-16 words max)."""

    parts: list[types.Part] = [
        types.Part.from_text(
            text=f"Analyze these {len(tabs)} real open tabs and return ultra-concise JSON:\n{json.dumps(prompt_context)}"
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
                temperature=0.2,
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

    enriched_tabs = []
    core_count = 0
    MAX_ACTIVE_TABS = 5

    for idx, t in enumerate(tabs):
        tab_id = t.get("id") or f"tab-{idx + 1}"
        url = t.get("url", "")
        title = t.get("title") or url or f"Tab #{idx + 1}"
        match = triaged_map.get(tab_id) or {}

        raw_bucket = match.get("bucket")
        if raw_bucket not in ("core", "parked", "noise"):
            raw_bucket = "core" if (t.get("active") or idx < 3) else ("parked" if idx < 8 else "noise")

        # Keep Active Tabs ('core') strictly concise (max 5 tabs; always keep active tab)
        if raw_bucket == "core":
            if core_count < MAX_ACTIVE_TABS or t.get("active"):
                core_count += 1
            else:
                raw_bucket = "parked"

        enriched_tabs.append({
            "id": tab_id,
            "chromeTabId": t.get("chromeTabId"),
            "chromeWindowId": t.get("chromeWindowId", sanitized.get("windowId", 1)),
            "tabIndex": t.get("tabIndex", idx + 1),
            "title": title,
            "url": url,
            "domain": t.get("domain") or _extract_domain(url),
            "favIconUrl": t.get("favIconUrl", ""),
            "active": bool(t.get("active", False)),
            "pinned": bool(t.get("pinned", False)),
            "audible": bool(t.get("audible", False)),
            "lastAccessed": t.get("lastAccessed", "Open"),
            "bucket": raw_bucket,
            "aiSummary": match.get(
                "aiSummary",
                (t.get("headings") or [""])[0][:70] or f"Open at {_extract_domain(url)}",
            ),
            "headings": t.get("headings", []),
            "selectedText": t.get("selectedText", ""),
            "unsavedDrafts": t.get("unsavedDrafts", []),
            "visibleTextSnippet": t.get("visibleTextSnippet", ""),
            "scrollPercentage": t.get("scrollPercentage", 0),
        })

    # Ensure at least 1 tab is in Active Tabs ('core')
    if enriched_tabs and not any(t["bucket"] == "core" for t in enriched_tabs):
        enriched_tabs[0]["bucket"] = "core"

    existing = _load_saved_checkpoints()
    ep_num = len(existing) + 1
    timestamp_label = raw_payload.get("capturedAtClient") or datetime.now().strftime("%b %d, %I:%M %p")
    new_id = f"ep-window-{datetime.now().strftime('%H%M%S')}"

    active_tab = next((t for t in enriched_tabs if t.get("active")), enriched_tabs[0] if enriched_tabs else None)
    active_tab_title = active_tab["title"] if active_tab else "Browser Window"
    core_tabs_titles = [t["title"][:35] for t in enriched_tabs if t["bucket"] == "core" and t != active_tab][:2]
    other_active_str = ", ".join(core_tabs_titles) if core_tabs_titles else "your open documents"

    assistant_script = (ai_result or {}).get("assistantScript") or (
        f"You last worked on '{active_tab_title}', leaving work in progress across {other_active_str}. "
        f"Your top priority right now is to finish the open edits in '{active_tab_title}' and complete the checklist items below before your upcoming deadline."
    )

    episode = {
        "id": new_id,
        "episodeNumber": f"S01 • E{ep_num:02d}",
        "episodeTitle": (ai_result or {}).get("episodeTitle") or f"{active_tab_title[:45]}",
        "capturedAt": timestamp_label,
        "captureMode": f"Window #{sanitized.get('windowId', 1)} • {len(enriched_tabs)} Tabs",
        "windowId": sanitized.get("windowId", 1),
        "assistantScript": assistant_script,
        "scripts": {
            "assistant": assistant_script,
        },
        "detectiveSummary": (ai_result or {}).get(
            "detectiveSummary",
            {
                "whatYouWereDoing": f"Last worked on '{active_tab_title[:48]}'.",
                "whereYouGotStuck": f"Left work in progress across '{active_tab_title[:35]}' and {other_active_str}.",
                "rootCause": sticky_notes[0]["text"] if sticky_notes else "Complete open edits and review time-sensitive action items.",
                "unsavedWorkDetected": f"Active session paused on '{active_tab_title[:40]}'.",
            },
        ),
        "proactiveFix": (ai_result or {}).get(
            "proactiveFix",
            {
                "title": f"Next Step for {active_tab_title[:28]}",
                "type": "Prepared Output",
                "targetFile": active_tab_title[:40],
                "brokenSnippet": "",
                "fixedSnippet": f"Resume directly on '{active_tab_title}' and complete the open section.",
                "explanation": "Based on where you left off in your last active tab.",
            },
        ),
        "tabs": enriched_tabs,
        "stickyNotes": [
            {
                "id": n.get("id", f"sn-{idx + 1}"),
                "timestampSec": n.get("timestampSec", (idx + 1) * 3),
                "text": n.get("text", ""),
                "color": "blue",
            }
            for idx, n in enumerate(sticky_notes)
        ],
        "firstFiveMinutesChecklist": (ai_result or {}).get(
            "firstFiveMinutesChecklist",
            [
                f"Pick up where you left off on '{active_tab_title[:40]}'.",
                f"Complete unfinished work in {other_active_str}.",
                "Send follow-up update on pending blockers or deadlines.",
            ],
        )[:4],
        "blockerPing": (ai_result or {}).get(
            "blockerPing",
            {
                "recipientName": "Teammate",
                "channel": "Chat",
                "draftMessage": f"Quick update on {active_tab_title[:35]} — picking this back up now.",
            },
        ),
        "screenshotDataUrl": screenshot_data_url,
        "privacyReport": privacy_report,
    }

    existing.insert(0, episode)
    _save_checkpoints(existing)
    return episode
