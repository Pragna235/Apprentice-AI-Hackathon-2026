# Tools for Previously On... Google ADK Multi-Agent System (Concise Personal Assistant & 3-Stack Tab Triage)
import base64
import contextvars
import json
import os
import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlparse

from google import genai
from google.genai import types

from backend.privacy_guard import sanitize_workspace_snapshot

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Per-user scoping: the Cloud Run proxy sets this from the IAP-authenticated email on every request,
# so each employee only ever reads and writes their own captured windows.
DEFAULT_USER = "local-dev"
current_user_email: contextvars.ContextVar[str] = contextvars.ContextVar(
    "current_user_email", default=DEFAULT_USER
)

# When set (on Cloud Run), checkpoints persist in Cloud Storage instead of the container's ephemeral disk.
CHECKPOINTS_BUCKET = os.environ.get("CHECKPOINTS_BUCKET", "").strip()
_gcs_bucket = None


def _user_key() -> str:
    email = (current_user_email.get() or DEFAULT_USER).strip().lower()
    return re.sub(r"[^a-z0-9@._-]", "_", email) or DEFAULT_USER


def _get_gcs_bucket():
    global _gcs_bucket
    if _gcs_bucket is None:
        from google.cloud import storage  # pylint: disable=g-import-not-at-top

        _gcs_bucket = storage.Client().bucket(CHECKPOINTS_BUCKET)
    return _gcs_bucket


def _get_genai_client() -> genai.Client:
    """Returns a configured Google GenAI client (Vertex AI or Gemini API Key)."""
    api_key = os.environ.get("GEMINI_API_KEY")
    use_vertex = os.environ.get("GOOGLE_GENAI_USE_VERTEXAI", "TRUE").upper() == "TRUE"
    if api_key and not use_vertex:
        return genai.Client(api_key=api_key)
    project = os.environ.get("GOOGLE_CLOUD_PROJECT", "pragna-learn")
    location = os.environ.get("GOOGLE_CLOUD_LOCATION", "us-central1")
    return genai.Client(vertexai=True, project=project, location=location)


# ── PER-USER FREEZE STORAGE ──────────────────────────────────────────────────
# Layout (Cloud Storage bucket on Cloud Run, local folder otherwise):
#   users/<email>/index.json             -> lightweight summaries of every freeze (powers the calendar)
#   users/<email>/episodes/<id>.json     -> the full freeze (tabs, briefing, audio, screenshot)


def _local_path(key: str) -> str:
    return os.path.join(BASE_DIR, "userdata", key)


def _read_json(key: str) -> Any:
    try:
        if CHECKPOINTS_BUCKET:
            blob = _get_gcs_bucket().blob(key)
            if not blob.exists():
                return None
            return json.loads(blob.download_as_text())
        path = _local_path(key)
        if not os.path.exists(path):
            return None
        with open(path, "r") as f:
            return json.load(f)
    except Exception as e:
        print(f"Warning reading {key}: {e}")
        return None


def _write_json(key: str, data: Any) -> None:
    try:
        payload = json.dumps(data)
        if CHECKPOINTS_BUCKET:
            _get_gcs_bucket().blob(key).upload_from_string(payload, content_type="application/json")
            return
        path = _local_path(key)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(payload)
    except Exception as e:
        print(f"Warning writing {key}: {e}")


def _delete_key(key: str) -> None:
    try:
        if CHECKPOINTS_BUCKET:
            blob = _get_gcs_bucket().blob(key)
            if blob.exists():
                blob.delete()
            return
        path = _local_path(key)
        if os.path.exists(path):
            os.remove(path)
    except Exception as e:
        print(f"Warning deleting {key}: {e}")


def _index_key() -> str:
    return f"users/{_user_key()}/index.json"


def _episode_key(episode_id: str) -> str:
    safe_id = re.sub(r"[^A-Za-z0-9._-]", "_", episode_id or "")
    return f"users/{_user_key()}/episodes/{safe_id}.json"


