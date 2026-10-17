"""Screenshot captures (DASH-D1-008): the folder poller, the store under data/, the capture routes
and /api/settings. Every folder here is under tmp; nothing reads the user's real Screenshots folder."""

import json
import os
import struct
import time
import zlib
from pathlib import Path

import pytest

from server import captures, settings

ORIGIN_EVIL = "http://evil.example"
REAL_MOUNT_POINT = captures._mount_point   # before the autouse fixture points it into tmp


@pytest.fixture(autouse=True)
def no_watchers_left(monkeypatch):
    """Each test starts with no registered watcher and leaves none behind."""
    monkeypatch.setattr(captures, "_watchers", {})


@pytest.fixture(autouse=True)
def tmp_trash(tmp_path, monkeypatch) -> Path:
    """The system trash is tmp/Trash in every test: none ever writes the real ~/.local/share/Trash."""
    trash = tmp_path / "Trash"
    monkeypatch.setattr(captures, "TRASH_HOME", trash)
    monkeypatch.setattr(captures, "TRASH_SUPPORTED", True)
    monkeypatch.setattr(captures, "_mount_point", lambda path: tmp_path / "no-topdir-in-this-test")
    return trash


def png(w: int, h: int, extra: int = 0) -> bytes:
    """A real w x h grey PNG (stdlib only); `extra` pads it with a tEXt chunk."""
    def chunk(kind: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)
    raw = b"".join(b"\x00" + b"\x80" * w for _ in range(h))
    text = chunk(b"tEXt", b"pad\x00" + b"x" * extra) if extra else b""
    return (captures.PNG_SIGNATURE + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0)) + text
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def jpeg(w: int, h: int) -> bytes:
    """SOI, an APP0 (JFIF) segment, then the SOF0 frame header carrying the size, then EOI."""
    app0 = b"\xff\xe0" + struct.pack(">H", 16) + b"JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
    sof0 = b"\xff\xc0" + struct.pack(">HBHHB", 17, 8, h, w, 3) + b"\x01\x22\x00\x02\x11\x01\x03\x11\x01"
    return b"\xff\xd8" + app0 + sof0 + b"\xff\xd9"


# -- the bytes decide the type and the size

def test_image_info_reads_png_jpeg_and_webp_sizes_from_the_bytes():
    assert captures.image_info(png(31, 17)) == ("png", "image/png", 31, 17)
    assert captures.image_info(jpeg(1440, 900)) == ("jpg", "image/jpeg", 1440, 900)
    vp8l = b"RIFF" + struct.pack("<I", 26) + b"WEBP" + b"VP8L" + struct.pack("<I", 5) + b"\x2f" \
        + ((640 - 1) | ((480 - 1) << 14)).to_bytes(4, "little") + b"\x00" * 6
    assert captures.image_info(vp8l) == ("webp", "image/webp", 640, 480)
    vp8x = b"RIFF" + struct.pack("<I", 30) + b"WEBP" + b"VP8X" + struct.pack("<I", 10) + b"\x00" * 4 \
        + (1919).to_bytes(3, "little") + (1079).to_bytes(3, "little")
    assert captures.image_info(vp8x) == ("webp", "image/webp", 1920, 1080)
    for not_one in (b"hello, I am text", b"", captures.PNG_SIGNATURE, b"\xff\xd8\xff\xd9", b"GIF89a" + b"\x00" * 20):
        assert captures.image_info(not_one) is None, not_one


# -- the poller

@pytest.fixture
def watched(tmp_path):
    """(watcher, folder, data_dir): a watcher whose watch started 10 s ago over tmp/shots."""
    folder = tmp_path / "shots"
    folder.mkdir()
    data_dir = tmp_path / "data"
    w = captures.Watcher(captures.CaptureStore(data_dir), folder, clock=lambda: time.time() - 10)
    return w, folder, data_dir


def stored(data_dir: Path) -> list[str]:
    root = data_dir / "captures"
    return sorted(p.name for p in root.iterdir()) if root.is_dir() else []


def test_the_poller_imports_a_new_png_and_jpeg_with_their_size_and_leaves_the_originals(watched):
    w, folder, data_dir = watched
    a, b = png(64, 40), jpeg(1280, 800)
    (folder / "Screenshot from 2026-10-17 14-21-07.png").write_bytes(a)
    (folder / "photo.jpeg").write_bytes(b)
    assert w.poll_once() == []                       # seen once: its size is not known to be settled yet
    got = sorted(w.poll_once(), key=lambda c: c["name"])
    assert [(c["name"], c["w"], c["h"]) for c in got] == [("Screenshot from 2026-10-17 14-21-07.png", 64, 40),
                                                          ("photo.jpeg", 1280, 800)]
    for c in got:
        path = Path(c["path"])
        assert path.is_absolute() and path.parent == (data_dir / "captures").resolve()
        assert path.name == c["id"] + (".png" if c["w"] == 64 else ".jpg")
        assert json.loads((data_dir / "captures" / (c["id"] + ".json")).read_text()) == c
        assert c["issue"] is None and c["time"].endswith("Z")
        assert c["source"] == str(folder / c["name"])
        assert c["via"] == "watched"
    assert Path(got[0]["path"]).read_bytes() == a and Path(got[1]["path"]).read_bytes() == b
    # the originals are where they were, unchanged
    assert sorted(p.name for p in folder.iterdir()) == ["Screenshot from 2026-10-17 14-21-07.png", "photo.jpeg"]
    assert (folder / "photo.jpeg").read_bytes() == b
    assert w.poll_once() == []                       # imported once only
    assert len(stored(data_dir)) == 4


def test_the_capture_time_is_the_files_own_mtime(watched):
    w, folder, _ = watched
    f = folder / "s.png"
    f.write_bytes(png(2, 2))
    when = time.time() - 5
    os.utime(f, (when, when))
    w.poll_once()
    (c,) = w.poll_once()
    assert c["time"] == captures.utc_iso(when)


def test_the_poller_skips_a_file_older_than_the_watch_start(watched):
    w, folder, data_dir = watched
    old = folder / "old.png"
    old.write_bytes(png(8, 8))
    before = w.started - 60
    os.utime(old, (before, before))
    assert w.poll_once() == [] and w.poll_once() == [] and w.poll_once() == []
    assert stored(data_dir) == []


def test_the_poller_waits_for_a_file_that_is_still_growing(watched):
    w, folder, data_dir = watched
    full = png(16, 16, extra=4000)
    f = folder / "growing.png"
    f.write_bytes(full[:100])                        # the header is there, the rest is not
    assert w.poll_once() == []
    with f.open("ab") as fh:
        fh.write(full[100:2000])
    assert w.poll_once() == []                       # the size changed since the last poll: wait
    with f.open("ab") as fh:
        fh.write(full[2000:])
    assert w.poll_once() == []
    (c,) = w.poll_once()                             # the same size twice: done
    assert Path(c["path"]).read_bytes() == full
    assert (c["w"], c["h"]) == (16, 16)


