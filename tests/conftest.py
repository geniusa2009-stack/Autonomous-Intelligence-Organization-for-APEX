import os
import shutil
from pathlib import Path

import pytest

from apex_one.settings import REPO_ROOT, reset_settings_cache


@pytest.fixture(autouse=True)
def isolated_env(tmp_path, monkeypatch):
    """Every test gets its own DB + artifacts dir; real config/voice from the repo."""
    monkeypatch.setenv("APEX_HOME", str(REPO_ROOT))
    monkeypatch.setenv("APEX_DATABASE_URL", f"sqlite:///{tmp_path / 'apex.db'}")
    monkeypatch.setenv("APEX_ARTIFACTS_DIR", str(tmp_path / "artifacts"))
    monkeypatch.setenv("APEX_DISABLE_LOCAL_MODELS", "1")   # hermetic: no real local models unless a test opts in
    monkeypatch.setenv("APEX_AUTH_DIR", str(tmp_path / "auth"))   # approvers + ledger never touch the real store
    monkeypatch.setenv("APEX_DESIGN_MEMORY", str(tmp_path / "design_memory.sqlite"))
    monkeypatch.setenv("APEX_LAYOUT_CACHE", str(tmp_path / "layout_cache.sqlite"))
    for k in ("NVIDIA_API_KEY", "GROQ_API_KEY", "GEMINI_API_KEY", "OPENROUTER_API_KEY", "CLOUDFLARE_API_TOKEN",
              "HF_TOKEN", "SEARXNG_URL", "VLLM_BASE_URL", "SGLANG_BASE_URL"):
        monkeypatch.delenv(k, raising=False)
    reset_settings_cache()
    yield tmp_path
    reset_settings_cache()


@pytest.fixture
def registry():
    from apex_one.compute.registry import load_registry

    return load_registry(with_db_overlay=False)


def chromium_available() -> bool:
    from apex_one.compute.hardware import find_chromium

    return find_chromium() is not None


requires_browser = pytest.mark.skipif(not chromium_available(), reason="Chromium not available")


def weasyprint_unavailable_reason() -> str | None:
    """None when the optional WeasyPrint fallback can run. WeasyPrint raises OSError (not ImportError) at import when
    its native Pango/GObject libraries are missing, which pytest.importorskip does not catch."""
    try:
        import weasyprint  # noqa: F401
    except ImportError:
        return "WeasyPrint not installed (optional extra `pdf-fallback`)"
    except OSError as e:
        return f"WeasyPrint native libraries unavailable (Pango/GObject): {str(e).split(':')[0]}"
    return None