def _summarize(ep: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": ep.get("id"),
        "episodeNumber": ep.get("episodeNumber"),
        "episodeTitle": ep.get("episodeTitle"),
        "capturedAt": ep.get("capturedAt"),
        "capturedAtIso": ep.get("capturedAtIso"),
        "windowId": ep.get("windowId"),
        "tabCount": len(ep.get("tabs") or []),
    }


def _migrate_legacy_checkpoints() -> list[dict[str, Any]]:
    """Imports freezes saved by the previous single-file format (users/<email>/checkpoints.json)."""
    legacy_key = f"users/{_user_key()}/checkpoints.json"
    legacy = _read_json(legacy_key)
    if not isinstance(legacy, list) or not legacy:
        return []
    fallback_iso = datetime.now(timezone.utc).isoformat()
    summaries = []
    for ep in legacy:
        if not ep.get("id"):
            continue
        ep.setdefault("capturedAtIso", fallback_iso)
        _write_json(_episode_key(ep["id"]), ep)
        summaries.append(_summarize(ep))
    _write_json(_index_key(), summaries)
    _delete_key(legacy_key)
    return summaries


def list_episode_summaries() -> list[dict[str, Any]]:
    """Returns lightweight summaries of every freeze for the current user, newest first."""
    index = _read_json(_index_key())
    if not isinstance(index, list):
        index = _migrate_legacy_checkpoints()
    return sorted(index, key=lambda e: e.get("capturedAtIso") or "", reverse=True)


def get_episode(episode_id: str) -> dict[str, Any] | None:
    """Returns one full freeze (tabs, briefing, audio) for the current user."""
    if not episode_id:
        return None
    ep = _read_json(_episode_key(episode_id))
    return ep if isinstance(ep, dict) else None


def _put_episode(ep: dict[str, Any]) -> None:
    _write_json(_episode_key(ep["id"]), ep)
    index = [s for s in list_episode_summaries() if s.get("id") != ep["id"]]
    index.append(_summarize(ep))
    _write_json(_index_key(), index)


def delete_episode(episode_id: str) -> dict[str, Any]:
    """Deletes a single freeze for the current user."""
    _delete_key(_episode_key(episode_id))
    index = [s for s in list_episode_summaries() if s.get("id") != episode_id]
    _write_json(_index_key(), index)
    return {"success": True}


def get_all_episodes() -> list[dict[str, Any]]:
    """Returns summaries (id, title, capture time, tab count) of all window freezes captured by the user."""
    return list_episode_summaries()


def clear_all_episodes() -> dict[str, Any]:
    """Clears all saved workspace episodes for the current user."""
    for s in list_episode_summaries():
        _delete_key(_episode_key(s.get("id", "")))
    _write_json(_index_key(), [])
    return {"success": True, "episodes": []}


def remove_tabs_from_episode(episode_id: str, tab_ids: list[str]) -> dict[str, Any]:
    """Removes closed tabs from a saved episode checkpoint."""
    ep = get_episode(episode_id)
    if not ep:
        return {"success": False, "error": "Episode not found"}
    remove_set = set(tab_ids or [])
    ep["tabs"] = [t for t in ep.get("tabs", []) if t.get("id") not in remove_set]
    _put_episode(ep)
    return {"success": True, "episode": _summarize(ep)}


def set_checked_items(episode_id: str, checked_indices: list[int]) -> dict[str, Any]:
    """Saves which Priority Checklist items the user has ticked off for a freeze."""
    ep = get_episode(episode_id)
    if not ep:
        return {"success": False, "error": "Episode not found"}
    total = len(ep.get("firstFiveMinutesChecklist") or [])
    ep["checkedItems"] = sorted({int(i) for i in checked_indices if 0 <= int(i) < max(total, 1)})
    _write_json(_episode_key(episode_id), ep)
    return {"success": True, "checkedItems": ep["checkedItems"]}


def save_episode_audio_cache(episode_id: str, audio_base64: str, mime_type: str = "audio/wav") -> None:
    """Caches synthesized TTS audio on the episode so subsequent plays are instantaneous."""
    ep = get_episode(episode_id)
    if not ep:
        return
    ep["audioBase64"] = audio_base64
    ep["audioMimeType"] = mime_type
    _write_json(_episode_key(episode_id), ep)


