---
name: minicpm-o-llamacpp-deploy
description: "Deploy and call MiniCPM-o 4.5 via llama.cpp (Comni/llama.cpp-omni CUDA server) on Windows. Use when: starting/stopping the Comni llama-server, transcribing audio windows, translating with the omni model, calling /v1/chat/completions or /v1/stream/* endpoints, debugging crashes/garbage output/timeouts in this stack, or building upstream llama.cpp with CUDA on Windows. Also use whenever the user mentions Comni, llama.cpp-omni, MiniCPM-o GGUF deployment, or the P0-5 omni engine. Verified on RTX 5060 Ti 16GB, Windows 11, driver 617.42."
---

# MiniCPM-o 4.5 llama.cpp Deployment (Windows, NVIDIA)

Verified environment and protocol for running MiniCPM-o 4.5 GGUF via the Comni-bundled
llama.cpp-omni CUDA server on this machine. Follow the sequences below exactly;
deviations caused every incident in the project history (see migration plan doc).

## Assets (outside repo, never commit)

- GGUF set: `C:\Users\FX\Models\MiniCPM-o-4_5-gguf\`
  - LLM: `MiniCPM-o-4_5-Q4_K_M.gguf` (4.68 GB) — default; Q8_0 (8.11 GB) if quality needed
  - `audio/MiniCPM-o-4_5-audio-F16.gguf`, `vision/MiniCPM-o-4_5-vision-F16.gguf`
  - `tts/MiniCPM-o-4_5-tts-F16.gguf`, `tts/MiniCPM-o-4_5-projector-F16.gguf`
  - `token2wav-gguf/` (encoder, flow_matching, flow_extra, hifigan2, prompt_cache)
- Server binary: `C:\Users\FX\Software\llama.cpp\Comni\_internal\resources\build\bin\Release\llama-server.exe`
  - `--version` prints `version: 74 (4d28373)` — this is the tc-mb llama.cpp-omni fork, NOT upstream stock llama.cpp.
- Upstream comparison binary: `C:\Users\FX\Software\llama.cpp\upstream-b13642\llama-server.exe` (build 13642, commit b580dc116)
- Self-built upstream: `C:\Users\FX\Software\llama.cpp\omni-src\build-cuda\bin\llama-server.exe`

## Launch (standard mode profile)

```
llama-server.exe -m <Q4_K_M.gguf> --mmproj <vision-F16.gguf> ^
  --host 127.0.0.1 --port 19080 -ngl 99 -c 8192 --temp 0.7 ^
  --repeat-penalty 1.05 --reasoning-budget 0
```

Notes:
- The `--mmproj <audio>` launch argument is a no-op in this build (log shows only the
  vision clip loads). Audio module loads via `omni_init` from `model_dir`. Do not
  waste time toggling it; it also correlates with nothing (tested).
- Poll `GET /health` until `{"status":"ok","engine":"comni"}` (~5-25 s).
- Idle baseline: ~8.2 GB VRAM, ~11 W, ~33 C. Full omni mount after `omni_init`: ~13 GB VRAM.

## Standard interface rules (`/v1/chat/completions`)

These rules are load-bearing. Every incident traced back to breaking one:

1. **Always send `"cache_prompt": false`.** Without it, alternating request types
   (text -> image -> text ...) crashes the fork server process (slot prefix-cache
   reuse conflicts with multimodal token insertion; ucrtbase fastfail).
   Verified fix: 2 full alternating cycles stable. Issue: tc-mb/llama.cpp-omni#205.
2. **Text**: works, ~69 tok/s. Thinking tokens consume most of the budget and
   `--reasoning-budget 0` / `enable_thinking:false` do NOT stop it on this template.
   Set `max_tokens` generously (1024+) and read `message.content` (thinking lands
   in `reasoning_content`).
3. **Image**: use data URL (`data:image/jpeg;base64,...`), small images (640px).
   Local file paths are rejected (`Invalid image_url.url value`).
4. **Audio: unsupported on this interface.** Always 500
   `audio input is not supported - hint: ... you may need to provide the mmproj`,
   regardless of mmproj arguments. Do not retry variations; use the omni stream
   protocol below for audio.

## Omni stream protocol (audio/image batch transcription)

This is the ONLY working audio path. Sequence matters; skipping steps causes
garbage-loop output (repetitive token 5417) or deadlocks.

1. `POST /v1/stream/omni_init` — must include prompts, e.g. (duplex=false, en):
   - `media_type: 2`, `use_tts: true`, `duplex_mode: false`
   - `model_dir`, `tts_bin_dir: <model_dir>/tts`, `tts_gpu_layers: 100`,
     `token2wav_device: "gpu:0"`, `output_dir`
   - `voice_clone_prompt`: `<|im_start|>system\nClone the voice in the provided audio prompt.\n<|audio_start|>`
   - `assistant_prompt`: `<|audio_end|>Please assist users while maintaining this voice style. Please answer the user's questions seriously and in a high quality. Please chat with the user in a highly human-like and oral style. You are a helpful assistant developed by ModelBest: MiniCPM-Omni.<|im_end|>\n<|im_start|>user\n`
   - (duplex=true prompts differ: assistant_prompt is just `<|audio_end|><|im_end|>\n`.)
