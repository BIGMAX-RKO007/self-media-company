"""burn_hardsub.py

Burns an external .srt subtitle file into the video as hard subtitles
(N8 in the P0-5 n8n pipeline), by calling ffmpeg's subtitles filter.

Why a Python wrapper instead of a raw ffmpeg command in n8n:
  On Windows the subtitles filter needs the SRT path escaped
  (drive colon, backslashes, quotes). Passing a Chinese-character
  project path through shell quoting is fragile. This script copies
  the SRT to a temp dir under an ASCII name and runs ffmpeg with
  cwd=temp + relative filename "sub.srt", which avoids all escaping.

Usage:
  python burn_hardsub.py --video <in.mp4> --srt <subtitles.srt> --out <out.mp4>
"""
import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

FONT_SIZE = 22


def main() -> int:
    ap = argparse.ArgumentParser(description="Burn SRT hard subtitles into video (P0-5 N8)")
    ap.add_argument("--video", required=True, help="input video path")
    ap.add_argument("--srt", required=True, help="input .srt subtitle path")
    ap.add_argument("--out", required=True, help="output burned-in video path")
    args = ap.parse_args()

    video = Path(args.video)
    srt = Path(args.srt)
    out = Path(args.out)
    for p in (video, srt):
        if not p.exists():
            print(f"Error: {p} not found.")
            return 1
    out.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="hardsub_") as td:
        # ASCII temp copy; ffmpeg runs with cwd=td and a relative filter path.
        shutil.copy(srt, Path(td) / "sub.srt")
        vf = (
            "subtitles=sub.srt:force_style="
            f"'Fontsize={FONT_SIZE},PrimaryColour=&H00FFFFFF,"
            f"OutlineColour=&H00000000,BorderStyle=3,Alignment=2,MarginV=18'"
        )
        cmd = [
            "ffmpeg", "-y", "-i", str(video),
            "-vf", vf,
            "-c:a", "copy", str(out),
        ]
        print("Running:", " ".join(cmd), f"(cwd={td})")
        res = subprocess.run(cmd, cwd=td, capture_output=True, text=True,
                             encoding="utf-8", errors="replace")
        if res.returncode != 0:
            print(res.stderr[-2000:])
            print("FAILED: ffmpeg hard-subtitle burn failed.")
            return 1

    if not out.exists() or out.stat().st_size == 0:
        print(f"Error: output not produced: {out}")
        return 1
    print(f"SUCCESS: hard-subtitled video -> {out} ({out.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
