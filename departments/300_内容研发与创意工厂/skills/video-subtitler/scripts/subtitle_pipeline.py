"""
video-subtitler: Automated Video Download, Whisper Transcription, Ollama Translation, and NVENC Subtitle Burn Pipeline.
Optimized for OpenClaw on Windows with NVIDIA RTX GPU.
"""

import os
import sys
import re
import json
import argparse
import subprocess
import urllib.request
import urllib.parse
from pathlib import Path

# Force UTF-8 output on Windows
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

def log(msg: str):
    print(f"[*] {msg}", flush=True)

def error(msg: str):
    print(f"[!] ERROR: {msg}", file=sys.stderr, flush=True)

def format_timestamp(seconds: float) -> str:
    hrs = int(seconds // 3600)
    mins = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    msecs = int(round((seconds - int(seconds)) * 1000))
    if msecs >= 1000:
        secs += 1
        msecs -= 1000
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{msecs:03d}"

def download_video(url: str, output_dir: Path) -> Path:
    # Check if this video has already been downloaded
    id_cmd = [sys.executable, "-m", "yt_dlp", "--get-filename", "-o", "%(id)s", "--no-playlist", url]
    res_id = subprocess.run(id_cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    video_id = res_id.stdout.strip().split("\n")[-1].strip() if res_id.returncode == 0 else ""
    if video_id:
        expected_path = output_dir / f"download_{video_id}.mp4"
        if expected_path.exists() and expected_path.stat().st_size > 1024 * 100:
            log(f"Video already cached locally: {expected_path.name}")
            return expected_path

    log(f"Downloading video from {url}...")
    template = str(output_dir / "download_%(id)s.%(ext)s")
    cmd = [
        sys.executable, "-m", "yt_dlp",
        "-f", "bv*+ba/b",
        "--merge-output-format", "mp4",
        "-o", template,
        "--no-playlist",
        url
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if res.returncode != 0:
        log("Retrying download with generic format...")
        cmd[4] = "best"
        res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if res.returncode != 0:
            raise RuntimeError(f"yt-dlp failed: {res.stderr}")

    if video_id and (output_dir / f"download_{video_id}.mp4").exists():
        downloaded = output_dir / f"download_{video_id}.mp4"
    else:
        mp4_files = [p for p in output_dir.glob("download_*.mp4") if "_subtitled" not in p.name]
        if not mp4_files:
            raise FileNotFoundError("Could not find downloaded MP4 video file.")
        mp4_files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        downloaded = mp4_files[0]

    log(f"Downloaded: {downloaded.name} ({downloaded.stat().st_size / 1024 / 1024:.2f} MB)")
    return downloaded

def extract_audio(video_path: Path, output_audio: Path):
    log("Extracting 16kHz mono audio...")
    cmd = [
        "ffmpeg", "-y",
        "-i", str(video_path),
        "-vn",
        "-ar", "16000",
        "-ac", "1",
        "-c:a", "libmp3lame",
        "-q:a", "4",
        str(output_audio)
    ]
    subprocess.run(cmd, check=True, capture_output=True, text=True, encoding="utf-8", errors="replace")
    log(f"Audio extracted: {output_audio.name} ({output_audio.stat().st_size / 1024:.1f} KB)")

def transcribe_audio(audio_path: Path):
    log("Transcribing with Faster-Whisper (base)...")
    from faster_whisper import WhisperModel
    model = WhisperModel("base", device="cpu", compute_type="int8")
    segments_gen, info = model.transcribe(str(audio_path), beam_size=5, vad_filter=True)
    segments = []
    idx = 1
    for s in segments_gen:
        text = s.text.strip()
        if text:
            segments.append({
                "id": idx,
                "start": s.start,
                "end": s.end,
                "text": text
            })
            idx += 1
    log(f"Detected language: '{info.language}' (prob: {info.language_probability:.2f}), total segments: {len(segments)}")
    return segments, info.language

def normalize_target_lang(target_lang: str):
    """Normalize user input language string to human-readable target name and clean file tag."""
    t = str(target_lang or "").strip().lower()
    # Support menu shorthand codes like 1A, A1, B2, 3A, etc.
    if ("1" in t or "zh" in t) and ("a" in t or "video" in t):
        return "中文", "zh"
    elif ("2" in t or "en" in t) and ("a" in t or "video" in t):
        return "English", "en"
    elif ("3" in t or "ja" in t) and ("a" in t or "video" in t):
        return "日本語", "ja"
    elif ("4" in t or "bilingual" in t) and ("a" in t or "video" in t):
        return "中英双语", "bilingual"
    elif t in ["zh", "chinese", "中文", "汉语", "普通话", "国语", "1", "[1]"]:
        return "中文", "zh"
    elif t in ["ja", "jp", "japanese", "日文", "日语", "日本語", "3", "[3]"]:
        return "日本語", "ja"
    elif t in ["en", "english", "英文", "英语", "原声", "纯英文", "2", "[2]"]:
        return "English", "en"
    elif t in ["fr", "french", "法语", "法文", "français"]:
        return "法语 (French)", "fr"
    elif t in ["de", "german", "德语", "德文", "deutsch"]:
        return "德语 (German)", "de"
    elif t in ["es", "spanish", "西班牙语", "西班牙文", "español"]:
        return "西班牙语 (Spanish)", "es"
    elif t in ["ko", "korean", "韩语", "韩文", "韩国语", "한국어"]:
        return "韩语 (Korean)", "ko"
    elif t in ["ru", "russian", "俄语", "俄文", "русский"]:
        return "俄语 (Russian)", "ru"
    elif t in ["bilingual", "双语", "中英双语", "中英对照", "4", "[4]"]:
        return "中英双语", "bilingual"
    else:
        clean_tag = re.sub(r"[^a-zA-Z0-9]", "", t)[:10] or "sub"
        return target_lang, clean_tag

def translate_segments_ollama(segments: list, model_name: str = "lfm3-omni", target_lang: str = "zh") -> dict:
    lang_display, _ = normalize_target_lang(target_lang)
    log(f"Translating {len(segments)} segments to {lang_display} using Ollama ({model_name})...")
    lines = [f"{s['id']}. {s['text']}" for s in segments]
    prompt_text = (
        f"你是一个专业的影视剧字幕翻译大师。请将以下英文字幕逐句翻译成地道、流畅、传神的【{lang_display}】。\n"
        f"严格要求：必须逐行输出，保持原本的数字序号，格式为'编号. 翻译文本'，不要输出任何其他说明解释、问候语或多余标签。\n\n"
        + "\n".join(lines)
    )
    url = "http://127.0.0.1:11434/api/generate"
    data = {
        "model": model_name,
        "prompt": prompt_text,
        "stream": False,
        "options": {
            "temperature": 0.2
        }
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(data).encode("utf-8"),
        headers={"Content-Type": "application/json"}
    )
    trans_map = {}
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            res = json.loads(resp.read().decode("utf-8"))
            raw_text = res.get("response", "")
            for line in raw_text.split("\n"):
                m = re.match(r"^\s*(\d+)[\.、:\s]+(.*)$", line.strip())
                if m:
                    idx = int(m.group(1))
                    val = m.group(2).strip()
                    val = re.sub(r"^(?:日本語|中文|法语|德语|韩语|西语|翻译|Translation|French|German|Japanese|Chinese)[:：\s]*", "", val).strip()
                    trans_map[idx] = val
        log(f"Successfully translated {len(trans_map)} / {len(segments)} lines.")
    except Exception as e:
        error(f"Ollama translation failed: {e}. Will fall back to original text.")
    return trans_map

def write_srt(segments, text_map: dict, output_srt: Path, bilingual: bool = False):
    srt_entries = []
    for seg in segments:
        idx = seg["id"]
        start_ts = format_timestamp(seg["start"])
        end_ts = format_timestamp(seg["end"])
        main_text = text_map.get(idx, seg["text"])
        if bilingual:
            text = f"{main_text}\n{seg['text']}"
        else:
            text = main_text
        srt_entries.append(f"{idx}\n{start_ts} --> {end_ts}\n{text}\n")
    with open(output_srt, "w", encoding="utf-8-sig") as f:
        f.write("\n".join(srt_entries))
    log(f"SRT written: {output_srt.name}")

def burn_subtitles(video_path: Path, srt_path: Path, output_video: Path, font_name: str = "Microsoft YaHei"):
    log(f"Burning subtitles using FFmpeg (Font: {font_name}, NVENC accelerated)...")
    srt_filename = srt_path.name
    style = f"FontName={font_name},FontSize=17,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BorderStyle=1,Outline=1.8,Shadow=0,MarginV=28"
    vf_filter = f"subtitles={srt_filename}:force_style='{style}'"
    cmd = [
        "ffmpeg", "-y",
        "-i", str(video_path.resolve()),
        "-vf", vf_filter,
        "-c:v", "h264_nvenc",
        "-preset", "p5",
        "-cq", "20",
        "-c:a", "copy",
        str(output_video.name)
    ]
    cur_dir = os.getcwd()
    os.chdir(srt_path.parent)
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if res.returncode != 0:
            log("NVENC failed, falling back to libx264 CPU encoding...")
            cmd[cmd.index("h264_nvenc")] = "libx264"
            cmd[cmd.index("-preset")] = "-preset"
            cmd[cmd.index("p5")] = "fast"
            cmd[cmd.index("-cq")] = "-crf"
            res = subprocess.run(cmd, check=True, capture_output=True, text=True, encoding="utf-8", errors="replace")
    finally:
        os.chdir(cur_dir)
    log(f"Burn complete: {output_video.name} ({output_video.stat().st_size / 1024 / 1024:.2f} MB)")

def process_video(
    url: str = None,
    input_path: str = None,
    output_dir: str = r"C:\Users\FX\Videos",
    language: str = "zh",
    bilingual: bool = False,
    mode: str = "video",
    font: str = "Microsoft YaHei"
) -> dict:
    """Core deterministic subtitling pipeline."""
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Download or locate video
    if url:
        video_path = download_video(url, out_dir)
    elif input_path:
        video_path = Path(input_path).resolve()
        if not video_path.exists():
            raise FileNotFoundError(f"Input file not found: {video_path}")
    else:
        raise ValueError("Must provide either url or input_path")

    clean_stem = video_path.stem.split("_subtitled")[0].split("_zh")[0].split("_en")[0].split("_ja")[0].split("_bilingual")[0].split("_fr")[0].split("_de")[0]
    candidate_source = out_dir / f"{clean_stem}.mp4"
    if candidate_source.exists():
        source_video = candidate_source
    elif (video_path.parent / f"{clean_stem}.mp4").exists():
        source_video = video_path.parent / f"{clean_stem}.mp4"
    else:
        source_video = video_path

    audio_path = out_dir / f"{clean_stem}_audio.mp3"

    # 2. Extract Audio
    if not audio_path.exists():
        extract_audio(source_video, audio_path)

    if mode in ["audio", "audio_only", "mp3"]:
        log(f"Audio-only mode complete: {audio_path.name}")
        return {
            "status": "success",
            "audio_path": str(audio_path.resolve()),
            "mode": "audio_only",
            "size_mb": round(audio_path.stat().st_size / 1024 / 1024, 2)
        }

    lang_display, tag = normalize_target_lang(language)
    if bilingual or tag == "bilingual":
        tag = "bilingual"
        lang_display = "中英双语"

    srt_path = out_dir / f"{clean_stem}_{tag}.srt"
    output_video = out_dir / f"{clean_stem}_{tag}_subtitled.mp4"

    # 3. Transcribe
    segments, detected_lang = transcribe_audio(audio_path)

    # 4. Translation
    if tag == "en" and detected_lang in ["en", "english"]:
        log("Original audio is English, English subtitles requested: using original Whisper transcription.")
        text_map = {s["id"]: s["text"] for s in segments}
    elif detected_lang == tag:
        log(f"Audio language '{detected_lang}' matches target language '{tag}', skipping translation.")
        text_map = {s["id"]: s["text"] for s in segments}
    else:
        text_map = translate_segments_ollama(segments, target_lang=lang_display)

    # 5. Write SRT
    write_srt(segments, text_map, srt_path, bilingual=(tag == "bilingual"))

    if mode in ["srt", "srt_only"]:
        log(f"SRT-only mode complete: {srt_path.name}")
        return {
            "status": "success",
            "srt_path": str(srt_path.resolve()),
            "audio_path": str(audio_path.resolve()),
            "segments_count": len(segments),
            "source_language": detected_lang,
            "language_mode": tag,
            "mode": "srt_only"
        }

    # 6. Burn Subtitles
    burn_subtitles(source_video, srt_path, output_video, font_name=font)

    result = {
        "status": "success",
        "video_path": str(output_video.resolve()),
        "srt_path": str(srt_path.resolve()),
        "audio_path": str(audio_path.resolve()),
        "segments_count": len(segments),
        "source_language": detected_lang,
        "language_mode": tag,
        "mode": "video",
        "size_mb": round(output_video.stat().st_size / 1024 / 1024, 2)
    }
    return result

def main():
    parser = argparse.ArgumentParser(description="Automated Video Subtitler")
    parser.add_argument("--url", help="URL of video to download and process")
    parser.add_argument("--input", help="Local video file path")
    parser.add_argument("--output-dir", default=r"C:\Users\FX\Videos", help="Output directory")
    parser.add_argument("--font", default="Microsoft YaHei", help="Subtitle font name")
    parser.add_argument("--lang", default="zh", choices=["zh", "en", "ja", "original"], help="Subtitle language")
    parser.add_argument("--bilingual", action="store_true", help="Generate bilingual subtitles")
    parser.add_argument("--json", action="store_true", help="Output in JSON")
    args = parser.parse_args()

    res = process_video(
        url=args.url,
        input_path=args.input,
        output_dir=args.output_dir,
        language=args.lang,
        bilingual=args.bilingual,
        font=args.font
    )

    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        if res["language_mode"] == "ja":
            lang_str = "日文字幕"
        elif res["language_mode"] == "en":
            lang_str = "纯英文字幕"
        elif res["language_mode"] == "bilingual":
            lang_str = "双语字幕"
        else:
            lang_str = "中文字幕"
        print("\n" + "="*50)
        print(f"🎉 压制完成！带{lang_str}高清成品已生成：")
        print(f"📁 视频路径: {res['video_path']}")
        print(f"📄 字幕路径: {res['srt_path']}")
        print(f"📊 识别语种: {res['source_language']} | 模式: {res['language_mode']} | 共 {res['segments_count']} 句对白 | 大小: {res['size_mb']} MB")
        print("="*50)

if __name__ == "__main__":
    main()