def select_active_episode(episode_id: str) -> dict[str, Any]:
    """Switches the active 'Previously On...' episode displayed on the user's dashboard screen.

    Args:
        episode_id: The ID or title of the frozen window checkpoint.
    """
    episodes = list_episode_summaries()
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
    matched = get_episode(matched["id"]) or matched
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
            "description": "35-to-50 word Personal Assistant briefing speaking directly to the employee about this freeze. Only mention a day or time if it matches the actual freeze time provided; never assume Friday, Monday, or a weekend. NEVER mention 'clearing tabs', 'stacking tabs', or 'removing duplicates'. Instead state: (1) What project you were working on and the exact last tab you worked on before freezing, (2) Which specific tabs/docs/code were left unfinished in the middle, and (3) What needs to be done next and any hard deadlines or urgent blockers.",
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
        "suggestedGroups": {
            "type": "ARRAY",
            "description": "2 to 5 Chrome tab groups for tabs that are NOT already in a group (groupTitle empty). Cluster by real project/topic (e.g. 'Myntra Use Case', 'Hackathon Build'). Each group needs at least 2 tabs. Never include a tab that already has a groupTitle. Return [] if nothing sensible.",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "name": {"type": "STRING", "description": "Short group label, 1-3 words."},
                    "color": {
                        "type": "STRING",
                        "description": "One of: grey, blue, red, yellow, green, pink, purple, cyan, orange.",
                    },
                    "reason": {"type": "STRING", "description": "Max 10 words: why these tabs belong together."},
                    "tabIds": {"type": "ARRAY", "items": {"type": "STRING"}},
                },
                "required": ["name", "color", "reason", "tabIds"],
            },
        },
        "checklistDetails": {
            "type": "ARRAY",
            "description": "One entry per firstFiveMinutesChecklist item, same order: realistic focus time needed and any hard deadline.",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "minutes": {"type": "INTEGER", "description": "Realistic focus time in minutes (15-180)."},
                    "deadline": {
                        "type": "STRING",
                        "description": "Hard deadline as YYYY-MM-DD if one is visible in the tabs, else empty string.",
                    },
                },
                "required": ["minutes", "deadline"],
            },
        },
        "firstFiveMinutesChecklist": {
            "type": "ARRAY",
            "description": "3 to 4 concrete, high-priority 'Things To Be Done' checklist items (max 12 words each) naming the exact task/tab to finish and any deadline.",
            "items": {"type": "STRING"},
        },
    },
    "required": [
        "episodeTitle",
        "assistantScript",
        "detectiveSummary",
        "triagedTabs",
        "suggestedGroups",
        "firstFiveMinutesChecklist",
        "checklistDetails",
    ],
}


def _extract_domain(url: str) -> str:
    try:
        parsed = urlparse(url)
        return parsed.netloc or url
    except Exception:
        return url


def _clean_checklist_details(raw: Any) -> list[dict[str, Any]]:
    """Normalizes the AI's per-checklist-item time estimates and deadlines."""
    cleaned = []
    for d in (raw or [])[:4]:
        try:
            minutes = int(d.get("minutes") or 30)
        except (TypeError, ValueError):
            minutes = 30
        minutes = max(15, min(180, int(round(minutes / 15.0)) * 15 or 15))
        deadline = str(d.get("deadline") or "").strip()
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", deadline):
            deadline = ""
        cleaned.append({"minutes": minutes, "deadline": deadline})
    return cleaned


def save_scheduled_item(episode_id: str, index: int, booking: dict[str, Any]) -> dict[str, Any]:
    """Remembers the calendar focus block booked for a checklist item."""
    ep = get_episode(episode_id)
    if not ep:
        return {"success": False, "error": "Episode not found"}
    scheduled = ep.get("scheduledItems") or {}
    scheduled[str(int(index))] = {
        "start": str(booking.get("start") or ""),
        "end": str(booking.get("end") or ""),
        "eventLink": str(booking.get("eventLink") or ""),
    }
    ep["scheduledItems"] = scheduled
    _write_json(_episode_key(episode_id), ep)
    return {"success": True, "scheduledItems": scheduled}


