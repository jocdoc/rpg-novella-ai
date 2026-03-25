# main.py
#
# PURPOSE:
#   This is the file you run to process a session.
#   It coordinates all the other files:
#     1. Records or loads audio
#     2. Transcribes speech to text
#     3. Rewrites as fantasy prose
#     4. Saves the output
#
# HOW TO USE:
#
#   Process a recording you already have:
#     python main.py --file "C:\Users\YourName\Documents\session1.wav"
#
#   Record live right now:
#     python main.py --record --duration 7200
#     (7200 seconds = 2 hours. Press Ctrl+C to stop early.)
#
#   Transcribe only, no story rewrite:
#     python main.py --file session.wav --skip_rewrite
#
#   Enable DM-only narration mode:
#     python main.py --file session.wav --dm_only
#
#   Use a more accurate speech model (slower):
#     python main.py --file session.wav --whisper_model small
#
#   Use a different AI writing model:
#     python main.py --file session.wav --model mistral
#
#   See your available microphones:
#     python main.py --list_devices


import argparse
import os
import sys
from datetime import datetime

from capture.record_audio import record_session, list_devices
from transcription.transcribe import (
    load_whisper_model,
    transcribe_audio,
    save_transcript,
)
from rewrite.fantasy_writer import rewrite_session, save_story
from utils.ollama_client import is_ollama_running, get_available_models


def make_output_folder():
    """
    Creates a new output folder with today's date and time
    so each session gets its own folder.
    Returns the path to the new folder.
    """
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    folder = os.path.join("data", "sessions", f"session_{timestamp}")
    os.makedirs(folder, exist_ok=True)
    return folder