def test_the_poller_rejects_a_png_that_is_really_text(watched, capsys):
    w, folder, data_dir = watched
    (folder / "notes.png").write_text("this is not an image\n")
    assert w.poll_once() == [] and w.poll_once() == [] and w.poll_once() == []
    assert stored(data_dir) == []
    assert capsys.readouterr().err.count("passed over notes.png: not a PNG, JPEG or WebP image") == 1
    assert (folder / "notes.png").read_text() == "this is not an image\n"


def test_the_poller_types_by_bytes_not_by_extension(watched):
    w, folder, _ = watched
    (folder / "shot.dat").write_bytes(png(5, 3))
    w.poll_once()
    (c,) = w.poll_once()
    assert c["name"] == "shot.dat" and Path(c["path"]).suffix == ".png"


def test_a_missing_folder_is_no_error(tmp_path):
    w = captures.Watcher(captures.CaptureStore(tmp_path / "data"), tmp_path / "nowhere")
    assert w.poll_once() == []


def test_the_watcher_thread_polls_on_its_own(watched):
    w, folder, data_dir = watched
    w.interval = 0.02
    w.start()
    try:
        (folder / "t.png").write_bytes(png(3, 3))
        deadline = time.time() + 3
        while time.time() < deadline and not captures.CaptureStore(data_dir).list():
            time.sleep(0.02)
        assert [c["name"] for c in captures.CaptureStore(data_dir).list()] == ["t.png"]
    finally:
        w.stop()


# -- the routes

def post_image(live, data: bytes, name: str | None = "shot.png", ctype: str = "image/png", headers: dict | None = None):
    hdrs = {"Content-Type": ctype, **(headers or {})}
    if name is not None:
        hdrs["X-Filename"] = name
    return live.request("POST", "/api/captures", body=data, headers=hdrs)


def test_post_stores_a_png_body_under_the_tmp_data_folder(live):
    data = png(120, 80)
    res = post_image(live, data, name="Screenshot%20from%202026-10-17%2014-21-07.png",
                     headers={"Origin": f"http://127.0.0.1:{live.port}"})
    assert res.status == 200, res.text
    c = json.loads(res.body)
    assert set(c) == {"id", "name", "path", "w", "h", "time", "issue", "source", "via"}
    assert (c["name"], c["w"], c["h"], c["issue"], c["source"], c["via"]) == ("Screenshot from 2026-10-17 14-21-07.png", 120, 80, None, None, "pasted")
    assert Path(c["path"]) == (live.data_dir / "captures" / (c["id"] + ".png")).resolve()
    assert Path(c["path"]).read_bytes() == data
    assert json.loads((live.data_dir / "captures" / (c["id"] + ".json")).read_text()) == c


def test_post_names_a_nameless_paste_and_drops_a_folder_from_the_name(live):
    c = json.loads(post_image(live, png(2, 2), name=None).body)
    assert c["name"].startswith("Pasted ") and c["name"].endswith(".png")
    c = json.loads(post_image(live, jpeg(4, 4), name="..%2F..%2Fetc%2Fpasswd").body)
    assert c["name"] == "passwd" and Path(c["path"]).suffix == ".jpg"


def test_post_of_a_non_image_is_415_and_stores_nothing(live):
    res = post_image(live, b"hello, I am text", name="fake.png", ctype="image/png")
    assert res.status == 415
    assert json.loads(res.body) == {"error": "not a PNG, JPEG or WebP image"}
    assert not (live.data_dir / "captures").exists() or stored(live.data_dir) == []


def test_post_over_25_mb_is_413_and_stores_nothing(live):
    res = post_image(live, png(1, 1) + b"\x00" * (captures.MAX_BYTES + 1))
    assert res.status == 413
    assert json.loads(res.body)["error"] == "the body is over 25 MB"
    assert stored(live.data_dir) == []


def test_post_of_an_empty_body_is_400(live):
    assert post_image(live, b"").status == 400


def test_post_with_a_foreign_origin_is_403_and_stores_nothing(live):
    res = post_image(live, png(2, 2), headers={"Origin": ORIGIN_EVIL})
    assert res.status == 403
    assert stored(live.data_dir) == []


def capture_list(live, query: str = "") -> list[dict]:
    res = live.request("GET", "/api/captures" + query)
    assert res.status == 200, res.text
    return json.loads(res.body)


def patch(live, cid: str, body: bytes, headers: dict | None = None):
    return live.request("PATCH", f"/api/captures/{cid}", body=body,
                        headers={"Content-Type": "application/json", **(headers or {})})


def test_get_lists_newest_first_and_unassigned_filters(live):
    assert capture_list(live) == []
    first = json.loads(post_image(live, png(2, 2), name="a.png").body)
    time.sleep(0.01)
    second = json.loads(post_image(live, png(3, 3), name="b.png").body)
    assert [c["id"] for c in capture_list(live)] == [second["id"], first["id"]]
    assert patch(live, first["id"], b'{"issue": "I-01"}').status == 200
    assert [c["id"] for c in capture_list(live, "?unassigned=1")] == [second["id"]]
    assert [c["id"] for c in capture_list(live, "?unassigned=0")] == [second["id"], first["id"]]
    assert live.request("GET", "/api/captures?unassigned=yes").status == 400


def test_patch_sets_and_clears_the_issue(live):
    c = json.loads(post_image(live, png(2, 2)).body)
    res = patch(live, c["id"], b'{"issue": "DASH-D1-042"}')
    assert res.status == 200 and json.loads(res.body)["issue"] == "DASH-D1-042"
    assert capture_list(live)[0]["issue"] == "DASH-D1-042"
    assert json.loads((live.data_dir / "captures" / (c["id"] + ".json")).read_text())["issue"] == "DASH-D1-042"
    res = patch(live, c["id"], b'{"issue": null}')
    assert res.status == 200 and json.loads(res.body)["issue"] is None
    assert capture_list(live)[0]["issue"] is None


def test_patch_refuses_a_bad_body_an_unknown_id_and_a_foreign_origin(live):
    c = json.loads(post_image(live, png(2, 2)).body)
    for body in (b"{}", b'{"issue": 7}', b'{"issue": ""}', b"[]"):
        assert patch(live, c["id"], body).status == 400, body
    assert patch(live, "c000000000000", b'{"issue": null}').status == 404
    assert patch(live, "..%2F..%2Ftoken", b'{"issue": null}').status == 404
    assert patch(live, c["id"], b'{"issue": "I-9"}', headers={"Origin": ORIGIN_EVIL}).status == 403
    assert capture_list(live)[0]["issue"] is None


