from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import os
import shutil
import subprocess
import sys


def _env(name: str, default: str) -> str:
    value = os.getenv(name)
    return value if value not in (None, "") else default


def _default_mybusiness_root() -> str:
    """Derive myBusiness root from this project's department location.

    p05-workflow is owned by 910 and lives at
    <myBusiness>/departments/<dept>/scripts/p05-workflow, so walk upward
    to the myBusiness folder instead of hardcoding an absolute path.
    """
    for parent in Path(__file__).resolve().parents:
        if parent.name.lower() == "mybusiness":
            return str(parent)
    return r"C:\Users\FX\Projects\myBusiness"


@dataclass(frozen=True)
class Settings:
    project_root: Path = Path(__file__).resolve().parents[1]
    mybusiness_root: Path = Path(_env("P05_MYBUSINESS_ROOT", _default_mybusiness_root()))
    llama_url: str = _env("P05_LLAMA_URL", "http://127.0.0.1:8080/v1/chat/completions")
    jobs_dir: Path = Path(_env("P05_JOBS_DIR", str(Path(__file__).resolve().parents[1] / "data" / "jobs")))
    whisper_model: str = _env("P05_WHISPER_MODEL", "small")
    whisper_compute_type: str = _env("P05_WHISPER_COMPUTE_TYPE", "int8")
    # Perception engine: "llamacpp" (MiniCPM-o full-omni HTTP service, default target),
    # "omni" (PyTorch GPU venv, fallback), or "whisper" (legacy fallback).
    transcribe_engine: str = _env("P05_TRANSCRIBE_ENGINE", "llamacpp")
    omni_window: float = float(_env("P05_OMNI_WINDOW", "10"))
    # Pinned MiniCPM-o 4.5 llama.cpp CUDA full-omni service (stage 3B).
    llamacpp_base_url: str = _env("P05_LLAMACPP_BASE_URL", "http://127.0.0.1:19080")
    llamacpp_model_dir: str = _env("P05_LLAMACPP_MODEL_DIR", r"C:\Users\FX\Models\MiniCPM-o-4_5-gguf")
    llamacpp_model_file: str = _env("P05_LLAMACPP_MODEL_FILE", "MiniCPM-o-4_5-Q4_K_M.gguf")

    @property
    def python_exe(self) -> str:
        """Python used to run helper scripts. Prefer env override, then system python with faster-whisper, then current venv."""
        override = os.getenv("P05_PYTHON_EXE")
        if override:
            return override
        candidates: list[str] = []
        # prefer mise python (likely has faster-whisper installed in user/site context on this machine)
        for name in ("python", "python3"):
            found = shutil.which(name)
            if found:
                candidates.append(found)
        # also try mise install path
        mise_py = Path.home() / "AppData/Local/mise/installs/python/3.12.15/python.exe"
        if mise_py.exists():
            candidates.insert(0, str(mise_py))
        # de-dup preserve order
        seen=set(); uniq=[]
        for c in candidates:
            k=c.lower()
            if k in seen: continue
            seen.add(k); uniq.append(c)
        for exe in uniq:
            try:
                r = subprocess.run([exe, "-c", "import faster_whisper"], capture_output=True, text=True, timeout=10)
                if r.returncode == 0:
                    return exe
            except Exception:
                continue
        return sys.executable
    batch_size: int = int(_env("P05_BATCH_SIZE", "20"))
    poll_interval_sec: float = float(_env("P05_POLL_INTERVAL_SEC", "2.0"))

    def _find_script(self, filename: str, preferred_parts: tuple[str, ...] = ()) -> Path:
        env_key = "P05_SCRIPT_" + filename.upper().replace(".", "_").replace("-", "_")
        override = os.getenv(env_key)
        if override:
            return Path(override)

        base = self.mybusiness_root / "departments"
        matches = [p for p in base.rglob(filename) if p.is_file()]
        if not matches:
            raise FileNotFoundError(f"Cannot find {filename} under {base}")
        if preferred_parts:
            for part in preferred_parts:
                for m in matches:
                    if part in str(m):
                        return m
        return sorted(matches, key=lambda x: str(x).lower())[0]

    @property
    def download_script(self) -> Path:
        return self._find_script("download_video.py", ("910", "scripts"))

    @property
    def detect_script(self) -> Path:
        return self._find_script("detect_url_source.py", ("910", "scripts"))

    @property
    def whisper_script(self) -> Path:
        return self._find_script("whisper_transcribe.py", ("llama", "910"))

    @property
    def omni_python(self) -> str:
        """Python of the dedicated MiniCPM-o GPU env (has torch/transformers/gptqmodel)."""
        override = os.getenv("P05_OMNI_PYTHON")
        if override:
            return override
        candidate = Path.home() / "Software" / "minicpm-o-gpu-env" / ".venv" / "Scripts" / "python.exe"
        if candidate.exists():
            return str(candidate)
        return self.python_exe

    @property
    def omni_script(self) -> Path:
        return Path(__file__).resolve().parent / "omni_transcribe.py"

    @property
    def omni_translate_script(self) -> Path:
        return Path(__file__).resolve().parent / "omni_translate.py"

    @property
    def omni_model(self) -> str:
        return _env("P05_OMNI_MODEL", r"C:\Users\FX\Models\MiniCPM-o-4_5-GPTQ")

    @property
    def llama_start_script(self) -> Path:
        return self._find_script("start-llama.ps1", ("llama", "910"))

    @property
    def llamacpp_health_url(self) -> str:
        return self.llamacpp_base_url.rstrip("/") + "/health"

    @property
    def llamacpp_start_script(self) -> Path:
        return self._find_script("start-llama-omni.ps1", ("llama", "910"))

    @property
    def llamacpp_model_path(self) -> Path:
        return Path(self.llamacpp_model_dir) / self.llamacpp_model_file

    @property
    def preprocess_script(self) -> Path:
        return self._find_script("preprocess_segments.py", ("llama", "910"))

    @property
    def burn_script(self) -> Path:
        return self._find_script("burn_hardsub.py", ("300", "scripts"))

    @property
    def default_output_dir(self) -> Path:
        env = os.getenv("P05_OUTPUT_DIR")
        if env:
            return Path(env)
        # Derive from 300 dept script location when possible.
        try:
            burn = self.burn_script
            candidate = burn.parent.parent / "tests" / "outputs"
            return candidate
        except Exception:
            pass
        # Fallback: find 300_* dept
        base = self.mybusiness_root / "departments"
        for dept in base.glob("300_*"):
            candidate = dept / "tests" / "outputs"
            if candidate.parent.exists():
                return candidate
        return self.project_root / "data" / "outputs"


settings = Settings()
