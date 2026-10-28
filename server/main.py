# FastAPI + Vertex AI Live Avatar WebSocket Proxy & REST API for "Previously On..."
import asyncio
import base64
import io
import json
import os
import re
import sys
import wave
import zipfile
from typing import Any

from dotenv import load_dotenv
from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

current_dir = os.path.dirname(os.path.abspath(__file__))
root_dir = os.path.dirname(current_dir)
backend_dir = os.path.join(root_dir, "backend")

backend_env = os.path.join(backend_dir, ".env")
if os.path.exists(backend_env):
    load_dotenv(backend_env)
else:
    load_dotenv()

if root_dir not in sys.path:
    sys.path.insert(0, root_dir)
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from google import genai
from google.genai import types

from backend.agent import root_agent
from backend.tools import (
    DEFAULT_USER,
    capture_local_terminal_and_git_state,
    clear_all_episodes,
    current_user_email,
    delete_episode,
    focus_evidence_on_screen,
    freeze_active_window_checkpoint,
    get_all_episodes,
    get_episode,
    list_episode_summaries,
    mark_groups_applied,
    update_suggested_group_tabs,
    remove_tabs_from_episode,
    save_episode_audio_cache,
    save_scheduled_item,
    select_active_episode,
    set_checked_items,
    update_task_or_blocker_draft,
)

app = FastAPI(title="Previously On... — Live Avatar & Workspace Forensics Proxy")

# Enable CORS so the Chrome Extension (chrome-extension://*) can POST /api/freeze seamlessly
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

client = genai.Client(
    vertexai=True,
    project=os.environ.get("GOOGLE_CLOUD_PROJECT", "pragna-learn"),
    location=os.environ.get("GOOGLE_CLOUD_LOCATION", "us-central1"),
)

connected_websockets: dict[str, set[WebSocket]] = {}

IAP_EMAIL_HEADER = "x-goog-authenticated-user-email"


WORKSPACE_HEADER = "x-po-workspace"
_WORKSPACE_ID_RE = re.compile(r"^[A-Za-z0-9-]{32,100}$")


def _email_from_headers(headers, query_params=None) -> str:
    """Identifies whose workspace a request belongs to.

    1. An IAP-authenticated email, if IAP is enabled in front of the service.
    2. Otherwise the private per-browser workspace ID created by the Chrome extension
       (sent as the X-PO-Workspace header, or ?ws= for the WebSocket).
    """
    raw = headers.get(IAP_EMAIL_HEADER, "") or ""
    email = raw.split(":", 1)[-1].strip().lower()
    if email:
        return email
    workspace_id = (headers.get(WORKSPACE_HEADER, "") or "").strip()
    if not workspace_id and query_params is not None:
        workspace_id = (query_params.get("ws", "") or "").strip()
    if _WORKSPACE_ID_RE.match(workspace_id):
        return f"ws-{workspace_id.lower()}"
    return DEFAULT_USER


# In production (Cloud Storage configured), never fall back to a shared anonymous workspace.
REQUIRE_IDENTITY = bool(os.environ.get("CHECKPOINTS_BUCKET", "").strip())


@app.middleware("http")
async def scope_request_to_user(request: Request, call_next):
    """Scopes every API call to the IAP-authenticated user so dashboards are private per employee."""
    email = _email_from_headers(request.headers)
    if (
        REQUIRE_IDENTITY
        and email == DEFAULT_USER
        and request.url.path.startswith("/api/")
        and request.url.path not in ("/api/extension.zip", "/api/config")
    ):
        return JSONResponse(
            {"success": False, "error": "Workspace not connected. Open the dashboard from the Previously On... extension."},
            status_code=401,
        )
    token = current_user_email.set(email)
    try:
        return await call_next(request)
    finally:
        current_user_email.reset(token)


def _pcm_to_wav_base64(pcm_bytes: bytes, sample_rate: int = 24000) -> str:
    """Wraps raw 16-bit mono PCM bytes from Gemini TTS into a standard WAV container."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    return base64.b64encode(buf.getvalue()).decode("utf-8")


async def broadcast_json(packet: dict[str, Any]) -> None:
    """Sends a live event (such as a newly frozen window) only to the current user's open dashboards."""
    user_sockets = connected_websockets.get(current_user_email.get(), set())
    stale = []
    for ws in list(user_sockets):
        try:
            await ws.send_json(packet)
        except Exception:
            stale.append(ws)
    for ws in stale:
        user_sockets.discard(ws)


