"""Hardware-aware execution: detect the machine and plan (never auto-run) model acquisition."""

from __future__ import annotations

import importlib.util
import os
import platform
import shutil
import subprocess
from dataclasses import asdict, dataclass, field
from pathlib import Path

from apex_one.compute.registry.loader import ArsenalRegistry


@dataclass
class HardwareProfile:
    os: str
    os_version: str
    machine: str
    cpu: str
    cpu_count: int
    apple_silicon: bool
    ram_gb: float | None
    gpus: list[str] = field(default_factory=list)
    free_disk_gb: float | None = None
    docker: bool = False
    ollama_binary: bool = False
    llama_cpp_binary: bool = False
    mlx_installed: bool = False
    chromium: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)


def _ram_gb() -> float | None:
    try:
        if Path("/proc/meminfo").exists():
            for line in Path("/proc/meminfo").read_text().splitlines():
                if line.startswith("MemTotal:"):
                    return round(int(line.split()[1]) / 1024 / 1024, 1)
        if platform.system() == "Darwin":
            out = subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True, text=True, timeout=3)
            return round(int(out.stdout.strip()) / 1024**3, 1)
    except Exception:
        return None
    return None


def _cpu_name() -> str:
    try:
        if platform.system() == "Darwin":
            out = subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True, timeout=3)
            return out.stdout.strip() or platform.processor()
        if Path("/proc/cpuinfo").exists():
            for line in Path("/proc/cpuinfo").read_text().splitlines():
                if line.startswith("model name"):
                    return line.split(":", 1)[1].strip()
    except Exception:
        pass
    return platform.processor() or "unknown"


def _gpus() -> list[str]:
    if shutil.which("nvidia-smi"):
        try:
            out = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"],
                                 capture_output=True, text=True, timeout=5)
            return [x.strip() for x in out.stdout.splitlines() if x.strip()]
        except Exception:
            return []
    if platform.system() == "Darwin" and platform.machine() == "arm64":
        return ["Apple Silicon integrated GPU (unified memory)"]
    return []


# Playwright browser layouts, newest naming first within each platform. A pattern is tried in every base directory.
_CHROMIUM_PATTERNS = (
    "chromium-*/chrome-linux/chrome",
    "chromium-*/chrome-linux64/chrome",
    "chromium_headless_shell-*/chrome-*/chrome-headless-shell",
    "chromium-*/chrome-mac*/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing",
    "chromium-*/chrome-mac*/Chromium.app/Contents/MacOS/Chromium",
)


_CONTAINER_BROWSERS = Path("/opt/pw-browsers")   # the cloud container's preinstalled browsers


def _playwright_browser_dirs() -> list[Path]:
    """Where Playwright installs browsers: an explicit PLAYWRIGHT_BROWSERS_PATH wins; otherwise the cloud container
    path, then the per-user cache Playwright uses by default on macOS and Linux."""
    explicit = os.environ.get("PLAYWRIGHT_BROWSERS_PATH")
    if explicit and explicit != "0":
        return [Path(explicit)]
    home = Path.home()
    return [_CONTAINER_BROWSERS, home / "Library" / "Caches" / "ms-playwright", home / ".cache" / "ms-playwright"]


def expected_chromium_revisions() -> set[int]:
    """Chromium revisions the installed Playwright was built for (its driver's browsers.json). Empty if unknown."""
    try:
        import json

        import playwright

        data = json.loads((Path(playwright.__file__).parent / "driver" / "package" / "browsers.json")
                          .read_text(encoding="utf-8"))
        return {int(b["revision"]) for b in data.get("browsers", [])
                if str(b.get("name", "")).startswith("chromium") and str(b.get("revision", "")).isdigit()}
    except Exception:
        return set()