CHROME_GROUP_COLORS = ("grey", "blue", "red", "yellow", "green", "pink", "purple", "cyan", "orange")


def _clean_suggested_groups(raw_groups: Any, enriched_tabs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Keeps only valid AI group suggestions: real, currently-ungrouped tabs, at least 2 per group."""
    ungrouped = {t["id"] for t in enriched_tabs if not t.get("groupTitle") and (t.get("groupId", -1) in (-1, None))}
    used: set[str] = set()
    cleaned = []
    for g in raw_groups or []:
        tab_ids = [tid for tid in (g.get("tabIds") or []) if tid in ungrouped and tid not in used]
        if len(tab_ids) < 2:
            continue
        used.update(tab_ids)
        color = str(g.get("color") or "").lower()
        cleaned.append({
            "id": f"sg-{len(cleaned) + 1}",
            "name": str(g.get("name") or "Group")[:30],
            "color": color if color in CHROME_GROUP_COLORS else CHROME_GROUP_COLORS[(len(cleaned) + 1) % 9],
            "reason": str(g.get("reason") or "")[:120],
            "tabIds": tab_ids,
            "applied": False,
        })
    return cleaned[:5]


def update_suggested_group_tabs(episode_id: str, group_id: str, tab_ids: list[str]) -> dict[str, Any]:
    """Saves the user's edits to a proposed group (e.g. tabs they removed before grouping)."""
    ep = get_episode(episode_id)
    if not ep:
        return {"success": False, "error": "Episode not found"}
    valid = {t.get("id") for t in ep.get("tabs") or []}
    for g in ep.get("suggestedGroups") or []:
        if g.get("id") == group_id and not g.get("applied"):
            g["tabIds"] = [tid for tid in tab_ids or [] if tid in valid]
    _write_json(_episode_key(episode_id), ep)
    return {"success": True, "suggestedGroups": ep.get("suggestedGroups") or []}


def mark_groups_applied(episode_id: str, group_ids: list[str]) -> dict[str, Any]:
    """Remembers which suggested groups the user has applied in their browser."""
    ep = get_episode(episode_id)
    if not ep:
        return {"success": False, "error": "Episode not found"}
    applied = set(group_ids or [])
    for g in ep.get("suggestedGroups") or []:
        if g.get("id") in applied:
            g["applied"] = True
    _write_json(_episode_key(episode_id), ep)
    return {"success": True, "suggestedGroups": ep.get("suggestedGroups") or []}


def _resolve_freeze_time(raw_payload: dict[str, Any]) -> dict[str, str]:
    """Works out when the freeze happened, in the employee's local time when the extension provides it."""
    iso = str(raw_payload.get("capturedAtIso") or "").strip()
    try:
        moment = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    except ValueError:
        moment = datetime.now(timezone.utc)
    iso = moment.astimezone(timezone.utc).isoformat()

    tz_name = str(raw_payload.get("clientTimezone") or "").strip()
    local = None
    if tz_name:
        try:
            from zoneinfo import ZoneInfo  # pylint: disable=g-import-not-at-top

            local = moment.astimezone(ZoneInfo(tz_name))
        except Exception:
            local = None
    if local is None:
        # Fall back to the browser's UTC offset (works even if the server has no tz database)
        try:
            offset_min = int(raw_payload.get("clientUtcOffsetMinutes"))
            local = moment.astimezone(timezone(timedelta(minutes=offset_min)))
            tz_name = tz_name or local.strftime("UTC%z")
        except (TypeError, ValueError):
            local = moment.astimezone(timezone.utc)
            tz_name = "UTC"

    hour = local.hour
    part_of_day = "morning" if hour < 12 else "afternoon" if hour < 17 else "evening" if hour < 22 else "night"
    clock = local.strftime("%I:%M %p").lstrip("0")
    return {
        "iso": iso,
        "timezone": tz_name,
        "label": local.strftime("%a, %b %d") + f" · {clock}",
        "spoken": f"{local.strftime('%A, %B')} {local.day} at {clock} ({part_of_day}, {tz_name})",
    }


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
            "groupTitle": t.get("groupTitle") or "",
        }
        for i, t in enumerate(tabs)
    ]

    freeze_time = _resolve_freeze_time(raw_payload)

    prompt_context = {
        "frozenAt": freeze_time["spoken"],
        "windowId": sanitized.get("windowId", 1),
        "totalOpenTabs": len(tabs),
        "openTabsInCurrentWindow": compact_tabs_for_prompt,
        "existingTabGroups": [
            {"title": g.get("title") or "(unnamed)", "color": g.get("color"), "tabCount": g.get("tabCount", 0)}
            for g in (sanitized.get("tabGroups") or [])
        ],
        "stickyNotes": sticky_notes,
        "spokenVoiceTranscript": voice_transcript,
    }

    system_prompt = """You are an employee's sharp, executive Personal Assistant for 'Previously On...'.
The employee froze their browser window at the moment given in `frozenAt` (their local time) and will come back to it later: maybe minutes later after a meeting, the next morning, or after a holiday. They do not want to read through every tab; they want to know:
1. What did I do and what was the exact LAST tab I worked on before freezing?
2. Which specific tabs/documents/code did I leave in the middle that still need work?
3. What is to be done next, and does anything have a hard deadline or urgent blocker?

STRICT RULES:
- NEVER talk about our app's implementation! NEVER say things like "I've cleared out old tabs and duplicates", "I've stacked your tabs", or "I've isolated your core work".
- In `assistantScript` (35-50 words max), speak directly to the employee about their actual work: name the last tab they worked on, the tasks left in the middle across their active tabs, what needs to be done first, and any deadlines/urgent blockers spotted.
- In `firstFiveMinutesChecklist`, list 3 to 4 concrete 'Things To Be Done' in priority order (mentioning deadlines/target tabs).
- TIME: The ONLY time fact you know is `frozenAt`. You do NOT know when the employee will listen. Never say "Friday", "Monday", "weekend", "yesterday", "this morning", or "welcome back from..." unless it is literally true of `frozenAt`. If you mention time, anchor it to the freeze, e.g. "When you froze this on Tuesday afternoon, you were...". Mentioning time is optional; skip it if it doesn't help.
- GROUPS: The employee may already use Chrome tab groups (`existingTabGroups`, and `groupTitle` on each tab). Respect them: treat a group's name as a strong hint of what that project is, and never regroup tabs that already have a groupTitle. In `suggestedGroups`, cluster the remaining ungrouped tabs by real project/topic.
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
            "groupId": t.get("groupId", -1),
            "groupTitle": t.get("groupTitle") or "",
            "groupColor": t.get("groupColor") or "",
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

    ep_num = len(list_episode_summaries()) + 1
    timestamp_label = freeze_time["label"]
    new_id = f"ep-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:4]}"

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
        "capturedAtIso": freeze_time["iso"],
        "clientTimezone": freeze_time["timezone"],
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
                "Complete remaining priority action items before deadline.",
            ],
        )[:4],
        "existingGroups": [
            {
                "title": g.get("title") or "(unnamed)",
                "color": g.get("color") or "grey",
                "tabIds": [t["id"] for t in enriched_tabs if t.get("groupId") == g.get("id")],
            }
            for g in (sanitized.get("tabGroups") or [])
        ],
        "checklistDetails": _clean_checklist_details((ai_result or {}).get("checklistDetails")),
        "suggestedGroups": _clean_suggested_groups((ai_result or {}).get("suggestedGroups"), enriched_tabs),
        "screenshotDataUrl": screenshot_data_url,
        "screenshotError": str(sanitized.get("screenshotError") or "")[:200],
        "screenshotTabTitle": str(sanitized.get("screenshotTabTitle") or (active_tab or {}).get("title", ""))[:200],
        "privacyReport": privacy_report,
    }

    _put_episode(episode)
    return episode