def test_the_image_is_served_with_its_type_and_needs_the_token(live):
    p, j = png(9, 7), jpeg(30, 20)
    cp = json.loads(post_image(live, p).body)
    cj = json.loads(post_image(live, j, name="x.jpg", ctype="image/jpeg").body)
    for c, data, ctype in ((cp, p, "image/png"), (cj, j, "image/jpeg")):
        res = live.request("GET", f"/api/captures/{c['id']}/image")
        assert res.status == 200
        assert res.headers["Content-Type"] == ctype
        assert res.body == data
        assert live.request("GET", f"/api/captures/{c['id']}/image", token=False).status == 401
    assert live.request("GET", "/api/captures/c000000000000/image").status == 404
    assert live.request("GET", "/api/captures/..%2Ftoken/image").status == 404


# -- /api/settings

@pytest.fixture
def no_real_default(tmp_path, monkeypatch, tmp_brain):
    """The default folder is a tmp one, so no test looks at the user's own Pictures folder; the answer's
    circle limits name the projects of a temporary brain (only simplex_mind), never the live ones."""
    default = tmp_path / "default-shots"
    monkeypatch.setattr(settings, "default_watch_folder", lambda: default)
    return default


def test_settings_answers_the_default_folder_before_anything_is_saved(live, no_real_default):
    res = live.request("GET", "/api/settings")
    assert res.status == 200
    assert json.loads(res.body) == {"watch_folder": str(no_real_default), "watch_folder_display": str(no_real_default),
                                    "watch_folder_exists": False,
                                    "circle_limit": {"simplex_mind": {"attempts": 3, "tokens_k": 80}}}
    assert not (live.data_dir / "settings.json").exists()


def put_settings(live, body: dict, headers: dict | None = None):
    return live.request("PUT", "/api/settings", body=json.dumps(body).encode(),
                        headers={"Content-Type": "application/json", **(headers or {})})


def test_settings_refuses_a_missing_folder_and_writes_nothing(live, no_real_default, tmp_path):
    for bad in (str(tmp_path / "missing"), "relative/folder", "", str(tmp_path / "data" / "token")):
        res = put_settings(live, {"watch_folder": bad})
        assert res.status == 400, bad
    assert put_settings(live, {"folder": str(tmp_path)}).status == 400
    assert not (live.data_dir / "settings.json").exists()


def test_settings_saves_a_valid_folder_and_the_poller_switches_to_it(live, no_real_default, tmp_path):
    first, second = tmp_path / "first", tmp_path / "second"
    first.mkdir()
    second.mkdir()
    w = captures.register_watcher(live.data_dir, captures.Watcher(captures.CaptureStore(live.data_dir), first))
    (second / "already-there.png").write_bytes(png(2, 2))
    before = time.time() - 60
    os.utime(second / "already-there.png", (before, before))
    res = put_settings(live, {"watch_folder": str(second)})
    assert res.status == 200, res.text
    assert json.loads(res.body)["watch_folder"] == str(second.resolve())
    assert json.loads((live.data_dir / "settings.json").read_text()) == {"watch_folder": str(second.resolve())}
    assert w.folder == second.resolve()
    assert json.loads(live.request("GET", "/api/settings").body)["watch_folder_exists"] is True
    # the new folder's watch starts now: its old file stays out, a new one comes in
    (second / "new.png").write_bytes(png(4, 4))
    w.poll_once()
    assert [c["name"] for c in w.poll_once()] == ["new.png"]
    assert [c["name"] for c in capture_list(live)] == ["new.png"]
    assert put_settings(live, {"watch_folder": str(first)}, headers={"Origin": ORIGIN_EVIL}).status == 403
    assert w.folder == second.resolve()


def test_settings_writes_only_its_own_file(live, no_real_default, tmp_path):
    folder = tmp_path / "f"
    folder.mkdir()
    before = sorted(p.name for p in live.data_dir.iterdir())
    assert put_settings(live, {"watch_folder": str(folder)}).status == 200
    assert sorted(p.name for p in live.data_dir.iterdir()) == sorted([*before, "settings.json"])


def test_the_default_is_the_xdg_pictures_screenshots_folder_when_it_exists(tmp_path, monkeypatch):
    pictures = tmp_path / "Bilder"
    monkeypatch.setattr(settings, "_xdg_pictures", lambda: pictures)
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "home")
    assert settings.default_watch_folder() == tmp_path / "home" / "Pictures" / "Screenshots"
    (pictures / "Screenshots").mkdir(parents=True)
    assert settings.default_watch_folder() == pictures / "Screenshots"
    monkeypatch.setattr(settings, "_xdg_pictures", lambda: None)
    assert settings.default_watch_folder() == tmp_path / "home" / "Pictures" / "Screenshots"


# -- the watcher never watches its own store (review F1)

def test_settings_refuses_the_capture_store_and_a_folder_inside_it_but_not_one_holding_it(live, no_real_default, tmp_path):
    store = live.data_dir / "captures"
    (store / "sub").mkdir(parents=True)
    link = tmp_path / "link-to-store"
    link.symlink_to(store)
    for bad in (store, store / "sub", link):
        res = put_settings(live, {"watch_folder": str(bad)})
        assert res.status == 400, bad
        assert json.loads(res.body)["error"] == (f"the dashboard keeps its own captures in {store.resolve()}: "
                                                 "choose the folder your screenshots are saved in, not that folder or one inside it"), bad
    assert not (live.data_dir / "settings.json").exists()
    # a folder beside the store, or one holding it (~ holds a repo's data/), is fine: the watcher is not recursive
    beside = tmp_path / "shots"
    beside.mkdir()
    for good in (beside, live.data_dir, tmp_path):
        res = put_settings(live, {"watch_folder": str(good)})
        assert res.status == 200, good
        assert json.loads(res.body)["watch_folder"] == str(good.resolve())


def test_the_poller_never_imports_a_file_of_its_own_store(tmp_path):
    data_dir = tmp_path / "data"
    store = captures.CaptureStore(data_dir)
    seed = store.add(png(4, 4), "seed.png", time.time())
    # the folder set behind the settings route's back (a hand-edited settings.json), straight or by a link
    for folder in (store.root, tmp_path / "link"):
        if folder.name == "link":
            folder.symlink_to(store.root)
        w = captures.Watcher(store, folder, clock=lambda: time.time() - 10)
        for _ in range(12):
            assert w.poll_once() == []
    assert [c["id"] for c in store.list()] == [seed["id"]]


def test_the_poller_skips_a_link_into_its_store_but_imports_other_files_beside_it(watched):
    w, folder, data_dir = watched
    seed = w.store.add(png(4, 4), "seed.png", time.time())
    (folder / "copy-of-store-file.png").symlink_to(Path(seed["path"]))
    (folder / "real.png").write_bytes(png(6, 6))
    w.poll_once()
    assert [c["name"] for c in w.poll_once()] == ["real.png"]
    assert w.poll_once() == []
    assert len(w.store.list()) == 2


