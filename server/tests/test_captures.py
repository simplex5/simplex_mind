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


@pytest.fixture(autouse=True)
def no_watchers_left(monkeypatch):
    """Each test starts with no registered watcher and leaves none behind."""
    monkeypatch.setattr(captures, "_watchers", {})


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
    assert set(c) == {"id", "name", "path", "w", "h", "time", "issue"}
    assert (c["name"], c["w"], c["h"], c["issue"]) == ("Screenshot from 2026-10-17 14-21-07.png", 120, 80, None)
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
def no_real_default(tmp_path, monkeypatch):
    """The default folder is a tmp one, so no test looks at the user's own Pictures folder."""
    default = tmp_path / "default-shots"
    monkeypatch.setattr(settings, "default_watch_folder", lambda: default)
    return default


def test_settings_answers_the_default_folder_before_anything_is_saved(live, no_real_default):
    res = live.request("GET", "/api/settings")
    assert res.status == 200
    assert json.loads(res.body) == {"watch_folder": str(no_real_default), "watch_folder_display": str(no_real_default),
                                    "watch_folder_exists": False}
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
