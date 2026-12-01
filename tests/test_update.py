"""Aggiornamento in un clic: scelta del pacchetto, scaricamento, controllo su GitHub."""
import io
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from beatsync import update  # noqa: E402

ASSETS = {"BeatSync_Windows.zip": "u1", "BeatSync_Windows_Setup.exe": "u2",
          "BeatSync_Mac_Intel.zip": "u3", "BeatSync_Mac_AppleSilicon.zip": "u4",
          "BeatSync_Guida.pdf": "u5"}


def test_asset_for_this_computer():
    f = update.asset_for_this_computer
    assert f(ASSETS, "win32", "AMD64") == "BeatSync_Windows_Setup.exe"
    assert f(ASSETS, "darwin", "arm64") == "BeatSync_Mac_AppleSilicon.zip"
    assert f(ASSETS, "darwin", "x86_64") == "BeatSync_Mac_Intel.zip"
    assert f(ASSETS, "linux", "x86_64") is None
    assert f({"BeatSync_Windows.zip": "u"}, "win32", "AMD64") is None     # niente installer
    assert f({}, "darwin", "arm64") is None


def test_download_with_progress(tmp_path):
    src = tmp_path / "pacchetto.bin"
    data = os.urandom(300_000)
    src.write_bytes(data)
    seen = []
    dest = str(tmp_path / "scaricato.bin")
    update.download(src.as_uri(), dest, progress=lambda d, t: seen.append(d))
    assert open(dest, "rb").read() == data and not os.path.exists(dest + ".part")
    assert seen and seen[-1] == len(data)


def test_check_reads_assets_and_caches(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.delenv("BEATSYNC_NO_UPDATE", raising=False)
    calls = []
    payload = {"tag_name": "v99.0", "html_url": "https://example.invalid/r",
               "assets": [{"name": k, "browser_download_url": v} for k, v in ASSETS.items()]}

    class R(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake_urlopen(req, timeout=0):
        calls.append(req)
        return R(json.dumps(payload).encode())
    monkeypatch.setattr(update.urllib.request, "urlopen", fake_urlopen)
    tag, url, assets = update.check(force=True, with_assets=True)
    assert tag == "v99.0" and assets == ASSETS
    assert update.check() == ("v99.0", "https://example.invalid/r")       # dalla memoria
    assert update.check(with_assets=True)[2] == ASSETS and len(calls) == 1


def test_source_run_does_not_self_update(monkeypatch):
    monkeypatch.delattr(sys, "frozen", raising=False)
    assert update.can_self_update() is False