def test_watching_a_folder_that_holds_the_store_imports_nothing_from_the_store(tmp_path):
    # data/ itself, and the folder above it: the store's files are one and two levels down
    data_dir = tmp_path / "data"
    store = captures.CaptureStore(data_dir)
    seed = store.add(png(4, 4), "seed.png", time.time())
    for folder in (data_dir, tmp_path):
        w = captures.Watcher(store, folder, clock=lambda: time.time() - 10)
        for _ in range(6):
            assert w.poll_once() == []
    assert [c["id"] for c in store.list()] == [seed["id"]]
    # a screenshot saved straight into the holding folder is still imported
    w = captures.Watcher(store, tmp_path, clock=lambda: time.time() - 10)
    (tmp_path / "Screenshot.png").write_bytes(png(5, 5))
    w.poll_once()
    assert [c["name"] for c in w.poll_once()] == ["Screenshot.png"]


def test_the_poller_resolves_only_new_files_and_each_store_file_once(watched, monkeypatch):
    w, folder, _ = watched
    seed = w.store.add(png(4, 4), "seed.png", time.time())
    for i in range(5):
        old = folder / f"old-{i}.png"
        old.write_bytes(png(2, 2))
        before = w.started - 60
        os.utime(old, (before, before))
    link = folder / "into-store.png"
    link.symlink_to(Path(seed["path"]))
    resolved: list[str] = []
    real_resolve = Path.resolve

    def counting(self, *args, **kwargs):
        resolved.append(self.name)
        return real_resolve(self, *args, **kwargs)

    monkeypatch.setattr(Path, "resolve", counting)
    for _ in range(4):
        assert w.poll_once() == []
    # the store root once per poll, the link once in all (then it is handled), the old files never
    assert resolved.count("into-store.png") == 1
    assert not any(n.startswith("old-") for n in resolved)


# -- Delete: one copy to the system trash, the original only when it is the same screenshot (F10)

DATE_RE = r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d"


@pytest.fixture
def shots(live, no_real_default, tmp_path) -> Path:
    """tmp/shots, saved as the watched folder through the settings route."""
    folder = tmp_path / "shots"
    folder.mkdir()
    assert put_settings(live, {"watch_folder": str(folder)}).status == 200
    return folder


def watched_import(live, folder: Path, name: str = "Screenshot from 2026-10-17 14-21-07.png", data: bytes | None = None) -> dict:
    """A screenshot saved into `folder` and imported by a watcher over it."""
    w = captures.Watcher(captures.CaptureStore(live.data_dir), folder, clock=lambda: time.time() - 10)
    (folder / name).write_bytes(data or png(12, 9))
    w.poll_once()
    (c,) = w.poll_once()
    return c


def delete(live, cid: str, dry_run: bool = False, headers: dict | None = None):
    return live.request("DELETE", f"/api/captures/{cid}" + ("?dry_run=1" if dry_run else ""), headers=headers)


def trashed(trash: Path) -> list[str]:
    return sorted(p.name for p in (trash / "files").iterdir()) if (trash / "files").is_dir() else []


def info_of(trash: Path, name: str) -> dict[str, str]:
    lines = (trash / "info" / (name + ".trashinfo")).read_text(encoding="utf-8").splitlines()
    assert lines[0] == "[Trash Info]"
    return dict(line.split("=", 1) for line in lines[1:])


def test_a_watched_import_is_deleted_with_its_original_moved_to_the_trash(live, shots, tmp_trash):
    data = png(12, 9)
    c = watched_import(live, shots, data=data)
    original, copy = shots / c["name"], Path(c["path"])
    want = {"trash": [str(original)], "remove": [str(copy)], "original": str(original), "original_kept": None, "issue": None}
    res = delete(live, c["id"], dry_run=True)
    assert res.status == 200, res.text
    assert json.loads(res.body) == want
    # the dry run moved and deleted nothing
    assert original.read_bytes() == data and copy.is_file() and trashed(tmp_trash) == []
    assert [x["id"] for x in capture_list(live)] == [c["id"]]
    res = delete(live, c["id"])
    assert res.status == 200, res.text
    assert json.loads(res.body) == want
    assert not original.exists() and not copy.exists()
    assert not (live.data_dir / "captures" / (c["id"] + ".json")).exists()
    assert trashed(tmp_trash) == [c["name"]]                          # exactly one copy, under its own name
    assert (tmp_trash / "files" / c["name"]).read_bytes() == data
    info = info_of(tmp_trash, c["name"])
    assert info["Path"] == str(original).replace(" ", "%20")
    assert capture_list(live) == []
    assert delete(live, c["id"]).status == 404


def test_an_original_changed_since_import_is_kept_and_the_stored_copy_goes_to_the_trash(live, shots, tmp_trash):
    data = png(12, 9)
    c = watched_import(live, shots, data=data)
    original = shots / c["name"]
    edited = bytearray(data)
    edited[-20] ^= 0xFF                                                # one byte edited, the size the same
    original.write_bytes(bytes(edited))
    got = json.loads(delete(live, c["id"], dry_run=True).body)
    assert (got["original"], got["original_kept"]) == (None, f"{original} changed since it was captured")
    original.write_bytes(png(30, 30))                                  # a new file renamed over it
    got = json.loads(delete(live, c["id"], dry_run=True).body)
    assert got == {"trash": [c["path"]], "remove": [], "original": None,
                   "original_kept": f"{original} changed since it was captured", "issue": None}
    assert json.loads(delete(live, c["id"]).body) == got
    assert original.read_bytes() == png(30, 30)                        # untouched
    assert trashed(tmp_trash) == [c["name"]]
    assert (tmp_trash / "files" / c["name"]).read_bytes() == data     # the stored copy, under the capture's name
    assert info_of(tmp_trash, c["name"])["Path"] == str((live.data_dir / "captures").resolve() / c["name"]).replace(" ", "%20")
    assert not Path(c["path"]).exists()


def test_a_recorded_original_that_is_gone_says_so(live, shots, tmp_trash):
    c = watched_import(live, shots)
    (shots / c["name"]).unlink()
    got = json.loads(delete(live, c["id"], dry_run=True).body)
    assert got["original"] is None and got["original_kept"] == f"{shots / c['name']} not found"
    assert got["trash"] == [c["path"]]


def old_json(live, data: bytes, name: str) -> dict:
    """A capture stored before sources were recorded: its json has no `source` key (nor `via`)."""
    c = captures.CaptureStore(live.data_dir).add(data, name, time.time())
    file = live.data_dir / "captures" / (c["id"] + ".json")
    raw = json.loads(file.read_text())
    del raw["source"], raw["via"]
    file.write_text(json.dumps(raw))
    return c


