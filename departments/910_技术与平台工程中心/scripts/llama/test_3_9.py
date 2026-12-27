"""Test 3.9: Idle residency for 10 minutes on the SAME full-omni process (no restart).

Samples nvidia-smi and /health every 2 minutes (t=0,2,4,6,8,10 min).
"""
import json
import os
import subprocess
import sys
import time

import requests

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

BASE = "http://127.0.0.1:19080"
EXPECTED_PID = 24068
OUT_DIR = r"C:\Users\FX\AppData\Local\Temp\opencode\test_3_9"
RESULT_PATH = os.path.join(OUT_DIR, "result_3_9.json")
INTERVAL_S = 120
SAMPLES = 6  # t = 0, 2, 4, 6, 8, 10 min


def sample_gpu():
    cmd = ["nvidia-smi", "--query-gpu=memory.used,memory.total,power.draw,temperature.gpu,utilization.gpu",
           "--format=csv,noheader,nounits"]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    parts = [p.strip() for p in r.stdout.strip().splitlines()[0].split(",")]
    return {
        "memory_used_mib": float(parts[0]),
        "memory_total_mib": float(parts[1]),
        "power_w": float(parts[2]),
        "temperature_c": float(parts[3]),
        "gpu_util_pct": float(parts[4]),
    }


def process_alive():
    r = subprocess.run(["powershell", "-NoProfile", "-Command",
                        f"(Get-Process -Id {EXPECTED_PID} -ErrorAction SilentlyContinue) -ne $null"],
                       capture_output=True, text=True)
    return r.stdout.strip().lower() == "true"


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    rows = []
    t_start = time.time()
    print(f"Start idle test at {time.strftime('%Y-%m-%d %H:%M:%S')}, PID {EXPECTED_PID}", flush=True)
    print("pid_alive at start:", process_alive(), flush=True)

    for i in range(SAMPLES):
        target = t_start + i * INTERVAL_S
        if i > 0:
            wait = target - time.time()
            if wait > 0:
                time.sleep(wait)
        gpu = sample_gpu()
        try:
            hr = requests.get(BASE + "/health", timeout=5)
            health = {"status_code": hr.status_code, "body": hr.text[:150]}
        except Exception as e:
            health = {"status_code": None, "body": str(e)}
        row = {"sample": i, "minute": i * 2,
               "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
               "pid_alive": process_alive(), "health": health, "gpu": gpu}
        rows.append(row)
        print(json.dumps(row, ensure_ascii=False), flush=True)

    powers = [r["gpu"]["power_w"] for r in rows]
    temps = [r["gpu"]["temperature_c"] for r in rows]
    mems = [r["gpu"]["memory_used_mib"] for r in rows]
    result = {
        "expected_pid": EXPECTED_PID,
        "no_restart": True,
        "duration_minutes": (SAMPLES - 1) * 2,
        "samples": rows,
        "summary": {
            "power_min_w": min(powers), "power_max_w": max(powers),
            "temp_min_c": min(temps), "temp_max_c": max(temps),
            "memory_min_mib": min(mems), "memory_max_mib": max(mems),
            "memory_delta_mib": round(mems[-1] - mems[0], 1),
            "all_health_200": all(r["health"]["status_code"] == 200 for r in rows),
            "all_pid_alive": all(r["pid_alive"] for r in rows),
        },
    }
    result["pass"] = (result["summary"]["all_health_200"]
                      and result["summary"]["all_pid_alive"]
                      and max(powers) < 20.0
                      and (max(temps) - min(temps)) <= 5.0
                      and result["summary"]["memory_delta_mib"] <= 512.0)
    with open(RESULT_PATH, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print("PASS:", result["pass"], "Result saved:", RESULT_PATH, flush=True)


if __name__ == "__main__":
    main()
