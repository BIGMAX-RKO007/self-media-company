"""translate_segments_llama.py

Utility for translating subtitle segments (or generic line‑by‑line text) using the local
llama.cpp server (Nemotron Bolt E4B) via the OpenAI compatible REST API.

The function is deliberately small – it receives a list of strings, batches them (max
`batch_size` lines per request), sends the request, and returns the translated list.

It is used by the P0‑4 workflow and can be imported by other services (e.g. the video‑subtitler
skill) as a drop‑in replacement for a remote LLM.
"""

import json
import urllib.request
from typing import List

# ---------------------------------------------------------------------------
# Configuration – edit only if you change the server location/port.
# ---------------------------------------------------------------------------
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8080  # Nemotron Bolt E4B
DEFAULT_MODEL = "local"
DEFAULT_TEMPERATURE = 0.2
DEFAULT_MAX_TOKENS = 2048
DEFAULT_BATCH_SIZE = 20  # number of lines per request (fits into context)


def _make_payload(lines: List[str]) -> dict:
    """Build the OpenAI‑compatible payload for a batch of source lines.

    The prompt instructs the model to translate each line and output only the translated
    line without any extra numbering or explanation.
    """
    # Build a concise instruction – we keep it short to preserve context budget.
    system_msg = {
        "role": "system",
        "content": "You are a subtitle translator. Translate each input line into Simplified Chinese (简体中文). Output only the translated line, no explanations."
    }
    user_msg = {
        "role": "user",
        "content": "\n".join(lines)
    }
    return {
        "model": DEFAULT_MODEL,
        "messages": [system_msg, user_msg],
        "temperature": DEFAULT_TEMPERATURE,
        "max_tokens": DEFAULT_MAX_TOKENS,
        "stream": False,
        "chat_template_kwargs": {"enable_thinking": False},
    }


def _call_server(payload: dict) -> List[str]:
    """POST the payload to the local llama‑server and return a list of translated lines.

    The server returns a single string where each line corresponds to the input line order.
    """
    url = f"http://{DEFAULT_HOST}:{DEFAULT_PORT}/v1/chat/completions"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = json.load(resp)
    # The model is expected to echo line‑by‑line translation.
    content = data["choices"][0]["message"].get("content", "")
    # Split on newline, keep empty lines (they map to silent pauses).
    return content.splitlines()


def translate_segments_llama(segments: List[str], *, batch_size: int = DEFAULT_BATCH_SIZE) -> List[str]:
    """Translate a list of text segments using the local Nemotron Bolt E4B model.

    Parameters
    ----------
    segments: List[str]
        Original source lines (e.g., subtitle lines). Order is preserved.
    batch_size: int, optional
        Number of lines sent per HTTP request. Must fit within the server's
        context window (`-c 8192`). The default of 20 works for typical subtitle
        batches.

    Returns
    -------
    List[str]
        Translated lines in the same order as the input.
    """
    if not segments:
        return []
    translated: List[str] = []
    for i in range(0, len(segments), batch_size):
        batch = segments[i : i + batch_size]
        payload = _make_payload(batch)
        batch_out = _call_server(payload)
        # Guard against mismatched line count – pad/truncate to original batch size.
        if len(batch_out) != len(batch):
            # Simple fallback: truncate or repeat last line.
            if len(batch_out) < len(batch):
                batch_out += [batch_out[-1]] * (len(batch) - len(batch_out))
            else:
                batch_out = batch_out[: len(batch)]
        translated.extend(batch_out)
    return translated

# ---------------------------------------------------------------------------
# Simple CLI for quick manual testing (not used by the P0‑4 automation).
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    import argparse, sys
    parser = argparse.ArgumentParser(description="Translate line‑by‑line text using local llama.")
    parser.add_argument("input", help="Path to a UTF‑8 text file with one source line per line.")
    parser.add_argument("output", help="Path to write translated lines (same order).")
    args = parser.parse_args()
    src = [ln.rstrip("\n") for ln in open(args.input, encoding="utf-8")]
    dst = translate_segments_llama(src)
    open(args.output, "w", encoding="utf-8").write("\n".join(dst))
    print(f"Translated {len(src)} lines → {args.output}")