def test_an_old_capture_without_source_matches_its_name_in_the_watched_folder_only_on_identical_bytes(live, shots, tmp_path, tmp_trash):
    data = png(7, 7)
    same = old_json(live, data, "same.png")
    (shots / "same.png").write_bytes(data)
    differs = old_json(live, data, "differs.png")
    (shots / "differs.png").write_bytes(png(8, 8))
    elsewhere = old_json(live, data, "elsewhere.png")
    (tmp_path / "elsewhere.png").write_bytes(data)                     # same bytes, but not in the watched folder
    assert capture_list(live)[0]["source"] is None                     # an old json reads as null
    got = json.loads(delete(live, same["id"], dry_run=True).body)
    assert (got["original"], got["original_kept"], got["trash"]) == (str(shots / "same.png"), None, [str(shots / "same.png")])
    got = json.loads(delete(live, differs["id"], dry_run=True).body)
    assert (got["original"], got["original_kept"]) == (None, f"{shots / 'differs.png'} changed since it was captured")
    got = json.loads(delete(live, elsewhere["id"], dry_run=True).body)
    assert (got["original"], got["original_kept"], got["trash"]) == (None, f"{shots / 'elsewhere.png'} not found", [elsewhere["path"]])
    for c in (same, differs, elsewhere):
        assert delete(live, c["id"]).status == 200
    assert not (shots / "same.png").exists()
    assert (shots / "differs.png").read_bytes() == png(8, 8)
    assert (tmp_path / "elsewhere.png").read_bytes() == data
    assert trashed(tmp_trash) == ["differs.png", "elsewhere.png", "same.png"]


def test_a_paste_moves_only_its_stored_copy_to_the_trash(live, shots, tmp_trash):
    data = png(5, 5)
    c = json.loads(post_image(live, data, name="Pasted%2012%3A00%3A00.png").body)
    assert c["source"] is None
    got = json.loads(delete(live, c["id"], dry_run=True).body)
    assert got == {"trash": [c["path"]], "remove": [], "original": None, "original_kept": None, "issue": None}
    assert delete(live, c["id"]).status == 200
    assert trashed(tmp_trash) == ["Pasted 12:00:00.png"]
    assert (tmp_trash / "files" / "Pasted 12:00:00.png").read_bytes() == data
    assert sorted(p.name for p in shots.iterdir()) == []


def test_a_symlink_original_is_refused_and_left_alone(live, shots, tmp_path, tmp_trash):
    data = png(6, 4)
    c = watched_import(live, shots, data=data)
    original = shots / c["name"]
    target = tmp_path / "elsewhere.png"
    target.write_bytes(data)
    original.unlink()
    original.symlink_to(target)                                        # same bytes behind a link
    got = json.loads(delete(live, c["id"], dry_run=True).body)
    assert (got["original"], got["original_kept"]) == (None, f"{original} is a symbolic link, not the file itself")
    assert delete(live, c["id"]).status == 200
    assert original.is_symlink() and target.read_bytes() == data
    assert trashed(tmp_trash) == [c["name"]]


def test_a_capture_with_an_issue_can_be_deleted_and_the_dry_run_names_the_issue(live, shots, tmp_trash):
    c = json.loads(post_image(live, png(2, 2), name="a.png").body)
    assert patch(live, c["id"], b'{"issue": "DASH-D1-042"}').status == 200
    assert json.loads(delete(live, c["id"], dry_run=True).body)["issue"] == "DASH-D1-042"
    assert delete(live, c["id"]).status == 200
    assert capture_list(live) == []


def test_delete_of_an_unknown_id_is_404_and_a_foreign_origin_is_403(live, shots, tmp_trash):
    c = watched_import(live, shots)
    assert delete(live, "c000000000000").status == 404
    assert delete(live, "c000000000000", dry_run=True).status == 404
    assert delete(live, "..%2F..%2Ftoken").status == 404
    assert delete(live, c["id"], headers={"Origin": ORIGIN_EVIL}).status == 403
    assert delete(live, c["id"], dry_run=True, headers={"Origin": ORIGIN_EVIL}).status == 403
    assert delete(live, c["id"], headers={"Origin": f"http://127.0.0.1:{live.port}"}).status == 200
    assert trashed(tmp_trash) == [c["name"]]


def test_a_failed_move_answers_500_and_leaves_the_store_and_the_original_untouched(live, shots, tmp_trash, monkeypatch):
    data = png(9, 9)
    c = watched_import(live, shots, data=data)
    pasted = json.loads(post_image(live, png(3, 3), name="p.png").body)

    real_rename = os.rename

    def refuse_the_trash(src, dst):
        if Path(dst).is_relative_to(tmp_trash):
            raise PermissionError(13, "Permission denied")
        return real_rename(src, dst)

    monkeypatch.setattr(os, "rename", refuse_the_trash)
    for cap in (c, pasted):
        res = delete(live, cap["id"])
        assert res.status == 500, res.text
        assert "to the trash: Permission denied" in json.loads(res.body)["error"]
    assert sorted(p.name for p in (live.data_dir / "captures").iterdir() if p.name.startswith(".")) == []   # put back

    def refuse_all(src, dst):
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(os, "rename", refuse_all)                     # the store itself cannot be written
    res = delete(live, c["id"])
    assert res.status == 500
    assert json.loads(res.body)["error"] == f"cannot delete the stored copy {c['path']}: Permission denied"
    assert (shots / c["name"]).read_bytes() == data
    assert sorted(x["id"] for x in capture_list(live)) == sorted([c["id"], pasted["id"]])
    assert Path(c["path"]).is_file() and Path(pasted["path"]).is_file()
    assert trashed(tmp_trash) == [] and list((tmp_trash / "info").iterdir()) == []   # no info file left behind


def test_where_there_is_no_system_trash_delete_is_501_and_moves_nothing(live, shots, tmp_trash, monkeypatch):
    c = watched_import(live, shots)
    monkeypatch.setattr(captures, "TRASH_SUPPORTED", False)
    assert delete(live, c["id"], dry_run=True).status == 200
    res = delete(live, c["id"])
    assert res.status == 501
    assert json.loads(res.body) == {"error": "the system trash is not supported here"}
    assert (shots / c["name"]).is_file() and Path(c["path"]).is_file()
    assert [x["id"] for x in capture_list(live)] == [c["id"]]
    assert not tmp_trash.exists()


# -- the trash itself (freedesktop.org Trash specification 1.0)

