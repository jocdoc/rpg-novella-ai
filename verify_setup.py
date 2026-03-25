# verify_setup.py
#
# PURPOSE:
#   Checks that everything is installed correctly before
#   you run your first session. Run this first.
#
# HOW TO RUN:
#   In the VS Code terminal, type:
#     python verify_setup.py
#   Then press Enter.

import sys
import os
import subprocess


def section(title):
    print("\n" + title)
    print("-" * 40)


def check(label, passed, fix=None):
    icon = "  OK  " if passed else "  !!  "
    print(f"{icon} {label}")
    if not passed and fix:
        for line in fix:
            print(f"        {line}")
    return passed


def main():
    print("")
    print("=" * 50)
    print("  RPG Novella AI - Setup Check")
    print("=" * 50)

    all_critical_ok = True

    # ----------------------------------------------------------
    # Python version
    # ----------------------------------------------------------
    section("Python")
    v = sys.version_info
    py_ok = (v.major == 3 and v.minor >= 11)
    check(
        f"Python {v.major}.{v.minor} installed",
        py_ok,
        fix=[
            "Need Python 3.11 or newer.",
            "Download from: https://www.python.org/downloads/",
            "IMPORTANT: Check 'Add Python to PATH' during install."
        ]
    )
    if not py_ok:
        all_critical_ok = False

    # ----------------------------------------------------------
    # Required libraries
    # ----------------------------------------------------------
    section("Python Libraries (required)")

    libraries = [
        ("faster_whisper",  "faster-whisper",  True),
        ("sounddevice",     "sounddevice",      True),
        ("numpy",           "numpy",            True),
        ("scipy",           "scipy",            True),
        ("requests",        "requests",         True),
    ]

    for import_name, pip_name, required in libraries:
        try:
            __import__(import_name)
            check(f"{pip_name}", True)
        except ImportError:
            check(
                f"{pip_name}  (NOT INSTALLED)",
                False,
                fix=[f"Fix: pip install {pip_name}"]
            )
            if required:
                all_critical_ok = False

    # ----------------------------------------------------------
    # Ollama
    # ----------------------------------------------------------
    section("Ollama AI Engine (required)")

    ollama_ok = False
    try:
        import requests
        response = requests.get(
            "http://localhost:11434/api/tags",
            timeout=5
        )
        if response.status_code == 200:
            data = response.json()
            models = [m["name"] for m in data.get("models", [])]
            ollama_ok = True
            check("Ollama is running", True)

            if models:
                model_list = ", ".join(models)
                check(f"Models available: {model_list}", True)

                has_good_model = any(
                    name in m
                    for m in models
                    for name in ["llama3", "mistral", "gemma"]
                )
                if not has_good_model:
                    check(
                        "Recommended model (llama3) not found",
                        False,
                        fix=["In the terminal, run: ollama pull llama3"]
                    )
                    all_critical_ok = False
            else:
                check(
                    "No AI models downloaded yet",
                    False,
                    fix=[
                        "In the terminal, run: ollama pull llama3",
                        "This downloads ~4GB and takes a few minutes."
                    ]
                )
                all_critical_ok = False
    except Exception:
        check(
            "Ollama is not running",
            False,
            fix=[
                "Look for the Ollama icon in your system tray",
                "(bottom-right of screen, near the clock).",
                "If not there, search for Ollama in your Start menu.",
                "Download from: https://ollama.com/download"
            ]
        )
        all_critical_ok = False

    # ----------------------------------------------------------
    # FFmpeg
    # ----------------------------------------------------------
    section("FFmpeg (needed for MP3 and M4A files)")

    try:
        result = subprocess.run(
            ["ffmpeg", "-version"],
            capture_output=True,
            text=True,
            timeout=5
        )
        if result.returncode == 0:
            first_line = result.stdout.split("\n")[0]
            check(f"FFmpeg found: {first_line}", True)
        else:
            check(
                "FFmpeg not responding correctly",
                False,
                fix=["Try reinstalling from: https://www.gyan.dev/ffmpeg/builds/"]
            )
    except FileNotFoundError:
        check(
            "FFmpeg not found",
            False,
            fix=[
                "WAV files will still work without this.",
                "For MP3/M4A support:",
                "1. Download from https://www.gyan.dev/ffmpeg/builds/",
                "2. Extract to C:\\ffmpeg",
                "3. Add C:\\ffmpeg\\...\\bin to your system PATH",
                "4. Fully close and reopen VS Code",
                "See SETUP_GUIDE.txt Step 4 for detailed instructions."
            ]
        )

    # ----------------------------------------------------------
    # Audio devices
    # ----------------------------------------------------------
    section("Microphone / Audio Input")

    try:
        import sounddevice as sd
        devices = sd.query_devices()
        input_devices = [
            d for d in devices
            if d["max_input_channels"] > 0
        ]

        if input_devices:
            check(
                f"{len(input_devices)} audio input device(s) found",
                True
            )
            print("")
            print("  Your audio devices:")
            for i, device in enumerate(input_devices[:6]):
                try:
                    default_input = sd.default.device[0]
                except Exception:
                    default_input = -1
                marker = " <-- default" if i == default_input else ""
                print(f"    [{i}] {device['name']}{marker}")
        else:
            check(
                "No audio input devices found",
                False,
                fix=["Check that your microphone is plugged in."]
            )
    except Exception as e:
        check(
            f"Could not check audio devices: {e}",
            False
        )

    # ----------------------------------------------------------
    # Output folders
    # ----------------------------------------------------------
    section("Output Folders")

    folders = [
        os.path.join("data", "sessions"),
    ]
    for folder in folders:
        os.makedirs(folder, exist_ok=True)
    check("data\\sessions folder is ready", True)

    # ----------------------------------------------------------
    # Final result
    # ----------------------------------------------------------
    print("")
    print("=" * 50)

    if all_critical_ok:
        print("")
        print("  ALL CHECKS PASSED")
        print("  You are ready to process your first session.")
        print("")
        print("  To process a recording, run:")
        print('  python main.py --file "C:\\path\\to\\your\\session.wav"')
        print("")
        print("  Replace the path with the actual location")
        print("  of your audio file.")
    else:
        print("")
        print("  SOME ITEMS NEED ATTENTION")
        print("  Fix the items marked !! above,")
        print("  then run this check again.")
        print("")
        print("  See SETUP_GUIDE.txt for detailed instructions.")

    print("=" * 50)
    print("")


if __name__ == "__main__":
    main()