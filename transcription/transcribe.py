# transcription/transcribe.py
#
# PURPOSE:
#   Converts an audio file (speech) into text.
#   Uses a free AI model called Whisper that runs on your computer.
#   No internet connection needed after first setup.

import os
from faster_whisper import WhisperModel


def load_whisper_model(model_size="base"):
    """
    Loads the Whisper speech-to-text model.

    model_size options (from fastest to most accurate):
      "tiny"     - fastest, less accurate, good for testing
      "base"     - good balance, recommended starting point
      "small"    - more accurate, a bit slower
      "medium"   - very accurate, noticeably slower
      "large-v3" - most accurate, requires patience or a good GPU

    The first time you use a model size it downloads automatically.
    After that it is cached and loads instantly.
    """
    print(f"Loading speech-to-text model ({model_size})...")
    print("  First time using this model size will download it.")
    print("  After that it loads in seconds.")
    print("")

    try:
        # compute_type="int8" means it uses less memory
        # device="cpu" means it runs on your processor, no GPU needed
        model = WhisperModel(
            model_size,
            device="cpu",
            compute_type="int8"
        )
        print("  Speech model ready.")
        print("")
        return model

    except Exception as e:
        print(f"ERROR loading speech model: {e}")
        print("")
        print("Possible fixes:")
        print("  Run: pip install faster-whisper")
        return None


def transcribe_audio(audio_path, model, language="en"):
    """
    Converts an audio file to text.

    audio_path : Full path to your audio file
    model      : The loaded Whisper model (from load_whisper_model)
    language   : Language code. "en" for English.

    Returns a list of segments, where each segment looks like:
      {
        "start": 12.5,      <- when this was said (seconds from start)
        "end":   15.2,
        "text":  "We need to find the lost artifact"
      }

    Returns an empty list if something went wrong.
    """

    # Check the file exists
    if not os.path.exists(audio_path):
        print(f"ERROR: Audio file not found:")
        print(f"  {audio_path}")
        print("")
        print("Check the path is correct. In Windows, you can")
        print("hold Shift and right-click your file, then choose")
        print("'Copy as path' to get the exact path.")
        return []

    # Show file size so user knows what to expect
    file_size_bytes = os.path.getsize(audio_path)
    file_size_mb = file_size_bytes / (1024 * 1024)
    print(f"Transcribing audio file:")
    print(f"  {audio_path}")
    print(f"  File size: {file_size_mb:.1f} MB")
    print("")
    print("This may take several minutes for long recordings.")
    print("Please wait - the program is working...")
    print("")

    try:
        segments_generator, info = model.transcribe(
            audio_path,
            language=language,
            vad_filter=True,          # Skip silent sections automatically
            vad_parameters={
                "min_silence_duration_ms": 800
            },
            beam_size=5,
        )

        print(f"  Detected language: {info.language}")
        print("")

        # Collect all the segments
        segments = []
        segment_count = 0

        for segment in segments_generator:
            segments.append({
                "start": round(segment.start, 2),
                "end":   round(segment.end, 2),
                "text":  segment.text.strip(),
            })
            segment_count += 1

            # Show progress every 30 segments
            if segment_count % 30 == 0:
                minutes_done = int(segment.end // 60)
                print(f"  ...processed up to {minutes_done} minute mark")

        if not segments:
            print("WARNING: No speech was detected in the audio.")
            print("  Possible reasons:")
            print("  - The file is silent or nearly silent")
            print("  - The audio format is not supported")
            print("    (Try converting to WAV using Audacity)")
            return []

        # Summary
        total_words = sum(
            len(s["text"].split())
            for s in segments
        )
        total_minutes = segments[-1]["end"] / 60

        print(f"Transcription complete!")
        print(f"  {total_words} words from {total_minutes:.1f} minutes of audio")
        print("")

        return segments

    except Exception as e:
        print(f"ERROR during transcription: {e}")
        print("")

        if "ffmpeg" in str(e).lower() or "codec" in str(e).lower():
            print("This looks like an FFmpeg problem.")
            print("Make sure FFmpeg is installed and in your PATH.")
            print("See SETUP_GUIDE.txt Step 4 for instructions.")
        else:
            print("If this keeps happening, try:")
            print("  - Converting your audio to WAV format in Audacity")
            print("  - Using a smaller model: --whisper_model tiny")

        return []


def save_transcript(segments, output_path):
    """
    Saves the transcript to a readable text file.
    Each line shows a timestamp and what was said.
    """
    if not segments:
        return

    # Make sure the folder exists
    folder = os.path.dirname(output_path)
    if folder:
        os.makedirs(folder, exist_ok=True)

    try:
        with open(output_path, "w", encoding="utf-8") as f:
            f.write("RAW SESSION TRANSCRIPT\n")
            f.write("=" * 50 + "\n\n")

            for seg in segments:
                # Format timestamp as MM:SS
                total_seconds = int(seg["start"])
                minutes = total_seconds // 60
                seconds = total_seconds % 60
                timestamp = f"{minutes:02d}:{seconds:02d}"

                f.write(f"[{timestamp}]  {seg['text']}\n")

        print(f"Transcript saved to:")
        print(f"  {output_path}")
        print("")

    except Exception as e:
        print(f"ERROR saving transcript: {e}")