def test_the_trashinfo_holds_the_percent_encoded_path_and_the_local_deletion_date(tmp_path, tmp_trash):
    import re
    folder = tmp_path / "Bilder mit 100% Ä"
    folder.mkdir()
    f = folder / "Shot #1 ü.png"
    f.write_bytes(b"x")
    got = captures.move_to_trash(f, f.name, str(f))
    assert got == tmp_trash / "files" / "Shot #1 ü.png" and got.read_bytes() == b"x" and not f.exists()
    raw = (tmp_trash / "info" / "Shot #1 ü.png.trashinfo").read_text(encoding="utf-8")
    lines = raw.splitlines()
    assert lines[0] == "[Trash Info]" and len(lines) == 3 and raw.endswith("\n")
    assert lines[1] == "Path=" + str(tmp_path).replace(" ", "%20") + "/Bilder%20mit%20100%25%20%C3%84/Shot%20%231%20%C3%BC.png"
    assert re.fullmatch("DeletionDate=" + DATE_RE, lines[2])
    assert (os.stat(tmp_trash / "info" / "Shot #1 ü.png.trashinfo").st_mode & 0o777) == 0o600


def test_a_name_clash_in_the_trash_takes_the_next_number(tmp_path, tmp_trash):
    names = []
    for i in range(3):
        f = tmp_path / "shot.png"
        f.write_bytes(bytes([i]))
        names.append(captures.move_to_trash(f, "shot.png", str(f)).name)
    assert names == ["shot.png", "shot.2.png", "shot.3.png"]
    assert [(tmp_trash / "files" / n).read_bytes() for n in names] == [b"\x00", b"\x01", b"\x02"]
    assert sorted(p.name for p in (tmp_trash / "info").iterdir()) == [n + ".trashinfo" for n in sorted(names)]
    # a file left in files/ without its info file is not overwritten
    (tmp_trash / "files" / "lone.png").write_bytes(b"old")
    f = tmp_path / "lone.png"
    f.write_bytes(b"new")
    assert captures.move_to_trash(f, "lone.png", str(f)).name == "lone.2.png"
    assert (tmp_trash / "files" / "lone.png").read_bytes() == b"old"
    assert not (tmp_trash / "info" / "lone.png.trashinfo").exists()


def test_a_file_on_another_filesystem_goes_to_the_trash_of_its_own_disk(tmp_path, tmp_trash, monkeypatch):
    import errno
    topdir = tmp_path / "usb"
    topdir.mkdir()
    f = topdir / "shots" / "s.png"
    f.parent.mkdir()
    f.write_bytes(b"img")
    real_rename = os.rename

    def cross_device(src, dst):
        if Path(dst).is_relative_to(tmp_trash):
            raise OSError(errno.EXDEV, "Invalid cross-device link")
        return real_rename(src, dst)

    monkeypatch.setattr(os, "rename", cross_device)
    monkeypatch.setattr(captures, "_mount_point", lambda path: topdir)
    got = captures.move_to_trash(f, "s.png", str(f))
    own = topdir / f".Trash-{os.getuid()}"
    assert got == own / "files" / "s.png" and got.read_bytes() == b"img" and not f.exists()
    assert (os.stat(own).st_mode & 0o777) == 0o700
    assert info_of(own, "s.png")["Path"] == str(f)
    assert list((tmp_trash / "info").iterdir()) == []                 # the home trash kept no info file
    # when the disk's own trash cannot be made either, nothing moves
    g = topdir / "shots" / "t.png"
    g.write_bytes(b"img2")
    monkeypatch.setattr(captures, "_mount_point", lambda path: tmp_path / "not-a-dir.txt")
    (tmp_path / "not-a-dir.txt").write_text("a file, so no trash can be made under it")
    with pytest.raises(captures.TrashFailed, match="on its own disk"):
        captures.move_to_trash(g, "t.png", str(g))
    assert g.read_bytes() == b"img2"


def test_the_mount_point_is_the_top_of_the_files_own_filesystem(tmp_path):
    f = tmp_path / "x.png"
    f.write_bytes(b"x")
    top = REAL_MOUNT_POINT(f)
    assert os.path.ismount(top) and f.is_relative_to(top)
    assert all(not os.path.ismount(p) for p in f.parents if p != top and p.is_relative_to(top))


# -- Duplicate (DASH-D1-038)

def duplicate(live, cid: str, headers: dict | None = None):
    return live.request("POST", f"/api/captures/{cid}/duplicate", headers=headers)


def test_duplicate_makes_a_new_capture_of_the_stored_bytes_beside_the_original(live, shots, tmp_trash):
    data = png(14, 10)
    c = watched_import(live, shots, name="shot.png", data=data)
    assert patch(live, c["id"], b'{"issue": "I-07"}').status == 200
    res = duplicate(live, c["id"])
    assert res.status == 200, res.text
    d = json.loads(res.body)
    assert d["id"] != c["id"] and captures.ID_RE.fullmatch(d["id"])
    assert (d["name"], d["time"], d["issue"], d["source"], d["w"], d["h"]) == ("shot (copy).png", c["time"], None, None, 14, 10)
    assert (c["via"], d["via"]) == ("watched", "duplicate")
    assert Path(d["path"]).read_bytes() == data and d["path"] != c["path"]
    assert json.loads((live.data_dir / "captures" / (d["id"] + ".json")).read_text()) == d
    assert {x["id"] for x in capture_list(live)} == {c["id"], d["id"]}
    assert json.loads(duplicate(live, d["id"]).body)["name"] == "shot (copy) (copy).png"
    assert duplicate(live, "c000000000000").status == 404
    assert duplicate(live, c["id"], headers={"Origin": ORIGIN_EVIL}).status == 403


def test_deleting_a_duplicate_leaves_the_original_capture_and_its_file_alone(live, shots, tmp_trash):
    data = png(14, 10)
    c = watched_import(live, shots, name="shot.png", data=data)
    d = json.loads(duplicate(live, c["id"]).body)
    got = json.loads(delete(live, d["id"], dry_run=True).body)
    assert got == {"trash": [d["path"]], "remove": [], "original": None, "original_kept": None, "issue": None}
    assert delete(live, d["id"]).status == 200
    assert trashed(tmp_trash) == ["shot (copy).png"]
    assert (shots / "shot.png").read_bytes() == data
    assert Path(c["path"]).read_bytes() == data
    assert [x["id"] for x in capture_list(live)] == [c["id"]]


def test_a_capture_with_a_null_source_is_never_matched_by_name(live, shots, tmp_trash):
    # a drop of a file from the watched folder: same name, same bytes, but its json says source null
    data = png(7, 7)
    (shots / "dropped.png").write_bytes(data)
    c = json.loads(post_image(live, data, name="dropped.png").body)
    assert json.loads((live.data_dir / "captures" / (c["id"] + ".json")).read_text())["source"] is None
    got = json.loads(delete(live, c["id"], dry_run=True).body)
    assert (got["original"], got["original_kept"], got["trash"]) == (None, None, [c["path"]])
    assert delete(live, c["id"]).status == 200
    assert (shots / "dropped.png").read_bytes() == data