async def execute_tool_async(name: str, args: dict[str, Any]) -> dict[str, Any]:
    print(f"Executing ADK tool {name} with args: {args}")
    try:
        if name == "select_active_episode":
            return select_active_episode(episode_id=str(args.get("episode_id", "")))
        elif name == "focus_evidence_on_screen":
            return focus_evidence_on_screen(
                evidence_type=str(args.get("evidence_type", "keyframe")),
                target_id=str(args.get("target_id", "")),
                highlight_note=str(args.get("highlight_note", "")),
            )
        elif name == "update_task_or_blocker_draft":
            idx = args.get("checklist_index", -1)
            try:
                idx = int(idx)
            except Exception:
                idx = -1
            return update_task_or_blocker_draft(
                episode_id=str(args.get("episode_id", "")),
                checklist_index=idx,
                completed=bool(args.get("completed", True)),
                recipient_name=str(args.get("recipient_name", "")),
                updated_draft_message=str(args.get("updated_draft_message", "")),
            )
        elif name == "get_all_episodes":
            eps = get_all_episodes()
            return {
                "success": True,
                "count": len(eps),
                "episodes": [
                    {
                        "id": e["id"],
                        "episodeNumber": e.get("episodeNumber"),
                        "episodeTitle": e.get("episodeTitle"),
                        "capturedAt": e.get("capturedAt"),
                    }
                    for e in eps
                ],
            }
        elif name == "capture_local_terminal_and_git_state":
            return capture_local_terminal_and_git_state()
        else:
            return {"error": f"Unknown tool: {name}"}
    except Exception as e:
        print(f"Error executing tool {name}: {e}")
        return {"error": str(e)}


# ── REST API ENDPOINTS (Chrome Extension + Web App) ─────────────────────────


@app.get("/api/episodes")
async def api_get_episodes():
    """Returns lightweight summaries of every freeze the current user has taken (newest first)."""
    episodes = await asyncio.to_thread(list_episode_summaries)
    return JSONResponse({
        "success": True,
        "episodes": episodes,
    })


@app.get("/api/episodes/{episode_id}")
async def api_get_episode(episode_id: str):
    """Returns one full freeze (tabs, briefing, checklist, cached audio) for the current user."""
    episode = await asyncio.to_thread(get_episode, episode_id)
    if not episode:
        return JSONResponse({"success": False, "error": "Not found"}, status_code=404)
    return JSONResponse({"success": True, "episode": episode})


@app.post("/api/episodes/{episode_id}/checklist")
async def api_set_checklist(episode_id: str, request: Request):
    """Persists which Priority Checklist items are ticked off for a freeze."""
    body = await request.json()
    indices = body.get("checkedItems", [])
    return JSONResponse(await asyncio.to_thread(set_checked_items, episode_id, indices))


@app.post("/api/episodes/{episode_id}/suggested-groups/{group_id}")
async def api_update_suggested_group(episode_id: str, group_id: str, request: Request):
    """Saves which tabs remain in a proposed group after the user reviews it."""
    body = await request.json()
    return JSONResponse(
        await asyncio.to_thread(update_suggested_group_tabs, episode_id, group_id, body.get("tabIds", []))
    )


@app.post("/api/episodes/{episode_id}/groups-applied")
async def api_groups_applied(episode_id: str, request: Request):
    """Records which suggested tab groups were created in the user's browser."""
    body = await request.json()
    return JSONResponse(await asyncio.to_thread(mark_groups_applied, episode_id, body.get("groupIds", [])))


@app.delete("/api/episodes/{episode_id}")
async def api_delete_episode(episode_id: str):
    """Deletes a single freeze for the current user."""
    return JSONResponse(await asyncio.to_thread(delete_episode, episode_id))


@app.delete("/api/episodes")
async def api_clear_episodes():
    """Clears all saved episodes."""
    res = clear_all_episodes()
    await broadcast_json({"type": "episodes_cleared"})
    return JSONResponse(res)


@app.get("/api/config")
async def api_config():
    """Public client config: the Google OAuth Client ID used for Calendar focus-block booking."""
    return JSONResponse({"googleClientId": os.environ.get("GOOGLE_OAUTH_CLIENT_ID", "").strip()})


@app.post("/api/episodes/{episode_id}/scheduled")
async def api_save_scheduled(episode_id: str, request: Request):
    """Saves a calendar focus block booked for a checklist item."""
    body = await request.json()
    return JSONResponse(
        await asyncio.to_thread(save_scheduled_item, episode_id, int(body.get("index", 0)), body)
    )


