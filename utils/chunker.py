# utils/chunker.py
#
# PURPOSE:
#   Splits long transcripts into smaller pieces before
#   sending them to the AI for rewriting.
#
# WHY THIS IS NEEDED:
#   AI models have a memory limit. If you send them a
#   3-hour RPG session all at once, they either crash,
#   cut it off, or produce garbled output with no warning.
#
#   This module splits the transcript into safe-sized
#   pieces with a small overlap between them (so a scene
#   doesn't get cut off mid-sentence), then the rewriter
#   stitches them back together at the end.


# How many words to put in each chunk sent to the AI.
# 2000 words is safe for most local models.
# If you see output getting cut off, lower this to 1500.
# If you have a powerful computer with a large model, raise to 3000.
WORDS_PER_CHUNK = 2000

# How many words to repeat between chunks.
# This prevents scenes from cutting off abruptly.
OVERLAP_WORDS = 100


def split_into_chunks(segments, words_per_chunk=WORDS_PER_CHUNK,
                      overlap_words=OVERLAP_WORDS):
    """
    Splits transcript segments into chunks the AI can handle.

    segments : List of {"start", "end", "text"} from transcribe.py

    Returns a list of chunks, where each chunk looks like:
      {
        "chunk_number": 1,
        "total_chunks": 3,
        "text": "the transcript text for this chunk",
        "word_count": 1950
      }
    """

    if not segments:
        return []

    # Flatten all segments into one big list of words
    # Each word remembers which segment it came from
    all_words = []
    for segment_index, segment in enumerate(segments):
        words_in_segment = segment["text"].split()
        for word in words_in_segment:
            all_words.append((word, segment_index))

    total_words = len(all_words)

    if total_words == 0:
        return []

    # Build the chunks
    raw_chunks = []
    position = 0

    while position < total_words:
        # Calculate where this chunk ends
        end_position = min(position + words_per_chunk, total_words)

        # Get the words for this chunk
        chunk_words = all_words[position:end_position]
        chunk_text = " ".join(word for word, _ in chunk_words)

        raw_chunks.append({
            "text": chunk_text,
            "word_count": len(chunk_words),
        })

        # Move forward, but step back by overlap_words
        # so the next chunk has some context from this one
        position = end_position - overlap_words

        # Stop if we've reached the end
        if end_position >= total_words:
            break

        # Safety check to prevent infinite loop
        if position <= 0:
            break

    # Add position numbers to each chunk
    total_chunks = len(raw_chunks)
    final_chunks = []

    for i, chunk in enumerate(raw_chunks):
        final_chunks.append({
            "chunk_number": i + 1,
            "total_chunks": total_chunks,
            "text":         chunk["text"],
            "word_count":   chunk["word_count"],
        })

    if total_chunks > 1:
        print(f"  Long session detected: split into {total_chunks} parts")
        print(f"  ({total_words} total words, ~{words_per_chunk} words each)")
        print("")

    return final_chunks