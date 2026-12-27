"""Test 3.6: Omni single-step image (silent 1s audio + one frame, one decode).

Follows the verified Comni worker protocol:
  omni_init -> break -> update_session_config -> prefill(audio, image, text) -> decode
Standard chat and omni-stream modes must never be mixed on one server process.
"""
import json
import os
import sys
import time

import requests

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

BASE = "http://127.0.0.1:19080"
MODEL_DIR = r"C:\Users\FX\Models\MiniCPM-o-4_5-gguf"
FIXTURE_DIR = r"C:\Users\FX\AppData\Local\Temp\opencode\test_3_6"
OUTPUT_DIR = os.path.join(FIXTURE_DIR, "output")
RESULT_PATH = os.path.join(FIXTURE_DIR, "result_3_6.json")

VOICE_CLONE_PROMPT = "<|im_start|>system\nClone the voice in the provided audio prompt.\n<|audio_start|>"
ASSISTANT_PROMPT = (
    "<|audio_end|>Please assist users while maintaining this voice style. "
    "Please answer the user's questions seriously and in a high quality. "
    "Please chat with the user in a highly human-like and oral style. "
    "You are a helpful assistant developed by ModelBest: MiniCPM-Omni."
    "<|im_end|>\n<|im_start|>user\n"
)


def post(path, body, timeout=180):
    url = BASE + path
    t0 = time.time()
    r = requests.post(url, json=body, timeout=timeout,
                      proxies={"http": None, "https": None})
    dt = time.time() - t0
    print(f"POST {path} -> {r.status_code} ({dt:.2f}s)")
    if r.status_code != 200:
        print("  ERROR:", r.text[:1000])
        raise RuntimeError(f"{path} failed: {r.status_code} {r.text[:500]}")
    try:
        data = r.json()
    except ValueError:
        data = None
    if data is not None:
        print("  payload:", json.dumps(data, ensure_ascii=False)[:500])
    return r.text, data


def parse_sse(text):
    pieces = []
    events = []
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("data: "):
            continue
        ds = line[6:]
        if ds == "[DONE]":
            events.append("[DONE]")
            break
        try:
            ev = json.loads(ds)
        except ValueError:
            continue
        events.append(ev)
        c = ev.get("content") or ev.get("text") or ""
        if c:
            pieces.append(c)
        if ev.get("stop"):
            events.append("stop")
            break
    return "".join(pieces), events


def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    wav_path = os.path.join(FIXTURE_DIR, "silence_1s.wav")
    img_path = os.path.join(FIXTURE_DIR, "scene_house.png")
    assert os.path.isfile(wav_path) and os.path.isfile(img_path), "fixtures missing"

    report = {"fixtures": {"audio": wav_path, "image": img_path}, "steps": {}}

    # 0. health
    h = requests.get(BASE + "/health", timeout=5)
    print("GET /health ->", h.status_code, h.text[:200])
    assert h.status_code == 200

    # 1. omni_init (full components: LLM + APM + VPM + TTS + Token2Wav)
    init_body = {
        "media_type": 2,
        "use_tts": True,
        "duplex_mode": False,
        "model_dir": MODEL_DIR,
        "tts_bin_dir": os.path.join(MODEL_DIR, "tts"),
        "tts_gpu_layers": 100,
        "token2wav_device": "gpu:0",
        "output_dir": OUTPUT_DIR,
        "voice_clone_prompt": VOICE_CLONE_PROMPT,
        "assistant_prompt": ASSISTANT_PROMPT,
    }
    _, d = post("/v1/stream/omni_init", init_body, timeout=240)
    report["steps"]["omni_init"] = d

    # 2. break + update_session_config
    post("/v1/stream/break", {"reason": "session_config_change"}, timeout=30)
    cfg_body = {
        "media_type": 2,
        "duplex_mode": False,
        "voice_clone_prompt": VOICE_CLONE_PROMPT,
        "assistant_prompt": ASSISTANT_PROMPT,
    }
    _, d = post("/v1/stream/update_session_config", cfg_body, timeout=120)
    report["steps"]["update_session_config"] = d

    # 3. prefill: silence 1s audio + one frame + text instruction, cnt from 0
    items = [
        {"audio_path_prefix": wav_path, "img_path_prefix": "", "cnt": 0},
        {"audio_path_prefix": "", "img_path_prefix": img_path, "cnt": 1},
        {"audio_path_prefix": "", "img_path_prefix": "", "cnt": 2,
         "text": "Describe what you see in this image."},
    ]
    for item in items:
        post("/v1/stream/prefill", item, timeout=180)

    # 4. decode once
    t0 = time.time()
    text, events = post("/v1/stream/decode",
                        {"stream": True, "round_idx": 0, "length_penalty": 1.1},
                        timeout=300)
    decode_dt = time.time() - t0
    content, parsed = parse_sse(text)
    print(f"\nDECODED TEXT ({len(content)} chars, {decode_dt:.2f}s):\n{content}\n")
    print(f"SSE events: {len(parsed)}, last: {parsed[-3:] if parsed else []}")

    # 5. health after
    h2 = requests.get(BASE + "/health", timeout=5)
    print("POST-TEST /health ->", h2.status_code, h2.text[:200])
    wavs = []
    for root, _, files in os.walk(OUTPUT_DIR):
        for f in files:
            if f.lower().endswith(".wav"):
                p = os.path.join(root, f)
                wavs.append({"path": p, "bytes": os.path.getsize(p)})
    print("TTS wav files:", len(wavs))

    report.update({
        "decode_seconds": round(decode_dt, 2),
        "decoded_text": content,
        "sse_event_count": len(parsed),
        "health_after": h2.status_code,
        "tts_wav_count": len(wavs),
        "tts_wavs": wavs,
    })
    with open(RESULT_PATH, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print("Result saved:", RESULT_PATH)


if __name__ == "__main__":
    main()