@app.get("/api/me")
async def api_me():
    """Returns the signed-in (IAP) user so the dashboard can show whose workspace it is."""
    return JSONResponse({"email": current_user_email.get()})


@app.post("/api/episodes/close-tabs")
async def api_close_tabs(request: Request):
    """Removes tab(s) closed from the Dashboard from the current user's saved episode.

    The actual browser tab is closed client-side by the Chrome Extension running in the user's own browser.
    """
    body = await request.json()
    episode_id = str(body.get("episodeId", "")).strip()
    tab_ids = body.get("tabIds", [])
    res = remove_tabs_from_episode(episode_id, tab_ids)
    return JSONResponse(res)


async def _synthesize_assistant_wav(script_text: str) -> str | None:
    """Synthesizes concise Personal Assistant audio using gemini-2.5-flash-preview-tts (Aoede)."""
    if not script_text:
        return None
    speech_cfg = types.SpeechConfig(
        voice_config=types.VoiceConfig(
            prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name="Aoede")
        )
    )
    prompt = f"Speak this workspace briefing clearly, briskly, and concisely as a helpful executive personal assistant:\n{script_text}"

    def _call_tts():
        return client.models.generate_content(
            model="gemini-2.5-flash-preview-tts",
            contents=prompt,
            config=types.GenerateContentConfig(
                response_modalities=["AUDIO"],
                speech_config=speech_cfg,
            ),
        )

    try:
        resp = await asyncio.to_thread(_call_tts)
        for cand in getattr(resp, "candidates", []) or []:
            for part in getattr(cand.content, "parts", []) or []:
                inline = getattr(part, "inline_data", None)
                if inline and inline.data:
                    raw_bytes = inline.data
                    mime = getattr(inline, "mime_type", "audio/pcm") or "audio/pcm"
                    if "pcm" in mime.lower() or "l16" in mime.lower():
                        return _pcm_to_wav_base64(raw_bytes, 24000)
                    return base64.b64encode(raw_bytes).decode("utf-8")
    except Exception as e:
        print(f"Pre-synthesis TTS notice: {e}")
    return None


async def _prewarm_episode_tts(episode: dict[str, Any]) -> None:
    """Pre-generates the Personal Assistant TTS audio in the background right after a window freeze."""
    script_text = episode.get("assistantScript") or (episode.get("scripts") or {}).get("assistant", "")
    if not script_text:
        return
    wav_b64 = await _synthesize_assistant_wav(script_text)
    if wav_b64:
        save_episode_audio_cache(episode["id"], wav_b64, "audio/wav")
        await broadcast_json({
            "type": "episode_audio_ready",
            "episodeId": episode["id"],
            "audioBase64": wav_b64,
            "mimeType": "audio/wav",
        })


@app.get("/api/extension.zip")
async def api_download_extension_zip():
    """Packages the Chrome Extension (manifest.json, popup.html, popup.js, background.js, content_bridge.js) into a .zip."""
    ext_dir = os.path.join(root_dir, "extension")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        if os.path.exists(ext_dir):
            for fname in os.listdir(ext_dir):
                fpath = os.path.join(ext_dir, fname)
                if os.path.isfile(fpath):
                    zf.write(fpath, arcname=fname)
    return Response(
        content=buf.getvalue(),
        media_type="application/zip",
        headers={
            "Content-Disposition": 'attachment; filename="previously-on-extension.zip"'
        },
    )


@app.post("/api/freeze")
async def api_freeze_window(request: Request):
    """Receives active Chrome window tabs, DOM state, unsaved drafts, sticky notes, and media.
    Runs the 4-Agent ADK analysis, pre-warms TTS audio, and broadcasts the new episode live.
    """
    payload = await request.json()
    episode = await asyncio.to_thread(freeze_active_window_checkpoint, payload)
    await broadcast_json({
        "type": "episode_created",
        "episode": episode,
    })
    asyncio.create_task(_prewarm_episode_tts(episode))
    return JSONResponse({
        "success": True,
        "episode": episode,
    })


@app.post("/api/tts")
async def api_synthesize_recap_tts(request: Request):
    """Synthesizes (or returns cached) Personal Assistant briefing audio."""
    body = await request.json()
    script_text = str(body.get("script", "")).strip()
    episode_id = str(body.get("episodeId", "")).strip()

    if not script_text:
        return JSONResponse({"success": False, "error": "Empty script"}, status_code=400)

    # Check if already cached on the episode
    if episode_id:
        ep = await asyncio.to_thread(get_episode, episode_id)
        if ep and ep.get("audioBase64"):
            return JSONResponse({
                "success": True,
                "audioBase64": ep["audioBase64"],
                "mimeType": ep.get("audioMimeType", "audio/wav"),
            })

    wav_b64 = await _synthesize_assistant_wav(script_text)
    if wav_b64:
        if episode_id:
            save_episode_audio_cache(episode_id, wav_b64, "audio/wav")
        return JSONResponse({
            "success": True,
            "audioBase64": wav_b64,
            "mimeType": "audio/wav",
        })

    return JSONResponse({"success": False, "fallback": True})