# -- review round 1 (DASH-D1-008 F11-F14)

def test_the_mount_point_of_a_file_behind_a_symlinked_folder_is_its_real_disks_top(tmp_path, monkeypatch):
    # ~/Pictures is a link onto a second disk; os.stat follows links, so the device check is faked the same way
    disk, home = tmp_path / "disk", tmp_path / "home"
    (disk / "data" / "Pictures" / "Screenshots").mkdir(parents=True)
    home.mkdir()
    (home / "Pictures").symlink_to(disk / "data" / "Pictures")
    f = home / "Pictures" / "Screenshots" / "s.png"
    f.write_bytes(b"x")
    monkeypatch.setattr(captures, "_dev", lambda p: 2 if Path(os.path.realpath(p)).is_relative_to(disk) else 1)
    assert REAL_MOUNT_POINT(f) == disk                                 # not home/Pictures, where no trash is ever read


def test_a_name_too_long_for_the_trash_is_shortened_keeping_its_extension(live, shots, tmp_trash):
    long = "画" * 200 + ".png"                                          # 600 bytes; the upload cap is 200 characters
    assert len(long.encode()) > 255
    got = []
    for _ in range(2):
        (shots / "a").write_bytes(b"x")
        got.append(captures.move_to_trash(shots / "a", long, str(shots / long)))
    for g in got:
        assert g.suffix == ".png" and len((g.name + ".trashinfo").encode()) <= 255
        assert g.name.encode().decode("utf-8") == g.name and g.name.startswith("画" * 70)
    assert got[1].name.endswith(".2.png") and got[0].name != got[1].name
    assert info_of(tmp_trash, got[0].name)["Path"].endswith("%E7%94%BB.png")   # the Path keeps the full name
    # and a capture with such a name can be deleted
    c = captures.CaptureStore(live.data_dir).add(png(3, 3), long, time.time())
    assert delete(live, c["id"]).status == 200
    assert capture_list(live) == []


def test_a_retry_after_the_stored_copy_could_not_be_removed_trashes_nothing_again(live, shots, tmp_trash, monkeypatch):
    data = png(9, 9)
    c = watched_import(live, shots, data=data)
    real_unlink = os.unlink

    def stuck(path, *args, **kwargs):
        if str(path).endswith(".deleting"):
            raise PermissionError(13, "Permission denied")
        return real_unlink(path, *args, **kwargs)

    monkeypatch.setattr(os, "unlink", stuck)
    res = delete(live, c["id"])
    assert res.status == 500
    assert json.loads(res.body)["error"].startswith(f"{shots / c['name']} is in the trash, but the stored copy ")
    assert trashed(tmp_trash) == [c["name"]] and not (shots / c["name"]).exists()
    monkeypatch.setattr(os, "unlink", real_unlink)
    aside = (live.data_dir / "captures" / f".{c['id']}.png.deleting").resolve()
    got = json.loads(delete(live, c["id"], dry_run=True).body)
    assert (got["trash"], got["remove"], got["original"]) == ([], [str(aside)], None)
    assert got["original_kept"] == f"{shots / c['name']} not found"
    assert delete(live, c["id"]).status == 200
    assert trashed(tmp_trash) == [c["name"]]                           # still exactly one copy
    assert (tmp_trash / "files" / c["name"]).read_bytes() == data
    assert sorted(p.name for p in (live.data_dir / "captures").iterdir()) == []
    assert capture_list(live) == []


@pytest.fixture
def other_disk(tmp_path, tmp_trash, monkeypatch):
    """(topdir, file): a file on 'another disk' (the home trash answers EXDEV) whose top folder is topdir."""
    import errno
    topdir = tmp_path / "usb"
    (topdir / "shots").mkdir(parents=True)
    f = topdir / "shots" / "s.png"
    f.write_bytes(b"img")
    real_rename = os.rename

    def cross_device(src, dst):
        if Path(dst).is_relative_to(tmp_trash):
            raise OSError(errno.EXDEV, "Invalid cross-device link")
        return real_rename(src, dst)

    monkeypatch.setattr(os, "rename", cross_device)
    monkeypatch.setattr(captures, "_mount_point", lambda path: topdir)
    return topdir, f


def test_the_shared_sticky_trash_of_the_disk_is_tried_first(other_disk):
    topdir, f = other_disk
    (topdir / ".Trash").mkdir()
    os.chmod(topdir / ".Trash", 0o1777)
    got = captures.move_to_trash(f, "s.png", str(f))
    assert got == topdir / ".Trash" / str(os.getuid()) / "files" / "s.png"
    assert info_of(topdir / ".Trash" / str(os.getuid()), "s.png")["Path"] == str(f)
    assert not (topdir / f".Trash-{os.getuid()}").exists()


@pytest.mark.parametrize("shape", ["no sticky bit", "a symlink", "a file"])
def test_a_shared_trash_that_is_not_a_sticky_directory_is_passed_over(other_disk, tmp_path, shape):
    topdir, f = other_disk
    if shape == "no sticky bit":
        (topdir / ".Trash").mkdir()
        os.chmod(topdir / ".Trash", 0o777)
    elif shape == "a symlink":
        (tmp_path / "sticky").mkdir()
        os.chmod(tmp_path / "sticky", 0o1777)
        (topdir / ".Trash").symlink_to(tmp_path / "sticky")
    else:
        (topdir / ".Trash").write_text("x")
    got = captures.move_to_trash(f, "s.png", str(f))
    assert got == topdir / f".Trash-{os.getuid()}" / "files" / "s.png"
    assert not (topdir / ".Trash" / str(os.getuid())).exists()


# -- review round 2 (DASH-D1-008 F15-F17)

def test_setting_an_issue_keeps_an_old_capture_stored_before_sources(live, shots, tmp_trash):
    data = png(7, 7)
    found = old_json(live, data, "found.png")
    (shots / "found.png").write_bytes(data)
    missing = old_json(live, data, "missing.png")
    for c in (found, missing):
        assert patch(live, c["id"], b'{"issue": "I-03"}').status == 200
        assert patch(live, c["id"], b'{"issue": null}').status == 200
        raw = json.loads((live.data_dir / "captures" / (c["id"] + ".json")).read_text())
        assert "source" not in raw and raw["issue"] is None            # the record as it was, issue aside
    assert json.loads(patch(live, found["id"], b'{"issue": "I-04"}').body)["source"] is None   # the answer still carries the key
    got = json.loads(delete(live, found["id"], dry_run=True).body)
    assert (got["original"], got["original_kept"], got["issue"]) == (str(shots / "found.png"), None, "I-04")
    got = json.loads(delete(live, missing["id"], dry_run=True).body)
    assert (got["original"], got["original_kept"]) == (None, f"{shots / 'missing.png'} not found")


