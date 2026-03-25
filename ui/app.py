# ui/app.py
#
# PURPOSE:
#   This is the web server that powers the UI.
#   It receives requests from the browser, runs the
#   pipeline, and streams progress back in real time.
#
# HOW TO START:
#   Double-click start_ui.bat
#   OR in the VS Code terminal type:
#     python ui/app.py
#   Then open your browser to: http://localhost:5000

import sys
import os
import json
import threading
import queue
import time
from datetime import datetime
from pathlib import Path

# Add the project root to Python's path so we can
# import from capture/, transcription/, rewrite/, utils/
ROOT_DIR = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT_DIR))

from flask import (
    Flask, render_template, request,
    Response, jsonify, send_file
)

# ── Project modules ────────────────────────────────────────
from transcription.transcribe import load_whisper_model, transcribe_audio, save_transcript
from rewrite.fantasy_writer import rewrite_session, save_story
from utils.ollama_client import is_ollama_running, get_available_models

app = Flask(__name__)

# ── Session state ──────────────────────────────────────────
# Stores the current run state so the browser can poll it
_session = {
    "running":        False,
    "progress_queue": None,
    "last_output":    None,   # path to novella.txt
    "last_docx":      None,   # path to novella.docx
    "last_transcript": None,  # path to transcript.txt
    "error":          None,
}


# ══════════════════════════════════════════════════════════
# ROUTES
# ══════════════════════════════════════════════════════════

@app.route("/")
def index():
    """Serve the main page."""
    return render_template("index.html")


@app.route("/api/status")
def api_status():
    """
    Quick health check — called when the page loads to confirm
    Ollama is running and show available models.
    """
    ollama_ok = is_ollama_running()
    models = get_available_models() if ollama_ok else []

    return jsonify({
        "ollama_running": ollama_ok,
        "models": models,
    })


@app.route("/api/run", methods=["POST"])
def api_run():
    """
    Starts a processing run.
    Called when the user clicks the Start button.
    Expects a multipart form with:
      - file: the audio file
      - whisper_model: tiny/base/small/medium
      - llm_model: llama3/mistral/etc
      - dm_only: true/false
    """
    if _session["running"]:
        return jsonify({
            "error": "A session is already running. Please wait for it to finish."
        }), 409

    # Validate file upload
    if "file" not in request.files:
        return jsonify({"error": "No audio file was uploaded."}), 400

    audio_file = request.files["file"]
    if audio_file.filename == "":
        return jsonify({"error": "No file was selected."}), 400

    # Read settings from the form
    whisper_model_size = request.form.get("whisper_model", "base")
    llm_model          = request.form.get("llm_model", "llama3")
    dm_only            = request.form.get("dm_only", "false").lower() == "true"

    # Save the uploaded file to the sessions folder
    timestamp    = datetime.now().strftime("%Y%m%d_%H%M%S")
    session_dir  = ROOT_DIR / "data" / "sessions" / f"session_{timestamp}"
    session_dir.mkdir(parents=True, exist_ok=True)

    # Keep the original filename but save in our session folder
    original_name = Path(audio_file.filename).name
    saved_audio   = session_dir / original_name
    audio_file.save(str(saved_audio))

    # Set up output paths
    transcript_path = session_dir / "transcript.txt"
    novella_path    = session_dir / "novella.txt"
    docx_path       = session_dir / "novella.docx"
    log_path        = session_dir / "run_log.txt"

    # Create a queue for streaming progress messages
    progress_q = queue.Queue()

    # Store in session state
    _session["running"]          = True
    _session["progress_queue"]   = progress_q
    _session["last_output"]      = str(novella_path)
    _session["last_docx"]        = str(docx_path)
    _session["last_transcript"]  = str(transcript_path)
    _session["error"]            = None

    # Run the pipeline in a background thread so we don't
    # block the web server
    thread = threading.Thread(
        target=_run_pipeline,
        args=(
            str(saved_audio),
            whisper_model_size,
            llm_model,
            dm_only,
            str(transcript_path),
            str(novella_path),
            str(docx_path),
            str(log_path),
            progress_q,
        ),
        daemon=True
    )
    thread.start()

    return jsonify({"status": "started"})


@app.route("/api/progress")
def api_progress():
    """
    Server-Sent Events endpoint.
    The browser connects here and receives progress messages
    as they are pushed from the pipeline thread.
    This is what makes the real-time log work.
    """
    def event_stream():
        q = _session.get("progress_queue")
        if q is None:
            yield "data: {\"msg\": \"No session running.\", \"done\": true}\n\n"
            return

        while True:
            try:
                # Wait up to 30 seconds for a message
                item = q.get(timeout=30)
                yield f"data: {json.dumps(item)}\n\n"

                # Stop streaming when the pipeline signals done
                if item.get("done"):
                    break

            except queue.Empty:
                # Send a heartbeat so the connection stays alive
                yield "data: {\"heartbeat\": true}\n\n"

    return Response(
        event_stream(),
        mimetype="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        }
    )


