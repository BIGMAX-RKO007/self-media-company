from __future__ import annotations

import argparse
import json
import sys

from .service import run_job_sync


def main() -> int:
    parser = argparse.ArgumentParser(description="Run P0-5 subtitle translation + hardsub pipeline")
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument("--url", help="Video URL (YouTube/X/Twitter/direct URL)")
    src.add_argument("--path", help="Local video file path")
    parser.add_argument("--output-dir", default=None, help="Output directory (default: configured P05 output dir)")
    parser.add_argument("--engine", choices=["llamacpp", "omni", "whisper"], default=None,
                        help="Transcribe engine (default: configured llamacpp full-omni service; omni/whisper are fallbacks)")
    parser.add_argument("--json", action="store_true", help="Print final result as JSON")
    args = parser.parse_args()

    video_path = args.url or args.path
    try:
        result = run_job_sync(video_path=video_path, output_dir=args.output_dir, transcribe_engine=args.engine)
    except Exception as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        r = result["result"]
        print("P0-5 pipeline completed.")
        print(f"Job ID: {result['job_id']}")
        print(f"SRT:    {r['exported'].get('stable_srt_path')}")
        print(f"Video:  {r['exported'].get('stable_hardsub_path')}")
        print(f"Logs:   {r['artifacts'].get('job_dir')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
