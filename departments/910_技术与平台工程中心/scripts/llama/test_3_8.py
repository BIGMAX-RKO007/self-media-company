"""Test 3.8: Omni session reset & serial stability on the SAME full-omni process (no restart).

Step A: repeat omni_init (no restart) + single-step decode.
Step B: two consecutive full omni sessions (break -> update_session_config -> prefill -> decode).
All requests stay in omni mode; standard /v1/chat/completions is never called.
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
ROOT_OUT = r"C:\Users\FX\AppData\Local\Temp\opencode\test_3_8"
RESULT_PATH = os.path.join(ROOT_OUT, "result_3_8.json")

VOICE_CLONE_PROMPT = "<|im_start|>system\nClone the voice in the provided audio prompt.\n<|audio_start|>"
ASSISTANT_PROMPT = (
    "<|audio_end|>Please assist users while maintaining this voice style. "
    "Please answer the user's questions seriously and in a high quality. "
    "Please chat with the user in a highly human-like and oral style. "
    "You are a helpful assistant developed by ModelBest: MiniCPM-Omni."
    "<|im_end|>\n<|im_start|>user\n"
)

INIT_BODY_BASE = {
    "media_type": 2,
    "use_tts": True,
    "duplex_mode": False,
    "model_dir": MODEL_DIR,
    "tts_bin_dir": os.path.join(MODEL_DIR, "tts"),
    "tts_gpu_layers": 100,
    "token2wav_device": "gpu:0",
    "voice_clone_prompt": VOICE_CLONE_PROMPT,
    "assistant_prompt": ASSISTANT_PROMPT,
}
CFG_BODY = {
    "media_type": 2,
    "duplex_mode": False,
    "voice_clone_prompt": VOICE_CLONE_PROMPT,
    "assistant_prompt": ASSISTANT_PROMPT,
}


def post(path, body, timeout=180):
    t0 = time.time()
    r = requests.post(BASE + path, json=body, timeout=timeout,
                      proxies={"http": None, "https": None})
    dt = time.time() - t0
    print(f"POST {path} -> {r.status_code} ({dt:.2f}s)")
    if r.status_code != 200:
        print("  ERROR:", r.text[:800])
        raise RuntimeError(f"{path} failed: {r.status_code} {r.text[:400]}")
    try:
        data = r.json()
    except ValueError:
        data = None
    if data is not None:
        print("  payload:", json.dumps(data, ensure_ascii=False)[:300])
    return data


def parse_sse(text):
    pieces = []
    events = 0
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("data: "):
            continue
        ds = line[6:]
        if ds == "[DONE]":
            break
        try:
            ev = json.loads(ds)
        except ValueError:
            continue
        events += 1
        c = ev.get("content") or ev.get("text") or ""
        if c:
            pieces.append(c)
        if ev.get("stop"):
            break
    return "".join(pieces), events


def health():
    r = requests.get(BASE + "/health", timeout=5)
    print("GET /health ->", r.status_code, r.text[:150])
    return r.status_code


def run_round(name, output_dir, instruction, do_init=True, round_idx=0):
    """One complete omni session; returns dict of timings & text."""
    print(f"\n--- {name} ---")
    os.makedirs(output_dir, exist_ok=True)
    rec = {"name": name, "output_dir": output_dir}
    if do_init:
        body = dict(INIT_BODY_BASE, output_dir=output_dir)
        rec["omni_init"] = post("/v1/stream/omni_init", body, timeout=240)
    post("/v1/stream/break", {"reason": "session_config_change"}, timeout=30)
    rec["update_session_config"] = post("/v1/stream/update_session_config", CFG_BODY, timeout=120)

    wav = os.path.join(FIXTURE_DIR, "silence_1s.wav")
    img = os.path.join(FIXTURE_DIR, "scene_house.png")
    for item in (
        {"audio_path_prefix": wav, "img_path_prefix": "", "cnt": 0},
        {"audio_path_prefix": "", "img_path_prefix": img, "cnt": 1},
        {"audio_path_prefix": "", "img_path_prefix": "", "cnt": 2, "text": instruction},
    ):
        post("/v1/stream/prefill", item, timeout=180)

    t0 = time.time()
    r = requests.post(BASE + "/v1/stream/decode",
                      json={"stream": True, "round_idx": round_idx, "length_penalty": 1.1},
                      timeout=300, proxies={"http": None, "https": None})
    dt = time.time() - t0
    print(f"POST /v1/stream/decode -> {r.status_code} ({dt:.2f}s)")
    if r.status_code != 200:
        raise RuntimeError(f"decode failed: {r.status_code} {r.text[:400]}")
    text, evs = parse_sse(r.text)
    rec.update({"decode_seconds": round(dt, 2), "sse_events": evs, "text": text})
    print(f"TEXT ({len(text)} chars): {text[:500]}")
    rec["health_after"] = health()
    return rec


def main():
    os.makedirs(ROOT_OUT, exist_ok=True)
    report = {"no_restart": True, "rounds": []}
    assert health() == 200
    # Step A: repeat omni_init on the existing process, then single-step decode
    report["rounds"].append(run_round(
        "A_repeat_omni_init", os.path.join(ROOT_OUT, "round_A"),
        "Describe the image in one short sentence.", do_init=True, round_idx=0))
    # Step B: two consecutive full omni sessions (each with its own omni_init)
    report["rounds"].append(run_round(
        "B_session_1", os.path.join(ROOT_OUT, "round_B1"),
        "What color is the house in the image?", do_init=True, round_idx=0))
    report["rounds"].append(run_round(
        "B_session_2", os.path.join(ROOT_OUT, "round_B2"),
        "Is there a sun in the image?", do_init=True, round_idx=0))
    report["all_ok"] = all(
        r["health_after"] == 200 and len(r["text"]) > 0 for r in report["rounds"])
    with open(RESULT_PATH, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print("\nALL OK:", report["all_ok"], "Result saved:", RESULT_PATH)


if __name__ == "__main__":
    main()
