# utils/ollama_client.py
#
# PURPOSE:
#   Sends text to the Ollama AI and gets the rewritten
#   fantasy prose back.
#
# WHY NOT subprocess:
#   An earlier version of this code used a Windows command
#   to call Ollama. This caused silent failures and freezes.
#   This version talks to Ollama through its web API instead,
#   which is reliable, shows real errors, and works on all
#   Windows versions.

import requests

# Where Ollama listens on your computer
OLLAMA_ADDRESS = "http://localhost:11434"

# How long to wait for a response before giving up (seconds)
# Long sessions need more time, so this is set generously
TIMEOUT_SECONDS = 300  # 5 minutes


def is_ollama_running():
    """
    Checks whether Ollama is currently running.
    Returns True if yes, False if not.
    """
    try:
        response = requests.get(
            f"{OLLAMA_ADDRESS}/api/tags",
            timeout=5
        )
        return response.status_code == 200
    except Exception:
        return False


def get_available_models():
    """
    Returns a list of AI model names that are downloaded
    and ready to use in Ollama.
    """
    try:
        response = requests.get(
            f"{OLLAMA_ADDRESS}/api/tags",
            timeout=5
        )
        if response.status_code == 200:
            models = response.json().get("models", [])
            return [m["name"] for m in models]
    except Exception:
        pass
    return []


def send_to_ollama(prompt, model="llama3", temperature=0.7):
    """
    Sends a prompt to the AI and returns the response.

    prompt      : The full text instruction + content to rewrite
    model       : Which AI model to use (default: llama3)
    temperature : How creative the AI is.
                  0.7 is good for fantasy writing.
                  Lower = more predictable.
                  Higher = more varied but sometimes rambling.

    Returns the AI's response as a string.
    Returns an empty string if something went wrong.
    """

    # Check Ollama is running before we try
    if not is_ollama_running():
        print("")
        print("ERROR: Ollama is not running.")
        print("  Look for the Ollama icon in your system tray")
        print("  (bottom-right of screen, near the clock).")
        print("  Click it to start Ollama, then try again.")
        print("  If it is not there, search Start for 'Ollama'.")
        print("  Download: https://ollama.com/download")
        print("")
        return ""

    # Build the request
    request_data = {
        "model":  model,
        "prompt": prompt,
        "stream": False,
        "options": {
            "temperature": temperature,
            "num_predict": 4096,
        }
    }

    try:
        response = requests.post(
            f"{OLLAMA_ADDRESS}/api/generate",
            json=request_data,
            timeout=TIMEOUT_SECONDS
        )

        # Handle model not found
        if response.status_code == 404:
            available = get_available_models()
            print("")
            print(f"ERROR: Model '{model}' is not downloaded.")
            if available:
                print(f"  Models you have: {', '.join(available)}")
            print(f"  To download it, run: ollama pull {model}")
            print("")
            return ""

        # Handle other errors
        if response.status_code != 200:
            print(f"ERROR: Ollama returned an error (code {response.status_code})")
            print(f"  Details: {response.text[:300]}")
            return ""

        # Extract the response text
        result_text = response.json().get("response", "").strip()

        if not result_text:
            print("WARNING: The AI returned an empty response for this section.")
            print("  This can happen if the text was too long.")
            print("  Try using --whisper_model tiny to get shorter transcripts.")

        return result_text

    except requests.exceptions.Timeout:
        print("")
        print(f"ERROR: The AI took longer than {TIMEOUT_SECONDS} seconds.")
        print("  This section may be too long for your computer.")
        print("  Try adding --model mistral to use a faster model.")
        print("")
        return ""

    except requests.exceptions.ConnectionError:
        print("")
        print("ERROR: Lost connection to Ollama.")
        print("  Make sure Ollama is still running and try again.")
        print("")
        return ""

    except Exception as e:
        print(f"ERROR communicating with Ollama: {e}")
        return ""