def find_chromium() -> str | None:
    """APEX_CHROMIUM_PATH wins. Otherwise prefer the revision the installed Playwright declares (another Playwright
    install may have left a newer, mismatched build in the shared cache); fall back to the newest revision found."""
    env = os.environ.get("APEX_CHROMIUM_PATH")
    if env and Path(env).exists():
        return env
    expected = expected_chromium_revisions()
    fallback: str | None = None
    for base in _playwright_browser_dirs():
        if not base.is_dir():
            continue
        for pattern in _CHROMIUM_PATTERNS:
            # newest revision first; version-aware so chromium-1255 sorts above chromium-999
            hits = sorted(base.glob(pattern), key=lambda p: _revision(p, base), reverse=True)
            hits = [h for h in hits if os.access(h, os.X_OK)]
            for h in hits:
                if _revision(h, base)[0] in expected:
                    return str(h)
            if hits and fallback is None:
                fallback = str(hits[0])
    return fallback


def _revision(path: Path, base: Path) -> tuple[int, str]:
    top = path.relative_to(base).parts[0]
    digits = top.rsplit("-", 1)[-1]
    return (int(digits) if digits.isdigit() else -1, str(path))


def detect_hardware(home: Path | None = None) -> HardwareProfile:
    disk = None
    try:
        disk = round(shutil.disk_usage(home or Path.cwd()).free / 1024**3, 1)
    except Exception:
        pass
    return HardwareProfile(
        os=platform.system(), os_version=platform.release(), machine=platform.machine(), cpu=_cpu_name(),
        cpu_count=os.cpu_count() or 1,
        apple_silicon=platform.system() == "Darwin" and platform.machine() == "arm64",
        ram_gb=_ram_gb(), gpus=_gpus(), free_disk_gb=disk, docker=shutil.which("docker") is not None,
        ollama_binary=shutil.which("ollama") is not None,
        llama_cpp_binary=any(shutil.which(b) for b in ("llama-server", "llama-cli")),
        mlx_installed=importlib.util.find_spec("mlx") is not None, chromium=find_chromium(),
    )


@dataclass
class AcquisitionAdvice:
    model_id: str
    verdict: str          # RECOMMENDED | POSSIBLE | TOO_LARGE | REMOTE_ONLY | LICENSE_BLOCKED_FOR_PRODUCTION | NOT_LOCAL
    reason: str
    command: str = ""
    download_gb: float | None = None


def plan_acquisition(registry: ArsenalRegistry, hw: HardwareProfile) -> list[AcquisitionAdvice]:
    """Recommend which local models are realistically runnable. NEVER downloads anything."""
    advice: list[AcquisitionAdvice] = []
    ram = hw.ram_gb or 0.0
    disk = hw.free_disk_gb or 0.0
    for m in registry.models.values():
        if m.family in ("apex-native", "mock", "future"):
            continue
        local_routes = [r for r in m.routes if registry.providers[r.provider].kind == "local"]
        if not local_routes:
            advice.append(AcquisitionAdvice(m.id, "REMOTE_ONLY" if m.routes else "NOT_LOCAL",
                                            "no local route registered" if m.routes else "no route registered yet"))
            continue
        need = m.min_ram_gb or 0
        size = m.weights_size_gb
        prod = registry.production_allowed(m.id)
        if need and need > ram * 0.8:
            advice.append(AcquisitionAdvice(m.id, "TOO_LARGE", f"needs ~{need} GB memory; machine has {ram} GB",
                                            download_gb=size))
            continue
        if size and size > disk * 0.8:
            advice.append(AcquisitionAdvice(m.id, "TOO_LARGE", f"~{size} GB download; {disk} GB free", download_gb=size))
            continue
        verdict = "RECOMMENDED" if prod else "POSSIBLE"
        reason = "fits memory/disk" + ("" if prod else "; licence not yet verified for production (research use only)")
        if m.id == "aya-expanse-32b":
            verdict, reason = "LICENSE_BLOCKED_FOR_PRODUCTION", "non-commercial licence (reported): ONE Lab only"
        advice.append(AcquisitionAdvice(m.id, verdict, reason, m.local_hint, size))
    order = {"RECOMMENDED": 0, "POSSIBLE": 1, "LICENSE_BLOCKED_FOR_PRODUCTION": 2, "TOO_LARGE": 3,
             "REMOTE_ONLY": 4, "NOT_LOCAL": 5}
    return sorted(advice, key=lambda a: (order.get(a.verdict, 9), a.model_id))