2. `POST /v1/stream/break` `{"reason": "session_config_change"}`
3. `POST /v1/stream/update_session_config` — same prompts, `media_type: 2`,
   `duplex_mode: false`. Optional sampling keys: `listen_prob_scale`,
   `force_listen_count`, `max_new_speak_tokens_per_chunk`, `tts_temperature`.
4. Prefill per content item, `cnt` starting at **0**, incrementing per item.
   Audio and instruction text are **separate** prefill calls:
   - audio: `{"audio_path_prefix": "<full wav path>", "img_path_prefix": "", "cnt": 0}`
   - text: `{"audio_path_prefix": "", "img_path_prefix": "", "cnt": 1, "text": "<instruction>"}`
   - image: `{"audio_path_prefix": "", "img_path_prefix": "<full jpg path>", "cnt": N}`
5. Decode: `POST /v1/stream/decode` `{"stream": true, "round_idx": 0, "length_penalty": 1.1}`
   Collect SSE `data:` lines; text is in `content` (also check `text`); stop at `[DONE]`/`stop`.
6. TTS wav files land in `<output_dir>/round_000/tts_wav/`.

Verified reference result: 10 s English window -> correct verbatim transcript in ~1.7 s decode.

### Duplex vs simplex

- **Simplex (`duplex_mode:false`)**: batch-friendly. Prefill all items, decode once. Use this for transcription/translation jobs.
- **Duplex (`duplex_mode:true`)**: realtime conversation semantics. Requires concurrent
  prefill feeding while decode streams; a synchronous prefill->decode client deadlocks
  (server waits for next chunk, client waits for stream end). Do not use for batch jobs.

### Mode switching

- Never mix standard chat and omni-stream sessions on one process without restart:
  `omni_init` clears KV and the next standard request can abort
  (`pos_min == -1` assert at server.cpp:3821). The official worker restarts the
  whole server process on mode switch — do the same.

## Troubleshooting quick table

| Symptom | Cause | Fix |
|---|---|---|
| Process dies when request type alternates | Cross-request prefix cache reuse (fork bug, #205) | `cache_prompt:false` on every standard request |
| Decode output is `nbspbspbsp...` loop (token 5417) | Missing prompts/session config/instruction prefill | Follow omni protocol above exactly |
| Decode/prefill hangs forever | Duplex mode with synchronous client | Use simplex for batch; duplex needs concurrent feed+consume threads |
| 500 `audio input is not supported` | Standard interface has no audio path | Use omni stream protocol |
| 500 `Invalid image_url.url value` | Local path not allowed | Use base64 data URL |
| Empty `content`, long `reasoning_content` | Thinking eats `max_tokens` | Raise `max_tokens` (1024+); read `content` after think |
| Crash right after mode switch | Stale KV/slot state across modes | Restart server process between modes |
| TTS KV exhausted (`n_past_tts=8192`, prefill_with_emb_tts failed) | Garbage loop generated thousands of tokens | Fix prompts/protocol; restart to clear TTS KV |

## Windows CUDA build of upstream llama.cpp (fallback / comparison)

Known-good recipe (verified, build 367/367):
- Install VS BuildTools 2022 (VCTools + CMake components) and CUDA Toolkit 12.8 via winget.
- Junction without spaces: `mklink /J C:\cuda128 "C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v12.8"`.
- Configure inside vcvars environment with Ninja (MSBuild generator fails:
  `CudaToolkitDir` empty). Use a .cmd that calls vcvarsall then:
  `cmake -S . -B build-cuda -G Ninja -DGGML_CUDA=ON -DCMAKE_BUILD_TYPE=Release -DCMAKE_CUDA_ARCHITECTURES=120a-real`
  with `CUDA_PATH=C:\cuda128` and `-DCUDA_CUDART=C:\cuda128\lib\x64\cudart.lib`.
- Explicit sm120 arch (`120a-real`): CMake native detection fails to see the 5060 Ti.
- PATH pollution by MinGW (WinLibs) hijacks assembler/host compiler; vcvarsall + explicit MSVC host compiler avoids it.
- Official prebuilt alternative: ggml-org nightly releases (b13642+) ship
  `llama-b13642-bin-win-cuda-13.5-x64.zip` (230 MB) and a 12.4 variant.
  The 12.4 build predates sm120; prefer 13.5 (needs driver CUDA 13.x support). The `v1.2.0`
  tagged release itself ships no Windows binaries.

## PyTorch fallback path (previous engine, keep for reference)

Env: `C:\Users\FX\Software\minicpm-o-gpu-env\.venv` (torch 2.8.0+cu128, transformers 4.51.0,
gptqmodel 4.2.5, optimum 1.25.1). Known requirements:
- `torch._dynamo.config.disable = True` (no Triton on Windows; eager GPTQ backend).
- Patch `optimum.gptq.utils.BLOCK_PATTERNS` with `"llm.model.layers"` before loading.
- Pass `num_beams=1` (model default is 3 -> 3x slower).
- Tokenizers must stay `0.21.4`; gptqmodel deps pinned: `logbar==0.0.4`,
  `tokenicer==0.0.5`, `device-smi==0.4.1`, `random_word==1.0.13` (`--no-build-isolation` install).
- Scripts: `p05-workflow/p05_workflow/omni_transcribe.py` / `omni_translate.py` (pipeline engine `omni`).
