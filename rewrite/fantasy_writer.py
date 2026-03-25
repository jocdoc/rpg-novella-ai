# rewrite/fantasy_writer.py
#
# PURPOSE:
#   Takes the transcript and rewrites it as high fantasy prose.
#   This is the creative heart of the program.
#
# HOW TO TUNE THE OUTPUT:
#   The prompts below tell the AI exactly what to do.
#   After your first few sessions, read PROMPT_GUIDE.txt
#   to learn how to adjust them for better results.


import os
from utils.chunker import split_into_chunks
from utils.ollama_client import send_to_ollama


# ==========================================================
# THE REWRITE PROMPT
# This is what gets sent to the AI for each section.
# It tells the AI what kind of writer it is and what rules
# to follow when rewriting your RPG session.
#
# You can edit the text inside the triple quotes to
# change the style. See PROMPT_GUIDE.txt for guidance.
# ==========================================================

REWRITE_PROMPT = """You are a professional fantasy novelist ghostwriting a high-fantasy story.

Rewrite the following RPG session transcript excerpt as flowing, polished fantasy prose.

STRICT RULES:
- Write in third-person narrative perspective
- High fantasy tone: vivid, immersive, and literary but easy to read
- Target reading level: high school (around Grade 10)
- REMOVE completely: dice rolls, rule references, numbers like "roll a d20" or
  "nat 20" or "what is my AC", filler words like "uh" "um" "like" "you know",
  out-of-character comments, side conversations about rules, table laughter,
  and any discussion of game mechanics
- KEEP: character actions, spoken dialogue (convert to prose), plot events,
  dramatic moments, descriptions of places, character decisions and emotions
- Turn player dialogue into narrative prose or clean quoted dialogue
- Do NOT invent new events that were not in the transcript
- Do NOT add chapter headings yet
- Write this as one continuous piece - this is Part {chunk_number} of {total_chunks}

TRANSCRIPT SECTION (Part {chunk_number} of {total_chunks}):
{transcript_text}

FANTASY PROSE:"""


# ==========================================================
# DM-ONLY NARRATION MODE ADDITION
# Added to the prompt when the user enables --dm_only
# ==========================================================

DM_ONLY_ADDITION = """
SPECIAL INSTRUCTION - DM NARRATION MODE:
- Treat the Dungeon Master's words as the authoritative
  description of what happens in the world
- Player dialogue should only appear as brief action summaries
- Cut player banter and table chatter almost entirely
- Only include player speech if it directly moves the story forward"""


# ==========================================================
# SYNTHESIS PROMPT
# After all sections are rewritten, this prompt is used
# to stitch them together into one smooth document.
# ==========================================================

SYNTHESIS_PROMPT = """You are a professional fantasy novelist and editor.

Below are {total_chunks} sections of a fantasy story. They were written
separately from different parts of an RPG session recording, so there
may be some repeated content where the sections join together.

Your job:
1. Read all sections carefully
2. Remove any repeated content where sections overlap
3. Smooth out the joins so the story flows naturally from start to finish
4. Make sure character names and descriptions are consistent throughout
5. Add a story title at the very top (format: # Title Here)
6. If the story is long enough, break it into 2-4 chapters
   (format: ## Chapter I - Title Here)
7. Do NOT add new plot events - only edit for flow and consistency

STORY SECTIONS:
{all_sections}

FINAL STORY:"""