def write_to_log(log_path, message):
    """Adds a line to the session log file."""
    folder = os.path.dirname(log_path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    with open(log_path, "a", encoding="utf-8") as f:
        time_now = datetime.now().strftime("%H:%M:%S")
        f.write(f"[{time_now}]  {message}\n")


def run_startup_checks(model_name, skip_rewrite):
    """
    Checks everything is in place before starting.
    Returns True if ready, False if something is wrong.
    """
    print("")
    print("=" * 55)
    print("  RPG Novella AI")
    print("=" * 55)
    print("")

    everything_ok = True

    # Only check Ollama if we're going to use it
    if not skip_rewrite:
        print("Checking AI engine (Ollama)...")

        if not is_ollama_running():
            print("  !! Ollama is not running.")
            print("     Look for the Ollama icon in your system tray")
            print("     (bottom-right near the clock) and click it.")
            print("     Or search Start for 'Ollama'.")
            everything_ok = False

        else:
            available = get_available_models()
            model_base = model_name.split(":")[0]
            model_found = any(model_base in m for m in available)

            if model_found:
                print(f"  OK  Ollama is running. Model '{model_name}' is ready.")
            else:
                print(f"  !! Model '{model_name}' is not downloaded.")
                if available:
                    print(f"     Models you have: {', '.join(available)}")
                print(f"     Run this to download it: ollama pull {model_name}")
                everything_ok = False

    print("")
    return everything_ok


def main():

    # Set up command line options
    parser = argparse.ArgumentParser(
        description="RPG Novella AI - Convert RPG sessions to fantasy prose"
    )

    # Input source (choose one)
    source = parser.add_mutually_exclusive_group()
    source.add_argument(
        "--file",
        type=str,
        help='Path to your audio file. Example: --file "C:\\session.wav"'
    )
    source.add_argument(
        "--record",
        action="store_true",
        help="Record from your microphone right now"
    )
    source.add_argument(
        "--list_devices",
        action="store_true",
        help="Show available microphones and exit"
    )

    # Recording settings
    parser.add_argument(
        "--duration",
        type=int,
        default=3600,
        help="How many seconds to record (default: 3600 = 1 hour)"
    )
    parser.add_argument(
        "--device_index",
        type=int,
        default=None,
        help="Which microphone to use (see --list_devices)"
    )

    # Processing settings
    parser.add_argument(
        "--whisper_model",
        type=str,
        default="base",
        choices=["tiny", "base", "small", "medium", "large-v3"],
        help="Speech accuracy level (default: base)"
    )
    parser.add_argument(
        "--model",
        type=str,
        default="llama3",
        help="AI writing model to use (default: llama3)"
    )
    parser.add_argument(
        "--language",
        type=str,
        default="en",
        help="Language of the recording (default: en)"
    )

    # Feature options
    parser.add_argument(
        "--dm_only",
        action="store_true",
        help="Focus on DM narration only"
    )
    parser.add_argument(
        "--skip_rewrite",
        action="store_true",
        help="Transcribe only, skip the story rewrite"
    )

    args = parser.parse_args()

    # Handle --list_devices
    if args.list_devices:
        list_devices()
        return

    # Make sure an input source was provided
    if not args.file and not args.record:
        print("")
        print("ERROR: You need to specify --file or --record.")
        print("")
        print("Examples:")
        print('  python main.py --file "C:\\Users\\YourName\\Documents\\session.wav"')
        print("  python main.py --record --duration 7200")
        print("  python main.py --list_devices")
        print("")
        sys.exit(1)

    # Run startup checks
    if not run_startup_checks(args.model, args.skip_rewrite):
        print("Please fix the issues above and run again.")
        print("See SETUP_GUIDE.txt for help.")
        sys.exit(1)

    # Create output folder for this session
    output_folder = make_output_folder()
    log_file      = os.path.join(output_folder, "run_log.txt")
    transcript_file = os.path.join(output_folder, "transcript.txt")
    story_file    = os.path.join(output_folder, "novella.txt")
    recorded_file = os.path.join(output_folder, "session_audio.wav")

    write_to_log(log_file, "Session started")
    write_to_log(log_file, f"Speech model: {args.whisper_model}")
    write_to_log(log_file, f"AI model: {args.model}")
    write_to_log(log_file, f"DM-only mode: {args.dm_only}")

    # --------------------------------------------------------
    # STEP 1: Get the audio
    # --------------------------------------------------------

    if args.file:
        # Using an existing file
        if not os.path.exists(args.file):
            print(f"ERROR: Cannot find the file:")
            print(f"  {args.file}")
            print("")
            print("Check the path is correct.")
            print("Tip: Hold Shift, right-click the file in Explorer,")
            print("and choose 'Copy as path' to get the exact path.")
            sys.exit(1)

        audio_file = args.file
        print(f"Using recording: {os.path.basename(audio_file)}")
        print("")
        write_to_log(log_file, f"Audio source: {audio_file}")

    else:
        # Record from microphone
        print("Starting microphone recording...")
        print("")

        result = record_session(
            output_path=recorded_file,
            duration_seconds=args.duration,
            device_index=args.device_index,
        )

        if not result:
            print("ERROR: Recording failed.")
            print("See the messages above for what went wrong.")
            sys.exit(1)

        audio_file = recorded_file
        write_to_log(log_file, f"Recorded audio: {audio_file}")

    # --------------------------------------------------------
    # STEP 2: Transcribe speech to text
    # --------------------------------------------------------

    print("Step 1 of 2: Transcribing speech...")
    print("-" * 40)

    whisper_model = load_whisper_model(args.whisper_model)

    if not whisper_model:
        print("ERROR: Could not load the speech model.")
        sys.exit(1)

    segments = transcribe_audio(
        audio_path=audio_file,
        model=whisper_model,
        language=args.language,
    )

    if not segments:
        print("ERROR: Transcription produced no output.")
        print("  The audio may be silent, corrupted, or in an unsupported format.")
        write_to_log(log_file, "FAILED: Transcription produced no output")
        sys.exit(1)

    save_transcript(segments, transcript_file)
    write_to_log(log_file, f"Transcription complete: {len(segments)} segments")

    # If skip_rewrite was requested, stop here
    if args.skip_rewrite:
        print("Transcription complete. Skipping story rewrite (--skip_rewrite).")
        print("")
        print("Output saved to:")
        print(f"  {output_folder}")
        return

    # --------------------------------------------------------
    # STEP 3: Rewrite as fantasy prose
    # --------------------------------------------------------

    print("Step 2 of 2: Writing fantasy story...")
    print("-" * 40)

    if args.dm_only:
        print("  DM-Only Narration Mode is ON")
        print("")

    result = rewrite_session(
        segments=segments,
        model=args.model,
        dm_only_mode=args.dm_only,
    )

    if not result["story"]:
        print("ERROR: The story rewrite produced no output.")
        print(f"  Your transcript was saved at: {transcript_file}")
        print("  You can still read the raw transcript.")
        write_to_log(log_file, "FAILED: Story rewrite produced no output")
        sys.exit(1)

    save_story(
        story_text=result["story"],
        output_path=story_file,
        audio_filename=audio_file,
        sections_done=result["sections_done"],
        sections_failed=result["sections_failed"],
    )

    write_to_log(log_file, (
        f"Rewrite complete: {result['sections_done']} sections done, "
        f"{result['sections_failed']} failed"
    ))
    write_to_log(log_file, "Session finished successfully")

    # --------------------------------------------------------
    # DONE - Show summary
    # --------------------------------------------------------

    print("=" * 55)
    print("  ALL DONE!")
    print("=" * 55)
    print("")
    print(f"Your files are in:")
    print(f"  {output_folder}")
    print("")
    print(f"  novella.txt    <- Your fantasy story")
    print(f"  transcript.txt <- The raw transcription")
    print(f"  run_log.txt    <- What the program did")
    print("")

    if result["sections_failed"] > 0:
        print(f"NOTE: {result['sections_failed']} section(s) failed to process.")
        print("  The story may have gaps. Check run_log.txt for details.")
        print("")

    print("Open novella.txt to read your story.")
    print("")


if __name__ == "__main__":
    main()