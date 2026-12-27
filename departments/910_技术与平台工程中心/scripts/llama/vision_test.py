"""Vision smoke test for a multimodal GGUF via local llama-server.

Generates deterministic synthetic images (text card + shapes), sends them as
OpenAI-style image_url data URLs, and records raw answers + timing.
"""
import argparse
import base64
import io
import json
import sys
import time
import urllib.request
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def make_images(out_dir: Path) -> dict:
    from PIL import Image, ImageDraw, ImageFont

    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        font = ImageFont.load_default(size=44)
        font_small = ImageFont.load_default(size=30)
    except TypeError:
        font = ImageFont.load_default()
        font_small = font

    # Image 1: text card
    img = Image.new("RGB", (900, 420), (24, 24, 32))
    d = ImageDraw.Draw(img)
    d.text((50, 60), "FLASH SALE", fill=(255, 220, 80), font=font)
    d.text((50, 140), "$49.99", fill=(255, 255, 255), font=font)
    d.text((50, 230), "Ends at midnight tonight", fill=(200, 220, 255), font=font_small)
    d.text((50, 300), "No hidden fees", fill=(180, 255, 180), font=font_small)
    p1 = out_dir / "img_textcard.png"
    img.save(p1)

    # Image 2: shapes (3 red circles, 2 blue squares, 1 green triangle)
    img2 = Image.new("RGB", (900, 420), (255, 255, 255))
    d2 = ImageDraw.Draw(img2)
    for i, x in enumerate([80, 260, 440]):
        d2.ellipse([x, 60, x + 130, 190], fill=(220, 40, 40))
    for x in [620, 780]:
        d2.rectangle([x, 60, x + 110, 170], fill=(40, 80, 220))
    d2.polygon([(300, 250), (430, 380), (170, 380)], fill=(30, 170, 80))
    d2.text((620, 270), "3 red circles\n2 blue squares\n1 green triangle", fill=(0, 0, 0), font=font_small)
    p2 = out_dir / "img_shapes.png"
    img2.save(p2)

    return {
        "textcard": {"path": str(p1), "expected_text": ["FLASH SALE", "$49.99", "midnight", "hidden fees"]},
        "shapes": {"path": str(p2), "expected": "3 red circles, 2 blue squares, 1 green triangle"},
    }


def ask(base_url: str, image_path: str, prompt: str, timeout: float = 300) -> dict:
    data_url = "data:image/png;base64," + base64.b64encode(Path(image_path).read_bytes()).decode()
    payload = {
        "model": "local",
        "messages": [{
            "role": "user",
            "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": data_url}},
            ],
        }],
        "temperature": 0.2,
        "stream": False,
        "max_tokens": 512,
        "cache_prompt": False,
        "chat_template_kwargs": {"enable_thinking": False},
    }
    req = urllib.request.Request(base_url + "/v1/chat/completions",
                                 data=json.dumps(payload).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return {"elapsed_sec": round(time.time() - t0, 2),
            "content": data["choices"][0]["message"].get("content", ""),
            "usage": data.get("usage", {})}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", default="http://127.0.0.1:8080")
    ap.add_argument("--img-dir", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    images = make_images(Path(args.img_dir))
    tests = [
        ("textcard", "Read all the text in this image exactly, line by line. Output only the text."),
        ("shapes", "Describe the shapes and colors in this image. Count each shape type."),
    ]
    results = {"images": images, "answers": []}
    for key, prompt in tests:
        r = ask(args.base_url, images[key]["path"], prompt)
        r["image"] = key
        r["prompt"] = prompt
        results["answers"].append(r)
        print(f"[{key}] {r['elapsed_sec']}s content={r['content'][:300]!r}")
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