def rewrite_session(segments, model="llama3", dm_only_mode=False):
    """
    Takes the transcript segments and returns a fantasy story.

    segments    : List of transcript segments from transcribe.py
    model       : Which AI model to use
    dm_only_mode: If True, focuses on DM narration only

    Returns a dictionary with:
      "story"           : The finished fantasy prose
      "sections_done"   : How many sections were processed
      "sections_failed" : How many sections had errors
      "raw_sections"    : The individual section outputs (for debugging)
    """

    print("Starting fantasy rewrite...")
    print("")

    # Split the transcript into manageable chunks
    chunks = split_into_chunks(segments)

    if not chunks:
        print("ERROR: Nothing to rewrite.")
        print("  Check that the transcription step produced output.")
        return {
            "story": "",
            "sections_done": 0,
            "sections_failed": 0,
            "raw_sections": []
        }

    section_outputs = []
    failed_count = 0

    # Process each chunk
    for chunk in chunks:
        num = chunk["chunk_number"]
        total = chunk["total_chunks"]
        words = chunk["word_count"]

        print(f"  Rewriting Part {num} of {total} ({words} words)...")

        # Build the prompt for this chunk
        prompt = REWRITE_PROMPT.format(
            chunk_number=num,
            total_chunks=total,
            transcript_text=chunk["text"],
        )

        # Add DM-only instructions if that mode is on
        if dm_only_mode:
            prompt = prompt + DM_ONLY_ADDITION

        # Send to the AI
        result = send_to_ollama(
            prompt=prompt,
            model=model,
            temperature=0.72
        )

        if result:
            section_outputs.append(result)
            word_count_out = len(result.split())
            print(f"    Done - {word_count_out} words written")
        else:
            print(f"    Part {num} failed - skipping this section")
            failed_count += 1

    # Check if anything came out
    if not section_outputs:
        print("")
        print("ERROR: All sections failed. No story was generated.")
        print("  Check that Ollama is running and the model is downloaded.")
        return {
            "story": "",
            "sections_done": 0,
            "sections_failed": failed_count,
            "raw_sections": []
        }

    # If there was only one chunk, no stitching needed
    if len(section_outputs) == 1:
        print("")
        print("Single section - no stitching needed.")
        final_story = section_outputs[0]

    else:
        # Stitch multiple sections together
        print("")
        print(f"Stitching {len(section_outputs)} sections into one story...")

        # Join sections with a clear separator for the synthesis prompt
        joined = "\n\n--- SECTION BREAK ---\n\n".join(section_outputs)

        synthesis_prompt = SYNTHESIS_PROMPT.format(
            total_chunks=len(section_outputs),
            all_sections=joined,
        )

        final_story = send_to_ollama(
            prompt=synthesis_prompt,
            model=model,
            temperature=0.5  # Lower temp for editing pass
        )

        # If stitching failed, just join them with a divider line
        if not final_story:
            print("  Stitching failed - joining sections directly.")
            final_story = "\n\n---\n\n".join(section_outputs)

    print("")
    print(f"Fantasy rewrite complete!")
    print(f"  Sections processed: {len(section_outputs)}")
    if failed_count > 0:
        print(f"  Sections failed: {failed_count}")
    print("")

    return {
        "story":           final_story,
        "sections_done":   len(section_outputs),
        "sections_failed": failed_count,
        "raw_sections":    section_outputs,
    }


def save_story(story_text, output_path, audio_filename="",
               sections_done=0, sections_failed=0):
    """
    Saves the finished story to a text file.

    story_text      : The finished fantasy prose
    output_path     : Where to save it
    audio_filename  : The original recording name (for the header)
    sections_done   : How many sections were processed
    sections_failed : How many sections failed
    """

    folder = os.path.dirname(output_path)
    if folder:
        os.makedirs(folder, exist_ok=True)

    try:
        with open(output_path, "w", encoding="utf-8") as f:

            # Write a simple information header
            f.write("=" * 55 + "\n")
            f.write("RPG NOVELLA AI - Generated Story\n")
            if audio_filename:
                short_name = os.path.basename(audio_filename)
                f.write(f"Source recording: {short_name}\n")
            if sections_done:
                f.write(f"Sections processed: {sections_done}\n")
            if sections_failed > 0:
                f.write(f"WARNING: {sections_failed} section(s) failed\n")
                f.write("The story may have gaps in those sections.\n")
            f.write("=" * 55 + "\n\n")

            f.write(story_text)

        print(f"Story saved to:")
        print(f"  {output_path}")
        print("")

    except Exception as e:
        print(f"ERROR saving story: {e}")