@app.post("/api/ask")
async def api_ask_past_self(request: Request):
    """Interactive 'Ask Friday-Me' Q&A endpoint grounded in the active episode's tabs, DOM state, sticky notes, and terminal diff."""
    body = await request.json()
    question = str(body.get("question", "")).strip()
    episode_id = str(body.get("episodeId", "")).strip()
    persona = str(body.get("persona", "thriller")).strip()

    active_ep = await asyncio.to_thread(get_episode, episode_id)
    if not active_ep:
        summaries = await asyncio.to_thread(list_episode_summaries)
        active_ep = (await asyncio.to_thread(get_episode, summaries[0]["id"])) if summaries else {}
    active_ep = {k: v for k, v in (active_ep or {}).items() if k not in ("audioBase64", "screenshotDataUrl")}

    qa_schema = {
        "type": "OBJECT",
        "properties": {
            "answer": {"type": "STRING"},
            "focusEvidenceType": {
                "type": "STRING",
                "description": "Optional: 'proactive_fix', 'tab', 'keyframe', 'sticky_note', 'terminal', or 'blocker_ping'",
            },
            "focusTargetId": {"type": "STRING"},
            "updatedBlockerDraft": {
                "type": "STRING",
                "description": "Non-empty ONLY if the user asked to rewrite or update the teammate blocker message.",
            },
            "checklistIndexToComplete": {
                "type": "INTEGER",
                "description": "0, 1, or 2 if the user asked to check off a task; otherwise -1.",
            },
        },
        "required": [
            "answer",
            "focusEvidenceType",
            "focusTargetId",
            "updatedBlockerDraft",
            "checklistIndexToComplete",
        ],
    }

    prompt = f"""You are the 'Previously On...' PastSelfQAAgent speaking in the '{persona}' persona.
Answer the user's question concisely (2-4 sentences) grounded strictly in their captured workspace episode below.
If relevant, specify which evidence card to highlight on screen (`focusEvidenceType` & `focusTargetId`), or if they asked to edit the blocker ping draft, populate `updatedBlockerDraft`.

CAPTURED EPISODE CONTEXT:
{json.dumps(active_ep, indent=2)}

USER QUESTION:
{question}"""

    try:
        def _call_qa():
            return client.models.generate_content(
                model="gemini-2.5-flash",
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=qa_schema,
                    temperature=0.3,
                ),
            )

        resp = await asyncio.to_thread(_call_qa)
        if resp and resp.text:
            parsed = json.loads(resp.text)
            return JSONResponse({"success": True, **parsed})
    except Exception as e:
        print(f"Q&A fallback triggered: {e}")

    det = active_ep.get("detectiveSummary", {})
    fix = active_ep.get("proactiveFix", {})
    fallback_ans = (
        f"Based on your frozen window '{active_ep.get('episodeTitle', '')}', you were working on: "
        f"{det.get('whatYouWereDoing', '')} You hit a blocker where {det.get('whereYouGotStuck', '')} "
        f"I've already prepped the fix ({fix.get('title', '')}) on your dashboard!"
    )
    return JSONResponse({
        "success": True,
        "answer": fallback_ans,
        "focusEvidenceType": "proactive_fix",
        "focusTargetId": "",
        "updatedBlockerDraft": "",
        "checklistIndexToComplete": -1,
    })


