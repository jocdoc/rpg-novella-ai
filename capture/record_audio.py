# capture/record_audio.py
#
# PURPOSE:
#   Records audio directly from your microphone.
#   Only needed if you want to record live during a session.
#   If you already have a recording file, you don't need this.

import sounddevice as sd
import numpy as np
import os
import sys

SAMPLE_RATE = 16000   # Whisper works best at 16000
CHANNELS = 1          # Mono audio is all we need


def list_devices():
    """
    Prints all available microphone/audio input devices.
    Call this if you want to use a specific microphone.
    """
    print("")
    print("Available audio input devices:")
    print("-" * 45)

    try:
        devices = sd.query_devices()
        found_any = False

        for i, device in enumerate(devices):
            if device["max_input_channels"] > 0:
                print(f"  [{i}] {device['name']}")
                found_any = True

        if not found_any:
            print("  No input devices found.")
            print("  Check that your microphone is connected.")

    except Exception as e:
        print(f"  Could not list devices: {e}")

    print("-" * 45)
    print("To use a specific device, add:")
    print("  --device_index NUMBER")
    print("to your command.")
    print("")


def record_session(output_path, duration_seconds, device_index=None):
    """
    Records audio from the microphone and saves it as a WAV file.

    output_path     : Where to save the recording
    duration_seconds: How many seconds to record
    device_index    : Which microphone to use (None = default)

    Returns the path to the saved file, or None if it failed.
    """

    # Make sure the output folder exists
    output_folder = os.path.dirname(output_path)
    if output_folder:
        os.makedirs(output_folder, exist_ok=True)

    # Validate the device index if one was specified
    if device_index is not None:
        try:
            devices = sd.query_devices()
            if device_index >= len(devices):
                print(f"ERROR: Device number {device_index} does not exist.")
                print("Run with --list_devices to see available devices.")
                return None

            device = devices[device_index]
            if device["max_input_channels"] < 1:
                print(f"ERROR: Device [{device_index}] has no microphone input.")
                return None

        except Exception as e:
            print(f"ERROR checking audio device: {e}")
            return None

    print("")
    print(f"Recording for up to {duration_seconds} seconds.")
    print("Press Ctrl+C at any time to stop early.")
    print("")

    collected_frames = []

    def audio_callback(indata, frame_count, time_info, status):
        # Called automatically by sounddevice as audio comes in
        if status:
            # Print any warnings but keep going
            print(f"  Audio warning: {status}")
        collected_frames.append(indata.copy())

    try:
        # Open the microphone stream
        stream_settings = dict(
            samplerate=SAMPLE_RATE,
            channels=CHANNELS,
            dtype="float32",
            callback=audio_callback,
        )
        if device_index is not None:
            stream_settings["device"] = device_index

        with sd.InputStream(**stream_settings):
            print("Recording started...")
            try:
                # Sleep for the requested duration
                # Ctrl+C will interrupt this
                sd.sleep(duration_seconds * 1000)
            except KeyboardInterrupt:
                print("")
                print("Recording stopped early.")

    except sd.PortAudioError as e:
        print(f"ERROR: Microphone problem - {e}")
        print("Try running with --list_devices to see what is available.")
        return None

    except Exception as e:
        print(f"ERROR during recording: {e}")
        return None

    # Check we actually got something
    if not collected_frames:
        print("ERROR: No audio was captured.")
        print("Check that your microphone is plugged in and not muted.")
        return None

    # Join all the small chunks into one array
    audio_data = np.concatenate(collected_frames, axis=0)

    # Convert from float to 16-bit integer (standard WAV format)
    audio_int16 = (audio_data * 32767).astype(np.int16)

    # Save as WAV file using scipy
    try:
        from scipy.io.wavfile import write as write_wav
        write_wav(output_path, SAMPLE_RATE, audio_int16)
    except Exception as e:
        print(f"ERROR saving audio file: {e}")
        return None

    duration_recorded = len(audio_data) / SAMPLE_RATE
    minutes = int(duration_recorded // 60)
    seconds = int(duration_recorded % 60)
    print(f"Recording saved: {minutes}m {seconds}s of audio")
    print(f"File location: {output_path}")
    print("")

    return output_path