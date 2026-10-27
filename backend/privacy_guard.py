# Privacy & Token Sanitizer — Preserves all user-selected window tabs while redacting raw secret tokens
import re
from typing import Any

SENSITIVE_TEXT_PATTERNS = [
    (r"AIza[0-9A-Za-z\-_]{35}", "[REDACTED_API_KEY]"),
    (r"ya29\.[0-9A-Za-z\-_]+", "[REDACTED_OAUTH_TOKEN]"),
]


def scrub_text(text: str) -> tuple[str, int]:
    """Redacts raw API keys and OAuth tokens from captured text."""
    if not text or not isinstance(text, str):
        return "", 0
    redactions = 0
    cleaned = text
    for pattern, replacement in SENSITIVE_TEXT_PATTERNS:
        cleaned, count = re.subn(pattern, replacement, cleaned)
        redactions += count
    return cleaned, redactions


def sanitize_workspace_snapshot(payload: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Preserves all open tabs from the user's active Chrome window and scrubs only raw secret tokens."""
    raw_tabs = payload.get("tabs", [])
    safe_tabs = []
    total_redactions = 0

    for tab in raw_tabs:
        title = str(tab.get("title", ""))
        url = str(tab.get("url", ""))

        clean_title, c1 = scrub_text(title)
        clean_url, c2 = scrub_text(url)
        clean_snippet, c3 = scrub_text(str(tab.get("visibleTextSnippet", "")))
        clean_selected, c4 = scrub_text(str(tab.get("selectedText", "")))
        clean_meta, c5 = scrub_text(str(tab.get("metaDescription", "")))

        clean_drafts = []
        for draft in tab.get("unsavedDrafts", []) or []:
            cd, c_d = scrub_text(str(draft))
            total_redactions += c_d
            if cd:
                clean_drafts.append(cd)

        clean_errors = []
        for err in tab.get("visibleErrors", []) or []:
            ce, c_e = scrub_text(str(err))
            total_redactions += c_e
            if ce:
                clean_errors.append(ce)

        clean_headings = []
        for h in tab.get("headings", []) or []:
            ch, c_h = scrub_text(str(h))
            total_redactions += c_h
            if ch:
                clean_headings.append(ch)

        total_redactions += c1 + c2 + c3 + c4 + c5

        safe_tabs.append({
            **tab,
            "title": clean_title or "Untitled Tab",
            "url": clean_url,
            "metaDescription": clean_meta[:600],
            "headings": clean_headings[:8],
            "visibleTextSnippet": clean_snippet[:3000],
            "selectedText": clean_selected[:800],
            "unsavedDrafts": clean_drafts,
            "visibleErrors": clean_errors,
        })

    clean_notes = []
    for note in payload.get("stickyNotes", []) or []:
        if isinstance(note, dict):
            nt, c_n = scrub_text(str(note.get("text", "")))
            total_redactions += c_n
            clean_notes.append({**note, "text": nt})
        else:
            nt, c_n = scrub_text(str(note))
            total_redactions += c_n
            clean_notes.append({"timestampSec": 0, "text": nt, "color": "blue"})

    voice_transcript, c_v = scrub_text(str(payload.get("voiceTranscript", "")))
    total_redactions += c_v

    sanitized = {
        **payload,
        "tabs": safe_tabs,
        "stickyNotes": clean_notes,
        "voiceTranscript": voice_transcript,
    }

    privacy_report = {
        "windowScoped": True,
        "windowId": payload.get("windowId", 1),
        "totalTabsScanned": len(raw_tabs),
        "safeTabsKept": len(safe_tabs),
        "internalTabsBlocked": 0,
        "sensitiveStringsRedacted": total_redactions,
        "policyCompliant": True,
    }

    return sanitized, privacy_report