@app.route("/api/result")
def api_result():
    """Returns the finished novella text for display in the browser."""
    path = _session.get("last_output")
    if not path or not os.path.exists(path):
        return jsonify({"error": "No output available yet."}), 404

    with open(path, "r", encoding="utf-8") as f:
        text = f.read()

    return jsonify({"text": text})


@app.route("/api/download/docx")
def api_download_docx():
    """Triggers a .docx download in the browser."""
    path = _session.get("last_docx")
    if not path or not os.path.exists(path):
        return jsonify({"error": "No Word document available."}), 404

    return send_file(
        path,
        as_attachment=True,
        download_name="rpg_novella.docx",
        mimetype="application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )


@app.route("/api/download/transcript")
def api_download_transcript():
    """Triggers a transcript .txt download."""
    path = _session.get("last_transcript")
    if not path or not os.path.exists(path):
        return jsonify({"error": "No transcript available."}), 404

    return send_file(
        path,
        as_attachment=True,
        download_name="session_transcript.txt",
        mimetype="text/plain"
    )


# ══════════════════════════════════════════════════════════
# PIPELINE RUNNER
# Runs in a background thread, pushes progress to the queue
# ══════════════════════════════════════════════════════════

def _push(q, message, done=False, error=False, story=None):
    """Helper — puts a progress message onto the queue."""
    q.put({
        "msg":   message,
        "done":  done,
        "error": error,
        "story": story,
    })


def _run_pipeline(audio_path, whisper_model_size, llm_model,
                  dm_only, transcript_path, novella_path,
                  docx_path, log_path, progress_q):
    """
    The full processing pipeline.
    Runs in a background thread.
    All print-style output goes through _push() to the browser.
    """

    def log(msg):
        """Write to log file and push to browser simultaneously."""
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}\n")
        _push(progress_q, msg)

    try:
        log("Session started")
        log(f"Audio file : {os.path.basename(audio_path)}")
        log(f"Whisper    : {whisper_model_size}")
        log(f"AI model   : {llm_model}")
        log(f"DM-only    : {dm_only}")
        log("─" * 45)

        # ── Step 1: Transcription ──────────────────────────
        log("Step 1 of 2 — Transcribing speech to text...")
        log("This may take several minutes. Please wait.")
        log("")

        whisper = load_whisper_model(whisper_model_size)
        if not whisper:
            _push(progress_q, "ERROR: Could not load speech model.", done=True, error=True)
            _session["running"] = False
            return

        # Monkey-patch print to capture Whisper's output
        # and redirect it to the progress queue
        import builtins
        original_print = builtins.print
        def capturing_print(*args, **kwargs):
            msg = " ".join(str(a) for a in args)
            if msg.strip():
                _push(progress_q, msg)
            original_print(*args, **kwargs)
        builtins.print = capturing_print

        segments = transcribe_audio(audio_path, whisper, language="en")

        builtins.print = original_print  # Restore normal print

        if not segments:
            _push(progress_q,
                  "ERROR: Transcription produced no output. "
                  "Check the audio file is not silent or corrupted.",
                  done=True, error=True)
            _session["running"] = False
            return

        save_transcript(segments, transcript_path)
        total_words = sum(len(s["text"].split()) for s in segments)
        log(f"Transcription complete — {total_words} words")
        log(f"Transcript saved.")
        log("")

        # ── Step 2: Fantasy Rewrite ────────────────────────
        log("Step 2 of 2 — Writing fantasy story...")
        if dm_only:
            log("DM-Only Narration Mode is ON")
        log("")

        # Again capture print output from the rewriter
        builtins.print = capturing_print

        result = rewrite_session(
            segments=segments,
            model=llm_model,
            dm_only_mode=dm_only,
        )

        builtins.print = original_print

        if not result["story"]:
            _push(progress_q,
                  "ERROR: The story rewrite produced no output. "
                  "Check that Ollama is running.",
                  done=True, error=True)
            _session["running"] = False
            return

        # Save plain text version
        save_story(
            story_text=result["story"],
            output_path=novella_path,
            audio_filename=audio_path,
            sections_done=result["sections_done"],
            sections_failed=result["sections_failed"],
        )

        # Save Word document version
        log("Saving Word document (.docx)...")
        _save_docx(result["story"], docx_path, audio_path)

        log("")
        log("─" * 45)
        log("ALL DONE!")
        log(f"Sections processed : {result['sections_done']}")
        if result["sections_failed"] > 0:
            log(f"Sections failed    : {result['sections_failed']}")
            log("Story may have gaps in those sections.")
        log("")
        log("Your story is ready to read below.")

        # Signal completion with the story text attached
        with open(novella_path, "r", encoding="utf-8") as f:
            story_text = f.read()

        _push(progress_q, "COMPLETE", done=True, story=story_text)

    except Exception as e:
        import traceback
        error_detail = traceback.format_exc()
        _push(progress_q,
              f"UNEXPECTED ERROR: {e}\n{error_detail}",
              done=True, error=True)

    finally:
        _session["running"] = False