@pytest.mark.parametrize("shape", ["a symlink", "not this user's", "a file"])
def test_an_existing_shared_trash_folder_must_be_this_users_own_directory(other_disk, tmp_path, monkeypatch, shape):
    topdir, f = other_disk
    (topdir / ".Trash").mkdir()
    os.chmod(topdir / ".Trash", 0o1777)
    uid = os.getuid()
    if shape == "a symlink":
        (tmp_path / "elsewhere").mkdir()
        (topdir / ".Trash" / str(uid)).symlink_to(tmp_path / "elsewhere")
    elif shape == "not this user's":
        uid += 1                                                       # the folder is made by this user, under another uid's name
        monkeypatch.setattr(os, "getuid", lambda: uid)
        (topdir / ".Trash" / str(uid)).mkdir()
    else:
        (topdir / ".Trash" / str(uid)).write_text("x")
    got = captures.move_to_trash(f, "s.png", str(f))
    assert got == topdir / f".Trash-{uid}" / "files" / "s.png"
    assert not (tmp_path / "elsewhere" / "files").exists()


def test_the_shared_trash_folder_of_this_user_is_used_when_it_exists(other_disk):
    topdir, f = other_disk
    (topdir / ".Trash" / str(os.getuid())).mkdir(parents=True)
    os.chmod(topdir / ".Trash", 0o1777)
    assert captures.move_to_trash(f, "s.png", str(f)) == topdir / ".Trash" / str(os.getuid()) / "files" / "s.png"


def test_a_disks_own_trash_folder_that_is_a_link_is_not_used(other_disk, tmp_path):
    topdir, f = other_disk
    (tmp_path / "elsewhere").mkdir()
    (topdir / f".Trash-{os.getuid()}").symlink_to(tmp_path / "elsewhere")
    with pytest.raises(captures.TrashFailed, match="is not a folder this user owns"):
        captures.move_to_trash(f, "s.png", str(f))
    assert f.read_bytes() == b"img" and not (tmp_path / "elsewhere" / "files").exists()


def test_when_the_stored_copy_cannot_be_put_back_the_trash_error_is_still_the_answer(live, shots, tmp_trash, monkeypatch, capsys):
    data = png(9, 9)
    c = watched_import(live, shots, data=data)
    real_rename = os.rename

    def refuse(src, dst):
        if Path(dst).is_relative_to(tmp_trash):
            raise PermissionError(13, "Permission denied")
        if str(src).endswith(".deleting"):
            raise PermissionError(13, "Permission denied (the put-back)")
        return real_rename(src, dst)

    monkeypatch.setattr(os, "rename", refuse)
    res = delete(live, c["id"])
    assert res.status == 500
    assert json.loads(res.body)["error"] == f"cannot move {shots / c['name']} to the trash: Permission denied"
    aside = live.data_dir / "captures" / f".{c['id']}.png.deleting"
    assert f"captures: cannot put the stored copy back at {c['path']} (it is {aside}): " in capsys.readouterr().err
    assert (shots / c["name"]).read_bytes() == data                    # the original is where it was
    # called directly: the trash error is raised, the failed put-back chained into it as its cause
    (shots / "second.png").write_bytes(png(5, 5))
    store = captures.CaptureStore(live.data_dir)
    d = store.add(png(5, 5), "second.png", time.time(), source=str(shots / "second.png"))
    with pytest.raises(captures.TrashFailed, match="to the trash: Permission denied$") as raised:
        store.delete(d["id"], shots)
    assert str(raised.value.__cause__) == "[Errno 13] Permission denied (the put-back)"


# -- how a capture came in: `via` (DASH-D1-022)

def test_an_upload_records_the_via_its_header_names_and_anything_else_as_pasted(live):
    def via(header: str | None) -> str:
        c = json.loads(post_image(live, png(2, 2), headers=None if header is None else {"X-Capture-Via": header}).body)
        assert json.loads((live.data_dir / "captures" / (c["id"] + ".json")).read_text())["via"] == c["via"]
        return c["via"]
    assert via("pasted") == "pasted"
    assert via("dropped") == "dropped"
    assert via(" dropped ") == "dropped"
    for other in (None, "", "watched", "duplicate", "Dropped", "drop"):
        assert via(other) == "pasted", other


def test_the_store_refuses_an_unknown_via_and_writes_nothing(tmp_path):
    with pytest.raises(ValueError, match="unknown via"):
        captures.CaptureStore(tmp_path).add(png(2, 2), "x.png", time.time(), via="emailed")
    assert not (tmp_path / "captures").exists() or stored(tmp_path) == []


def old_capture(data_dir: Path, raw: dict) -> Path:
    """A json as an earlier dashboard wrote it (no `via`, perhaps no `source`) beside its image."""
    root = data_dir / "captures"
    root.mkdir(parents=True, exist_ok=True)
    (root / (raw["id"] + ".png")).write_bytes(png(3, 3))
    file = root / (raw["id"] + ".json")
    file.write_text(json.dumps({"name": "old.png", "path": str(root / (raw["id"] + ".png")), "w": 3, "h": 3,
                                "time": "2026-10-01T10:00:00.000Z", "issue": None, **raw}))
    return file


def test_a_capture_stored_before_via_reads_as_watched_or_pasted_and_its_json_is_never_rewritten(live):
    cases = {
        "c0000000000a1": ({}, "watched", None),                                 # stored before sources
        "c0000000000a2": ({"source": "/home/u/Pictures/Screenshots/a.png"}, "watched", "/home/u/Pictures/Screenshots/a.png"),
        "c0000000000a3": ({"source": None}, "pasted", None),                    # a paste, a drop or a duplicate
        "c0000000000a4": ({"source": ""}, "pasted", None),
    }
    files = {cid: old_capture(live.data_dir, {"id": cid, **extra}) for cid, (extra, _, _) in cases.items()}
    before = {cid: f.read_bytes() for cid, f in files.items()}
    got = {c["id"]: c for c in capture_list(live)}
    for cid, (_, via, source) in cases.items():
        assert got[cid]["via"] == via, cid
        assert (got[cid]["source"] or None) == source, cid
        assert live.request("GET", "/api/captures/" + cid + "/image").status == 200, cid
    # reading, and the store's own read, rewrite nothing
    store = captures.CaptureStore(live.data_dir)
    assert [store.get(cid)["via"] for cid in cases] == [v for _, v, _ in cases.values()]
    assert {cid: f.read_bytes() for cid, f in files.items()} == before
    # setting an issue writes the issue only: the json still has no via
    res = patch(live, "c0000000000a1", b'{"issue": "I-09"}')
    assert res.status == 200 and json.loads(res.body)["via"] == "watched"
    raw = json.loads(files["c0000000000a1"].read_text())
    assert raw["issue"] == "I-09" and "via" not in raw and "source" not in raw
