"""pixelbrowse runner (SIMP-L3-083): browser search on every OS, the pixelshot
command it builds, the capture summary, and its refusals. pixelshot never runs."""
import json
import os
import subprocess
from pathlib import Path

import pytest

import doctor
import pixelbrowse


def _exe(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\n")
    path.chmod(0o755)
    return path


def test_mac_finds_playwright_headless_shell_newest_revision(tmp_path):
    cache = tmp_path / "Library" / "Caches" / "ms-playwright"
    _exe(cache / "chromium_headless_shell-999" / "chrome-headless-shell-mac-arm64" / "chrome-headless-shell")
    new = _exe(cache / "chromium_headless_shell-1255" / "chrome-headless-shell-mac-arm64" / "chrome-headless-shell")
    _exe(cache / "chromium-1255" / "chrome-mac-arm64" / "Google Chrome for Testing.app" / "Contents" / "MacOS"
         / "Google Chrome for Testing")
    assert pixelbrowse.find_browser("Darwin", tmp_path, {}) == str(new)


def test_mac_falls_back_to_chrome_for_testing(tmp_path):
    cft = _exe(tmp_path / "Library" / "Caches" / "ms-playwright" / "chromium-1255" / "chrome-mac-arm64"
               / "Google Chrome for Testing.app" / "Contents" / "MacOS" / "Google Chrome for Testing")
    assert pixelbrowse.find_browser("Darwin", tmp_path, {}) == str(cft)


def test_chrome_path_wins(tmp_path):
    mine = _exe(tmp_path / "my" / "chrome")
    _exe(tmp_path / ".cache" / "ms-playwright" / "chromium-1255" / "chrome-linux64" / "chrome")
    assert pixelbrowse.find_browser("Linux", tmp_path, {"CHROME_PATH": str(mine)}) == str(mine)


def test_linux_playwright_chromium(tmp_path):
    chrome = _exe(tmp_path / ".cache" / "ms-playwright" / "chromium-1255" / "chrome-linux64" / "chrome")
    assert pixelbrowse.find_browser("Linux", tmp_path, {}) == str(chrome)


def test_windows_playwright_chromium(tmp_path):
    local = tmp_path / "AppData" / "Local"
    chrome = _exe(local / "ms-playwright" / "chromium-1255" / "chrome-win64" / "chrome.exe")
    env = {"LOCALAPPDATA": str(local), "PROGRAMFILES": str(tmp_path / "none"),
           "PROGRAMFILES(X86)": str(tmp_path / "none")}
    assert pixelbrowse.find_browser("Windows", tmp_path, env) == str(chrome)


def test_no_browser_is_none(tmp_path):
    assert pixelbrowse.find_browser("Darwin", tmp_path / "empty-home", {}) in (
        None,
        # a real installed Chrome on the test machine is a valid answer
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Chromium.app/Contents/MacOS/Chromium",
    )


def test_command_has_one_argument_per_target_and_reading_settings():
    cmd = pixelbrowse.build_command("/bin/pixelshot", ["https://a.example/x?y=1;rm -rf /", "doc.pdf"], "/o")
    assert cmd[:3] == ["/bin/pixelshot", "https://a.example/x?y=1;rm -rf /", "doc.pdf"]
    assert cmd[cmd.index("--tile-height") + 1] == "1568"
    assert "--wait-network-idle" in cmd and "--viewport-width" not in cmd
    assert cmd[cmd.index("--dpi") + 1] == "120"
    wide = pixelbrowse.build_command("/bin/pixelshot", ["u"], "/o", wide=True)
    assert wide[wide.index("--viewport-width") + 1] == "1280"
    assert "--extract-text" in cmd
    assert "--extract-text" not in pixelbrowse.build_command("/bin/pixelshot", ["u"], "/o", text=False)


def _manifest(folder: Path, tiles, complete=True, **extra) -> Path:
    folder.mkdir(parents=True)
    data = {"url": "https://a.example", "page_height": 3000, "tiles": tiles, "complete": complete, **extra}
    path = folder / "tiles.json"
    path.write_text(json.dumps(data))
    return path


def test_describe_lists_every_strip_in_order(tmp_path):
    m = _manifest(tmp_path / "a.example.png.tiles", ["tile_0000.jpg", "tile_0001.jpg"])
    text = pixelbrowse.describe(m)
    assert text.startswith(f"CAPTURE {m.parent}")
    assert "strips: 2" in text and "complete: the whole page" in text
    assert text.index("tile_0000.jpg") < text.index("tile_0001.jpg")


def test_describe_names_the_text_file_and_warns_about_overlays(tmp_path):
    m = _manifest(tmp_path / "c.example.png.tiles", ["tile_0000.jpg"])
    assert "text:" not in pixelbrowse.describe(m)
    (m.parent / "text.md").write_text("# https://c.example\nbody")
    out = pixelbrowse.describe(m)
    assert f"text: {m.parent / 'text.md'}" in out and "cookie banner" in out
    assert out.index("text:") < out.index("tile_0000.jpg")


def test_no_text_flag_drops_extract_text(tmp_path, monkeypatch):
    monkeypatch.setattr(pixelbrowse, "find_pixelshot", lambda: "/bin/pixelshot")
    monkeypatch.setattr(pixelbrowse, "find_browser", lambda **k: None)
    seen = []

    def fake_run(cmd, **kwargs):
        seen.append(cmd)
        _manifest(tmp_path / f"run{len(seen)}.png.tiles", ["tile_0000.jpg"])
        return subprocess.CompletedProcess(cmd, 0, "", "")
    monkeypatch.setattr(subprocess, "run", fake_run)
    assert pixelbrowse.main(["https://a.example", "--out", str(tmp_path)]) == 0
    assert pixelbrowse.main(["https://a.example", "--out", str(tmp_path), "--no-text"]) == 0
    assert "--extract-text" in seen[0] and "--extract-text" not in seen[1]


def test_describe_flags_incomplete(tmp_path):
    m = _manifest(tmp_path / "b.png.tiles", ["tile_0000.jpg"], complete=False, reason="height not measured")
    assert "INCOMPLETE" in pixelbrowse.describe(m) and "height not measured" in pixelbrowse.describe(m)


def test_captures_since_skips_older_runs(tmp_path):
    old = _manifest(tmp_path / "old.png.tiles", ["tile_0000.jpg"])
    os.utime(old, (1000, 1000))
    new = _manifest(tmp_path / "new.png.tiles", ["tile_0000.jpg"])
    assert pixelbrowse.captures_since(tmp_path, 2000) == [new]


def test_target_starting_with_dash_is_refused(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(pixelbrowse, "find_pixelshot", lambda: "/bin/pixelshot")
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: pytest.fail("pixelshot must not run"))
    assert pixelbrowse.main(["--out", str(tmp_path), "--", "--output=/etc"]) == 1
    assert "may not start with '-'" in capsys.readouterr().err


def test_missing_pixelshot_names_the_install(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(pixelbrowse, "find_pixelshot", lambda: None)
    assert pixelbrowse.main(["https://a.example", "--out", str(tmp_path)]) == 1
    assert pixelbrowse.PIXELRAG_PIN in capsys.readouterr().err


def test_run_prints_captures_and_passes_the_browser(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(pixelbrowse, "find_pixelshot", lambda: "/bin/pixelshot")
    monkeypatch.setattr(pixelbrowse, "find_browser", lambda **k: "/fake/browser")
    seen = {}

    def fake_run(cmd, env, **kwargs):
        seen["env"] = env["CHROME_PATH"]
        _manifest(tmp_path / "a.example.png.tiles", ["tile_0000.jpg"])
        return subprocess.CompletedProcess(cmd, 0, "", "")
    monkeypatch.setattr(subprocess, "run", fake_run)
    assert pixelbrowse.main(["https://a.example", "--out", str(tmp_path)]) == 0
    assert seen["env"] == "/fake/browser"
    assert "CAPTURE" in capsys.readouterr().out


def test_run_with_no_capture_fails(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(pixelbrowse, "find_pixelshot", lambda: "/bin/pixelshot")
    monkeypatch.setattr(pixelbrowse, "find_browser", lambda **k: None)
    monkeypatch.setattr(subprocess, "run",
                        lambda cmd, **k: subprocess.CompletedProcess(cmd, 1, "", "No Chrome binary found"))
    assert pixelbrowse.main(["https://a.example", "--out", str(tmp_path)]) == 1
    assert "0 of 1 target(s) captured" in capsys.readouterr().err


def test_doctor_line_is_info_when_missing_ok_when_ready(monkeypatch):
    monkeypatch.setattr(pixelbrowse, "status", lambda: (False, "pixelshot not installed"))
    assert doctor.check_pixelbrowse(None)["level"] == doctor.INFO
    monkeypatch.setattr(pixelbrowse, "status", lambda: (True, "pixelshot x, browser y"))
    assert doctor.check_pixelbrowse(None)["level"] == doctor.OK


def test_one_target_missing_fails_and_names_it(tmp_path, monkeypatch, capsys):
    """Two targets, one capture: an error naming pixelshot's failure line (seen 2026-12-03:
    a PDF without the pdf extra was dropped while the web page rendered)."""
    monkeypatch.setattr(pixelbrowse, "find_pixelshot", lambda: "/bin/pixelshot")
    monkeypatch.setattr(pixelbrowse, "find_browser", lambda **k: "/fake/browser")
    log = ("2026-12-03 13:04:09,802 ERROR pixelrag_render.render: Failed to render doc.pdf: "
           "pdf2image is required for PDF rendering.\n")

    def fake_run(cmd, env, **kwargs):
        _manifest(tmp_path / "a.example.png.tiles", ["tile_0000.jpg"])
        return subprocess.CompletedProcess(cmd, 0, "", log)
    monkeypatch.setattr(subprocess, "run", fake_run)
    assert pixelbrowse.main(["https://a.example", "doc.pdf", "--out", str(tmp_path)]) == 1
    out = capsys.readouterr()
    assert "CAPTURE" in out.out
    assert "1 of 2 target(s) captured" in out.err
    assert "Failed to render doc.pdf" in out.err and "PDF support missing" in out.err