def _save_docx(story_text, output_path, audio_filename):
    """
    Saves the story as a properly formatted Word .docx file.
    Requires the python-docx library.
    """
    try:
        from docx import Document
        from docx.shared import Pt, RGBColor, Inches
        from docx.enum.text import WD_ALIGN_PARAGRAPH

        doc = Document()

        # ── Page margins ───────────────────────────────────
        for section in doc.sections:
            section.top_margin    = Inches(1)
            section.bottom_margin = Inches(1)
            section.left_margin   = Inches(1.25)
            section.right_margin  = Inches(1.25)

        # ── Cover info ─────────────────────────────────────
        info = doc.add_paragraph()
        info.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = info.add_run("RPG Novella AI — Generated Story")
        run.font.size  = Pt(10)
        run.font.color.rgb = RGBColor(0x88, 0x88, 0x88)

        source = doc.add_paragraph()
        source.alignment = WD_ALIGN_PARAGRAPH.CENTER
        src_run = source.add_run(
            f"Source: {os.path.basename(audio_filename)}  |  "
            f"Generated: {datetime.now().strftime('%B %d, %Y')}"
        )
        src_run.font.size  = Pt(9)
        src_run.font.color.rgb = RGBColor(0xAA, 0xAA, 0xAA)

        doc.add_paragraph()  # Spacer

        # ── Parse and write story content ──────────────────
        lines = story_text.split("\n")

        for line in lines:
            stripped = line.strip()

            if not stripped:
                doc.add_paragraph()
                continue

            # Chapter heading: ## Chapter I — Title
            if stripped.startswith("## "):
                heading = doc.add_heading(stripped[3:], level=2)
                heading.alignment = WD_ALIGN_PARAGRAPH.LEFT
                for run in heading.runs:
                    run.font.color.rgb = RGBColor(0x2C, 0x3E, 0x50)

            # Story title: # Title
            elif stripped.startswith("# "):
                title = doc.add_heading(stripped[2:], level=1)
                title.alignment = WD_ALIGN_PARAGRAPH.CENTER
                for run in title.runs:
                    run.font.color.rgb = RGBColor(0x1A, 0x1A, 0x2E)

            # Section divider
            elif stripped in ("---", "==="):
                doc.add_paragraph()

            # Skip the header lines we add to novella.txt
            elif stripped.startswith("===") or stripped.startswith("Source recording"):
                continue

            # Normal prose paragraph
            else:
                para = doc.add_paragraph()
                para.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
                run = para.add_run(stripped)
                run.font.size = Pt(12)
                # Indent first line
                from docx.shared import Pt as DPt
                para.paragraph_format.first_line_indent = Inches(0.3)
                para.paragraph_format.space_after = Pt(4)

        doc.save(output_path)

    except ImportError:
        # python-docx not installed — write a plain text .docx fallback
        # (This should not happen if requirements are installed correctly)
        with open(output_path.replace(".docx", "_fallback.txt"), "w",
                  encoding="utf-8") as f:
            f.write(story_text)
        raise Exception(
            "python-docx is not installed. "
            "Run: pip install python-docx"
        )


# ══════════════════════════════════════════════════════════
# ENTRY POINT
# ══════════════════════════════════════════════════════════

if __name__ == "__main__":
    import webbrowser

    print("")
    print("=" * 50)
    print("  RPG Novella AI — Web Interface")
    print("=" * 50)
    print("")
    print("  Starting server...")
    print("  Opening browser at: http://localhost:5000")
    print("")
    print("  To stop the server: press Ctrl+C in this terminal")
    print("")

    # Open the browser after a short delay so the server
    # has time to start before the browser tries to connect
    def open_browser():
        time.sleep(1.5)
        webbrowser.open("http://localhost:5000")

    threading.Thread(target=open_browser, daemon=True).start()

    app.run(
        host="127.0.0.1",
        port=5000,
        debug=False,     # Keep False — debug mode breaks threading
        threaded=True,
    )