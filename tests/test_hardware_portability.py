"""Chromium discovery must work on the cloud container, Linux and macOS without code changes."""

from pathlib import Path

import pytest

from apex_one.compute import hardware
from apex_one.compute.hardware import find_chromium


def _exe(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\n")
    path.chmod(0o755)
    return path


@pytest.fixture
def clean_env(monkeypatch, tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("APEX_CHROMIUM_PATH", raising=False)
    monkeypatch.delenv("PLAYWRIGHT_BROWSERS_PATH", raising=False)
    monkeypatch.setattr(hardware, "_CONTAINER_BROWSERS", tmp_path / "no-container")
    monkeypatch.setattr(hardware, "expected_chromium_revisions", lambda: set())
    return home


def test_explicit_override_wins(clean_env, monkeypatch, tmp_path):
    override = _exe(tmp_path / "custom" / "chrome")
    _exe(clean_env / "Library/Caches/ms-playwright/chromium-1255/chrome-mac-arm64/"
         "Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing")
    monkeypatch.setenv("APEX_CHROMIUM_PATH", str(override))
    assert find_chromium() == str(override)


def test_macos_playwright_cache_is_found(clean_env):
    exe = _exe(clean_env / "Library/Caches/ms-playwright/chromium-1255/chrome-mac-arm64/"
               "Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing")
    assert find_chromium() == str(exe)


def test_macos_headless_shell_is_found(clean_env):
    exe = _exe(clean_env / "Library/Caches/ms-playwright/chromium_headless_shell-1255/"
               "chrome-headless-shell-mac-arm64/chrome-headless-shell")
    assert find_chromium() == str(exe)


def test_container_path_is_still_searched(clean_env, monkeypatch, tmp_path):
    container = _exe(tmp_path / "opt-pw/chromium_headless_shell-1200/chrome-linux/chrome-headless-shell")
    monkeypatch.setattr(hardware, "_CONTAINER_BROWSERS", tmp_path / "opt-pw")
    _exe(clean_env / ".cache/ms-playwright/chromium-1255/chrome-linux/chrome")
    assert find_chromium() == str(container)


def test_linux_cache_and_explicit_browsers_path(clean_env, monkeypatch, tmp_path):
    linux = _exe(clean_env / ".cache/ms-playwright/chromium-1200/chrome-linux/chrome")
    assert find_chromium() == str(linux)
    container = _exe(tmp_path / "pw/chromium-1100/chrome-linux64/chrome")
    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", str(tmp_path / "pw"))
    assert find_chromium() == str(container)


def test_newest_revision_wins_numerically(clean_env):
    base = clean_env / ".cache/ms-playwright"
    _exe(base / "chromium-999/chrome-linux/chrome")
    newest = _exe(base / "chromium-1255/chrome-linux/chrome")
    assert find_chromium() == str(newest)


def test_non_executable_and_missing_return_none(clean_env):
    stub = clean_env / ".cache/ms-playwright/chromium-1255/chrome-linux/chrome"
    stub.parent.mkdir(parents=True)
    stub.write_text("")
    stub.chmod(0o644)
    assert find_chromium() is None


def test_the_revision_playwright_expects_wins_over_a_newer_one(clean_env, monkeypatch):
    base = clean_env / "Library/Caches/ms-playwright"
    pinned = _exe(base / "chromium_headless_shell-1255/chrome-headless-shell-mac-arm64/chrome-headless-shell")
    _exe(base / "chromium_headless_shell-1259/chrome-headless-shell-mac-arm64/chrome-headless-shell")
    monkeypatch.setattr(hardware, "expected_chromium_revisions", lambda: {1255})
    assert find_chromium() == str(pinned)
    monkeypatch.setattr(hardware, "expected_chromium_revisions", lambda: {1300})   # expected build not installed
    assert find_chromium().endswith("chromium_headless_shell-1259/chrome-headless-shell-mac-arm64/chrome-headless-shell")


def test_installed_playwright_declares_its_chromium_revision():
    assert hardware.expected_chromium_revisions()            # read from the real driver package