# ── WEBSOCKET ENDPOINT (Vertex AI Live Photorealistic Avatar Jay) ───────────


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    ws_user = _email_from_headers(websocket.headers, websocket.query_params)
    if REQUIRE_IDENTITY and ws_user == DEFAULT_USER:
        await websocket.close(code=4401)
        return
    current_user_email.set(ws_user)
    connected_websockets.setdefault(ws_user, set()).add(websocket)
    print("Previously On... React client connected to Live Avatar WebSocket.")

    config = types.LiveConnectConfig(
        response_modalities=["VIDEO"],
        avatar_config=types.AvatarConfig(avatar_name="Jay"),
        speech_config=types.SpeechConfig(
            voice_config=types.VoiceConfig(
                prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name="Puck")
            ),
            language_code="en-US",
        ),
        system_instruction=types.Content(
            parts=[types.Part.from_text(text=root_agent.instruction)]
        ),
        tools=[
            select_active_episode,
            focus_evidence_on_screen,
            update_task_or_blocker_draft,
            get_all_episodes,
            capture_local_terminal_and_git_state,
        ],
        input_audio_transcription=types.AudioTranscriptionConfig(),
        output_audio_transcription=types.AudioTranscriptionConfig(),
    )

    try:
        async with client.aio.live.connect(
            model="gemini-3.1-flash-live-preview-04-2026",
            config=config,
        ) as session:
            print("Connected to Vertex AI Live Avatar session (Jay).")

            async def upstream():
                try:
                    while True:
                        message = await websocket.receive()
                        if "bytes" in message:
                            audio_data = message["bytes"]
                            await session.send_realtime_input(
                                audio=types.Blob(
                                    data=audio_data,
                                    mime_type="audio/pcm",
                                )
                            )
                        elif "text" in message:
                            packet = json.loads(message["text"])
                            if "text" in packet:
                                user_text = packet["text"]
                                await session.send_client_content(
                                    turns=[
                                        types.Content(
                                            role="user",
                                            parts=[types.Part.from_text(text=user_text)],
                                        )
                                    ],
                                    turn_complete=True,
                                )
                except WebSocketDisconnect:
                    print("React client disconnected upstream.")
                except Exception as e:
                    print(f"Upstream bridge exception: {e}")

            async def downstream():
                try:
                    while True:
                        async for response in session.receive():
                            if response.data:
                                await websocket.send_bytes(response.data)

                            if response.server_content:
                                server_content = response.server_content
                                if server_content.input_transcription:
                                    await websocket.send_json({
                                        "type": "user_transcript",
                                        "text": server_content.input_transcription.text,
                                        "final": True,
                                    })
                                elif server_content.interim_input_transcription:
                                    await websocket.send_json({
                                        "type": "user_transcript",
                                        "text": server_content.interim_input_transcription.text,
                                        "final": False,
                                    })

                                if (
                                    server_content.output_transcription
                                    and server_content.output_transcription.text is not None
                                ):
                                    await websocket.send_json({
                                        "type": "transcript",
                                        "text": server_content.output_transcription.text,
                                        "finished": server_content.output_transcription.finished,
                                    })

                            if response.tool_call:
                                function_responses = []
                                for call in response.tool_call.function_calls:
                                    await websocket.send_json({
                                        "type": "tool_call",
                                        "name": call.name,
                                        "args": call.args,
                                    })
                                    result = await execute_tool_async(call.name, call.args)
                                    await websocket.send_json({
                                        "type": "tool_response",
                                        "name": call.name,
                                        "response": result,
                                    })
                                    function_responses.append(
                                        types.FunctionResponse(
                                            name=call.name,
                                            id=call.id,
                                            response=result,
                                        )
                                    )
                                await session.send_tool_response(
                                    function_responses=function_responses
                                )
                except WebSocketDisconnect:
                    print("React client disconnected downstream.")
                except Exception as e:
                    print(f"Downstream bridge exception: {e}")

            done, pending = await asyncio.wait(
                [asyncio.create_task(upstream()), asyncio.create_task(downstream())],
                return_when=asyncio.FIRST_COMPLETED,
            )
            for task in pending:
                task.cancel()
    except Exception as e:
        print(f"Live Avatar session notice (client can still use Studio TTS & Q&A): {e}")
        try:
            await websocket.send_json({
                "type": "avatar_notice",
                "message": "Using Interactive Studio Avatar + Gemini TTS mode.",
            })
            while True:
                await websocket.receive()
        except Exception:
            pass
    finally:
        connected_websockets.get(ws_user, set()).discard(websocket)


# Serve Chrome Extension files for easy reference/download and Static React App at /
extension_dir = os.path.join(root_dir, "extension")
if os.path.exists(extension_dir):
    app.mount("/extension", StaticFiles(directory=extension_dir), name="extension")

static_dir = os.path.join(current_dir, "static")
if os.path.exists(static_dir):
    app.mount("/", StaticFiles(directory=static_dir, html=True), name="static")
else:
    @app.get("/")
    async def root_fallback():
        return HTMLResponse("<h1>Previously On... Proxy</h1><p>Static files folder not found.</p>")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("server.main:app", host="0.0.0.0", port=8080, reload=True)
