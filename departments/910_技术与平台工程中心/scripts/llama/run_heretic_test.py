"""Orchestrator script for starting llama-server with heretic Gemma4 multimodal model,
running vision smoke tests, recording metrics, and shutting down cleanly.
"""
import os
import subprocess
import sys
import time
import urllib.request
import json
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

def main():
    base = Path(r"C:\Users\FX\Software\llama.cpp\b13409")
    server_exe = base / "cpu" / "llama-server.exe"
    model = base / "models" / "gemma-4-E4B-it-ultra-uncensored-heretic-Q4_K_M.gguf"
    mmproj = base / "models" / "gemma-4-E4B-it-mmproj-BF16.gguf"
    
    logs_dir = base / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    out_f = open(logs_dir / "heretic.log", "w", encoding="utf-8")
    err_f = open(logs_dir / "heretic.err.log", "w", encoding="utf-8")

    cmd = [
        str(server_exe),
        "-m", str(model),
        "--mmproj", str(mmproj),
        "--host", "127.0.0.1",
        "--port", "8080",
        "-c", "8192",
        "-t", "8",
        "--temp", "0.2"
    ]

    print(f"Starting llama-server: {' '.join(cmd)}")
    p = subprocess.Popen(cmd, cwd=str(base), stdout=out_f, stderr=err_f)
    print(f"Server PID: {p.pid}")

    ok = False
    try:
        print("Waiting for server health check...")
        for i in range(45):
            time.sleep(2)
            try:
                req = urllib.request.urlopen("http://127.0.0.1:8080/health", timeout=3)
                if req.status == 200:
                    ok = True
                    print(f"Server healthy after {(i+1)*2}s")
                    break
            except Exception:
                pass
            print(f"[{i+1}/45] Waiting...")

        if not ok:
            print("ERROR: Server failed to start or pass health check.")
            return 1

        # Run vision test script
        test_script = Path("project/departments/910_技术与平台工程中心/scripts/llama/vision_test.py")
        img_dir = Path("project/departments/910_技术与平台工程中心/tests/images")
        out_json = Path("project/departments/910_技术与平台工程中心/tests/heretic_vision_results.json")

        print(f"Running vision test script: {test_script}")
        t0 = time.time()
        res = subprocess.run(
            [sys.executable, str(test_script), "--img-dir", str(img_dir), "--out", str(out_json)],
            capture_output=True, text=True, encoding="utf-8", timeout=300
        )
        elapsed = time.time() - t0
        print(f"Vision test finished in {elapsed:.1f}s, returncode={res.returncode}")
        print("STDOUT:\n", res.stdout)
        if res.stderr:
            print("STDERR:\n", res.stderr)

        if res.returncode == 0 and out_json.exists():
            print("SUCCESS: Results saved to", out_json)
            data = json.loads(out_json.read_text(encoding="utf-8"))
            print(json.dumps(data, ensure_ascii=False, indent=2))
        else:
            print("WARNING: Vision test did not complete successfully.")

    finally:
        print("Stopping llama-server...")
        p.terminate()
        try:
            p.wait(timeout=5)
        except subprocess.TimeoutExpired:
            p.kill()
        out_f.close()
        err_f.close()
        print("Server stopped.")

    return 0

if __name__ == "__main__":
    sys.exit(main())
