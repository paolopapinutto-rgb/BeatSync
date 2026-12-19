"""Aggiornamento leggero: zip del solo codice, controlli, cartella app e avvio dalla base."""
import hashlib
import importlib.util
import io
import json
import os
import sys
import zipfile

import pytest

RADICE = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, RADICE)
sys.path.insert(0, os.path.join(RADICE, "scripts"))
from beatsync import update  # noqa: E402
import crea_app_zip  # noqa: E402
import prova_base  # noqa: E402


def _avvio():
    spec = importlib.util.spec_from_file_location("avvio", os.path.join(RADICE, "base", "avvio.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _zip(tmp_path, init=None, extra=None, nome="app.zip"):
    """Zip come quello della release; init/extra sostituiscono o aggiungono file."""
    p = tmp_path / nome
    crea_app_zip.crea(str(p))
    if init is None and not extra:
        return p
    with zipfile.ZipFile(p) as z:
        files = {n: z.read(n) for n in z.namelist()}
    if init is not None:
        files["app/beatsync/__init__.py"] = init.encode()
    files.update({k: v.encode() for k, v in (extra or {}).items()})
    with zipfile.ZipFile(p, "w") as z:
        for n, b in files.items():
            z.writestr(n, b)
    return p


INIT = '__version__ = "9.9.9"\n__build__ = 500\n__canale__ = None\nBASE_MINIMA = %d\n'


def test_zip_contiene_solo_il_codice_e_la_guida(tmp_path):
    p = _zip(tmp_path)
    with zipfile.ZipFile(p) as z:
        nomi = z.namelist()
    assert "app/beatsync/__init__.py" in nomi and "app/beatsync/gui.py" in nomi
    assert "app/beatsync/BeatSync_Guida.pdf" in nomi     # «Apri la guida» della versione giusta
    assert all(n.startswith("app/beatsync/") and n.endswith((".py", ".pdf")) for n in nomi)
    assert p.stat().st_size < 600 * 1024                 # niente modelli né librerie


def test_la_guida_arriva_con_l_aggiornamento(tmp_path):
    root = tmp_path / "dati"
    update.install_app_zip(str(_zip(tmp_path)), root=str(root), base=1)
    assert (root / "app" / "beatsync" / "BeatSync_Guida.pdf").stat().st_size > 10000


def test_installa_e_tiene_la_precedente(tmp_path):
    root = tmp_path / "dati"
    info = update.install_app_zip(str(_zip(tmp_path, INIT % 1)), root=str(root), base=1)
    assert info == {"versione": "9.9.9", "build": 500, "base": 1}
    assert (root / "app" / "beatsync" / "gui.py").is_file()
    update.install_app_zip(str(_zip(tmp_path, INIT.replace("500", "501") % 1, nome="b.zip")),
                           root=str(root), base=1)
    assert "__build__ = 501" in (root / "app" / "beatsync" / "__init__.py").read_text()
    assert "__build__ = 500" in (root / "app_precedente" / "beatsync" / "__init__.py").read_text()
    assert sorted(os.listdir(root)) == ["app", "app_precedente"]      # niente cartelle temporanee


def test_impronta_sha256(tmp_path):
    p = _zip(tmp_path, INIT % 1)
    giusta = hashlib.sha256(p.read_bytes()).hexdigest()
    update.install_app_zip(str(p), sha256=giusta, root=str(tmp_path / "ok"), base=1)
    with pytest.raises(update.UpdateError, match="impronta"):
        update.install_app_zip(str(p), sha256="0" * 64, root=str(tmp_path / "no"), base=1)
    assert not (tmp_path / "no" / "app").exists()


@pytest.mark.parametrize("init,extra,motivo", [
    (INIT % 7, None, "base 7"),
    (None, {"app/../fuori.py": "x = 1\n"}, "percorso non valido"),
    (None, {"altro/x.py": "x = 1\n"}, "percorso non valido"),
    (None, {"app/beatsync/gui.py": "def rotto(:\n"}, "non è valido"),
])
def test_zip_rifiutati(tmp_path, init, extra, motivo):
    root = tmp_path / "dati"
    (root / "app" / "beatsync").mkdir(parents=True)
    (root / "app" / "beatsync" / "__init__.py").write_text("vecchia")
    with pytest.raises(update.UpdateError, match=motivo):
        update.install_app_zip(str(_zip(tmp_path, init, extra)), root=str(root), base=1)
    assert (root / "app" / "beatsync" / "__init__.py").read_text() == "vecchia"


def test_zip_rovinato(tmp_path):
    p = tmp_path / "rotto.zip"
    p.write_bytes(b"non sono uno zip")
    with pytest.raises(update.UpdateError, match="rovinato"):
        update.install_app_zip(str(p), root=str(tmp_path / "d"), base=1)


def _release(monkeypatch, tmp_path, body, assets=("BeatSync_App.zip",), build=10, base="1",
             canale=None, prove=None):
    """GitHub finto. prove = (corpo, build) della pre-release di prova (tag v0.9.6-test),
    che risponde all'indirizzo del suo tag e all'elenco delle release."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("BEATSYNC_NO_UPDATE", raising=False)
    monkeypatch.setenv("BEATSYNC_BASE", base)
    monkeypatch.setattr(update, "__build__", build)
    monkeypatch.setattr(update, "__canale__", canale)
    urls = []

    def rel(tag, corpo, pre=False):
        return {"tag_name": tag, "html_url": "https://example.invalid/" + tag, "body": corpo,
                "prerelease": pre,
                "assets": [{"name": n, "browser_download_url": "https://example.invalid/%s/%s"
                            % (tag, n), "digest": "sha256:" + "ab" * 32} for n in assets]}
    normale = rel("v9.9.9", body)
    prova = rel("v0.9.6-test", prove if prove is not None else body, True)

    def fake_urlopen(req, timeout=None):
        urls.append(req.full_url)
        if req.full_url == update.PROVE:
            dati = [prova, normale, rel("v0.9.1-test", NOTE.replace("build=42", "build=7"), True)]
        elif "/tags/" in req.full_url:
            dati = prova
        else:
            dati = normale
        return io.BytesIO(json.dumps(dati).encode())
    monkeypatch.setattr(update.urllib.request, "urlopen", fake_urlopen)
    return urls


NOTE = "Novità…\n\n<!-- beatsync-app versione=9.9.9 build=42 base=1 -->\n"


def test_check_light(monkeypatch, tmp_path):
    urls = _release(monkeypatch, tmp_path, NOTE)
    info = update.check_light(force=True)
    assert info["versione"] == "9.9.9" and info["build"] == 42
    assert info["url"].endswith("/BeatSync_App.zip") and info["sha256"] == "ab" * 32
    assert urls == [update.API]


@pytest.mark.parametrize("cosa", ["dal codice", "build vecchia", "base vecchia", "senza zip",
                                  "senza riga"])
def test_check_light_niente(monkeypatch, tmp_path, cosa):
    kw = {"dal codice": {"base": "0"}, "build vecchia": {"build": 42},
          "base vecchia": {"body": NOTE.replace("base=1", "base=2")},
          "senza zip": {"assets": ("BeatSync_Windows.zip",)}, "senza riga": {"body": "Novità"}}[cosa]
    body = kw.pop("body", NOTE)
    _release(monkeypatch, tmp_path, body, **kw)
    assert update.check_light(force=True) is None


def test_canale_di_prova(monkeypatch, tmp_path):
    """Le versioni di prova guardano la loro pre-release (e anche la release normale)."""
    urls = _release(monkeypatch, tmp_path, NOTE.replace("9.9.9", "0.9.6"), canale="v0.9.6-test")
    info = update.check_light(force=True)
    assert info["build"] == 42 and info["prova"]
    assert urls[-1].endswith("/releases/tags/v0.9.6-test") and update.API in urls


def test_la_prova_vede_la_release_normale(monkeypatch, tmp_path):
    """Esce la versione normale (build più alta): la prova la propone, leggera o completa."""
    _release(monkeypatch, tmp_path, NOTE.replace("build=42", "build=60"), canale="v0.9.6-test",
             prove=NOTE.replace("9.9.9", "0.9.6"))
    info = update.check_light(force=True)
    assert info["build"] == 60 and not info["prova"] and info["versione"] == "9.9.9"
    assert update.check(force=True)[0] == "v9.9.9"


def test_la_prova_non_torna_indietro(monkeypatch, tmp_path):
    """La release normale con una build più vecchia della prova installata non si propone."""
    _release(monkeypatch, tmp_path, NOTE.replace("9.9.9", update.__version__).replace("build=42", "build=30"),
             build=42, canale="v0.9.6-test")
    assert update.check_light(force=True) is None


def test_versione_normale_riceve_le_prove(monkeypatch, tmp_path):
    """Casella «Ricevi le build di prova»: spenta di base; accesa, si prende la pre-release di
    prova più nuova dall'elenco, con l'aggiornamento leggero."""
    from beatsync import config
    corpo = NOTE.replace("9.9.9", update.__version__).replace("build=42", "build=30")
    urls = _release(monkeypatch, tmp_path, corpo, build=20,
                    prove=NOTE.replace("9.9.9", update.__version__).replace("build=42", "build=50"))
    assert not update.ricevi_prove()
    assert update.check_light(force=True)["build"] == 30
    assert update.PROVE not in urls
    config.save_value("build_prova", True)
    info = update.check_light(force=True)
    assert info["build"] == 50 and info["prova"] and "/v0.9.6-test/" in info["url"]
    assert update.PROVE in urls
    config.save_value("build_prova", False)
    assert update.check_light(force=True)["build"] == 30


def test_prova_con_casella_spenta(monkeypatch, tmp_path):
    """Una versione di prova con la casella spenta guarda solo la release normale."""
    from beatsync import config
    urls = _release(monkeypatch, tmp_path, NOTE.replace("9.9.9", "0.9.6"), canale="v0.9.6-test")
    assert update.ricevi_prove()
    config.save_value("build_prova", False)
    assert update.check_light(force=True) is None
    assert urls == [update.API]


def test_stessa_cartella_della_base(monkeypatch, tmp_path):
    avvio = _avvio()
    monkeypatch.delenv("BEATSYNC_APP_DIR", raising=False)
    assert avvio.cartella_dati() == update.app_root()
    monkeypatch.setenv("BEATSYNC_APP_DIR", str(tmp_path))
    assert avvio.cartella_dati() == update.app_root() == str(tmp_path)


def test_base_legge_le_info(tmp_path):
    avvio = _avvio()
    (tmp_path / "beatsync").mkdir()
    (tmp_path / "beatsync" / "__init__.py").write_text(
        open(os.path.join(RADICE, "beatsync", "__init__.py"), encoding="utf-8").read(),
        encoding="utf-8")
    import beatsync
    assert avvio.leggi_info(str(tmp_path)) == {"versione": beatsync.__version__,
                                               "build": beatsync.__build__,
                                               "base": beatsync.BASE_MINIMA}
    assert avvio.leggi_info(str(tmp_path / "manca")) is None


@pytest.mark.skipif(importlib.util.find_spec("tkinter") is None, reason="serve tkinter")
def test_avvio_dalla_base(tmp_path):
    """La base dal codice: copia interna, cartella app più nuova, app guasta, base vecchia."""
    p = _zip(tmp_path)
    prova_base.prova("codice", str(p))


def test_riga_delle_note(tmp_path):
    """La riga che GitHub Actions mette nelle note è quella che legge l'aggiornamento."""
    import riga_release
    riga = riga_release.riga(str(_zip(tmp_path, INIT % 1)))
    m = update._MARK.search("Novità\n\n" + riga)
    assert m and m.groups() == ("9.9.9", "500", "1")


def test_prove_controllate_a_ogni_avvio(monkeypatch, tmp_path):
    """Release normali: una richiesta al giorno. Prove: a ogni controllo."""
    urls = _release(monkeypatch, tmp_path, NOTE)
    update.check_light()
    update.check_light()
    assert len(urls) == 1
    urls = _release(monkeypatch, tmp_path / "p", NOTE.replace("9.9.9", "0.9.6"),
                    canale="v0.9.6-test")
    update.check_light()
    update.check_light()
    assert urls.count(update.API) == 1 and len(urls) == 3


def test_prove_con_appunti_a_parte(monkeypatch, tmp_path):
    """La pre-release di prova non finisce in aggiornamenti.json (lo leggono anche le versioni
    vecchie): lì c'è solo la release normale."""
    _release(monkeypatch, tmp_path, NOTE.replace("9.9.9", "0.9.6"), canale="v0.9.6-test")
    update.check_light()
    cartella = tmp_path / "BeatSync"
    assert (cartella / "aggiornamenti_prova.json").is_file()
    normale = json.loads((cartella / "aggiornamenti.json").read_text(encoding="utf-8"))
    assert normale["api"] == update.API and normale["tag"] == "v9.9.9"
