"""Systemupdates im Portal (v1.8.30) mit nachgebautem apt-get/dpkg/systemd-run.

Ausfuehren im Projektordner:  python3 -m pytest tests/ -q
Es wird nie das echte apt aufgerufen: PATH zeigt nur auf die Attrappen.
"""
import http.client
import importlib
import json
import os
import sys
import threading
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

INST = "Inst zlib1g [1.0] (1.1 Debian:stable [arm64])\n"
KERNEL = "Inst linux-image-6.18.70+rpt-rpi-v8 (1:6.18.70-1 Raspberry Pi Foundation:stable [arm64])\n"
GEHALTEN = ("The following packages have been kept back:\n  libcamera-ipa librpicam-app1\n  rpicam-apps\n"
            "0 upgraded, 0 newly installed, 0 to remove and 3 not upgraded.\n")

APT = """#!/bin/sh
echo "$(basename $0) $*" >> "$T/aufrufe"
case " $* " in
  *" -s "*) [ -e "$T/fehler_sim" ] && { echo "E: Sperre"; exit 100; }; cat "$T/sim"; exit 0;;
  *" --download-only "*) [ -e "$T/fehler_download" ] && { echo "E: Failed to fetch"; exit 100; }; exit 0;;
  *" update "*) [ -e "$T/fehler_update" ] && { echo "E: kein Netz"; exit 100; }; exit 0;;
  *" upgrade "*) [ -e "$T/fehler_upgrade" ] && { echo "E: dpkg kaputt"; exit 100; }; : > "$T/sim"; exit 0;;
  *" --audit "*) cat "$T/audit" 2>/dev/null; exit 0;;
esac
"""


@pytest.fixture
def portal(tmp_path, monkeypatch):
    import setup_portal
    sp = importlib.reload(setup_portal)
    b = tmp_path / "bin"
    b.mkdir()
    for name, text in (("apt-get", APT), ("dpkg", APT),
                       ("systemd-run", '#!/bin/sh\necho "systemd-run $*" >> "$T/aufrufe"\n[ ! -e "$T/fehler_run" ]\n')):
        (b / name).write_text(text)
        (b / name).chmod(0o755)
    for name in ("cat", "basename"):
        os.symlink(f"/usr/bin/{name}", b / name)
    monkeypatch.setenv("PATH", str(b))
    monkeypatch.setenv("T", str(tmp_path))
    (tmp_path / "sim").write_text(INST + KERNEL + GEHALTEN)
    (tmp_path / "modules").mkdir()
    for name, wert in {"STATE_DIR": "state", "RUN_DIR": "run", "UPDATE_LOCK_PATH": "run/update.lock",
                       "SYSTEM_PAKETE_PATH": "state/system_pakete.json", "SYSTEM_LAUF_PATH": "state/system_lauf.json",
                       "AUTO_NEUSTART_DIR": "neustart", "MODULES_DIR": "modules", "APPS_DIR": "apps.d",
                       "REBOOT_REQUIRED_PATH": "reboot-required", "BOOT_DIR": "gibtsnicht",
                       "DPKG_LOG": "dpkg.log", "APT_LISTEN_DIR": "listen"}.items():
        assert hasattr(sp, name), name
        monkeypatch.setattr(sp, name, str(tmp_path / wert))
    monkeypatch.setattr(sp, "IS_PI", True)
    monkeypatch.setattr(sp, "SYSTEM_MIN_FREI", 0)
    sp.T = tmp_path
    sp.aufrufe = lambda: (tmp_path / "aufrufe").read_text().splitlines() if (tmp_path / "aufrufe").exists() else []
    return sp


def _start_und_lauf(sp):
    assert sp.start_system_upgrade() == (True, None)
    assert sp.system_lauf_status()["done"] is False
    ok = sp.run_system_upgrade()
    lauf = sp.system_lauf_status()
    assert lauf["done"] is True and lauf["ok"] is ok and sp.update_lock_info() is None
    return ok, lauf["detail"]


def test_simulation_auswerten(portal):
    pakete, gehalten = portal.parse_apt_simulation(INST + KERNEL + GEHALTEN)
    assert pakete == [{"name": "zlib1g", "alt": "1.0", "neu": "1.1"},
                      {"name": "linux-image-6.18.70+rpt-rpi-v8", "alt": "", "neu": "1:6.18.70-1"}]
    assert gehalten == ["libcamera-ipa", "librpicam-app1", "rpicam-apps"]
    assert portal.parse_apt_simulation("0 upgraded\n") == ([], [])


def test_erfolg(portal):
    ok, detail = _start_und_lauf(portal)
    assert ok and detail.startswith("2 Pakete aktualisiert.")
    echte = [a for a in portal.aufrufe() if a.startswith("apt-get") and " -s " not in a]
    assert [("update" in a, "--download-only" in a) for a in echte] == [(True, False), (False, True), (False, False)]
    assert all("--with-new-pkgs upgrade" in a and "--force-confold" in a and " -y " in a for a in echte[1:])
    assert not any("full-upgrade" in a or "dist-upgrade" in a or "remove" in a for a in portal.aufrufe())
    assert not any("--configure" in a for a in portal.aufrufe())
    assert (portal.T / "neustart" / "alle").exists()
    # Unit-Name, auf den die systemneustart.py der Apps achten
    assert any("--unit=setup-portal-install-" in a for a in portal.aufrufe())


def test_nichts_zu_tun_nennt_zurueckgehaltene(portal):
    (portal.T / "sim").write_text(GEHALTEN)
    ok, detail = _start_und_lauf(portal)
    assert ok and "Keine Updates" in detail and "3 Pakete zurückgehalten" in detail
    assert not any("--download-only" in a for a in portal.aufrufe())


def test_abgebrochener_lauf_wird_zuerst_abgeschlossen(portal):
    (portal.T / "audit").write_text("The following packages are only half configured\n")
    assert _start_und_lauf(portal)[0]
    a = portal.aufrufe()
    assert next(i for i, z in enumerate(a) if "--configure -a" in z) < next(i for i, z in enumerate(a) if " update" in z)


@pytest.mark.parametrize("marke,text", [("fehler_update", "kein Netz"), ("fehler_download", "Failed to fetch"),
                                        ("fehler_upgrade", "dpkg kaputt")])
def test_fehler(portal, marke, text):
    (portal.T / marke).touch()
    ok, detail = _start_und_lauf(portal)
    assert not ok and text in detail
    if marke != "fehler_upgrade":
        assert not any(z.startswith("apt-get") and " -y " in z and "--download-only" not in z for z in portal.aufrufe())


def test_sperre_belegt(portal):
    with portal.try_acquire_update_lock("Update BeeTown", "imkerei"):
        ok, fehler = portal.start_system_upgrade()
    assert not ok and "Update BeeTown" in fehler and portal.aufrufe() == []


def test_doppelt_tippen(portal):
    assert portal.start_system_upgrade()[0]
    ok, fehler = portal.start_system_upgrade()
    assert not ok and "gerade schon" in fehler
    assert len(portal.aufrufe()) == 1


def test_speicher_voll(portal, monkeypatch):
    monkeypatch.setattr(portal, "SYSTEM_MIN_FREI", 10**18)
    ok, fehler = portal.start_system_upgrade()
    assert not ok and "Speicherplatz" in fehler and portal.aufrufe() == []


def test_app_beschaeftigt(portal, monkeypatch):
    monkeypatch.setattr(portal, "load_apps", lambda: [{"id": "honigbox", "label": "HonigBox"}])
    monkeypatch.setattr(portal, "app_is_busy", lambda app: True)
    ok, fehler = portal.start_system_upgrade()
    assert not ok and "HonigBox" in fehler


def test_start_scheitert(portal):
    (portal.T / "fehler_run").touch()
    assert not portal.start_system_upgrade()[0]
    assert portal.system_lauf_status()["ok"] is False


def test_unterbrochen_nach_stromausfall(portal):
    portal._schreibe_json_atomar(portal.SYSTEM_LAUF_PATH, {"done": False, "what": "Systemupdates",
                                                           "started_at": time.time() - 300})
    assert "unterbrochen" in portal.system_lauf_status()["detail"]
    with portal.try_acquire_update_lock("Systemupdates", portal.SYSTEM_KEY):
        assert portal.system_lauf_status()["done"] is False  # laeuft wirklich noch
        assert "resumeJob" in portal.render_run_status()[1]


def test_neustart_noetig(portal, monkeypatch):
    class Uname:
        release = "6.18.65+rpt-rpi-v8"
    monkeypatch.setattr(portal.os, "uname", lambda: Uname)
    for n in ("6.18.65+rpt-rpi-v8", "6.18.9+rpt-rpi-v8", "6.18.70+rpt-rpi-2712"):
        (portal.T / "modules" / n).mkdir()
    assert portal.system_neustart_grund() is None
    (portal.T / "modules" / "6.18.70+rpt-rpi-v8").mkdir()
    assert portal.system_neustart_grund() == "neuer Kernel"


def test_check_fehler_behaelt_alten_stand(portal):
    portal.pruefe_systempakete()
    (portal.T / "fehler_update").touch()
    stand = portal.pruefe_systempakete(listen_holen=True)
    assert "kein Netz" in stand["fehler"] and len(stand["pakete"]) == 2
    n = len(portal.aufrufe())
    portal.starte_system_check()  # heute schon geprueft
    assert len(portal.aufrufe()) == n


def test_karte(portal):
    portal.pruefe_systempakete()
    k = portal.render_system_card([{"id": "honigbox", "label": "BeeTown HonigBox"}])
    for text in ("2 optionale Updates", "Wartende Pakete (2)", "Zurückgehalten (3)", "Kernel/Firmware", "Kamera",
                 "BeeTown HonigBox", "startSystemUpgrade()"):
        assert text in k, text


def test_karte_beunruhigt_nicht(portal):
    """Nur Zurueckgehaltenes: gruen "aktuell", Knopf und Listen zugeklappt."""
    (portal.T / "sim").write_text(GEHALTEN)
    portal.pruefe_systempakete()
    k = portal.render_system_card([])
    offen, zu = k.split("Für Fortgeschrittene", 1)
    assert 'pill-ok">aktuell' in offen and "pill-warn" not in offen and "zurückgehalten" not in offen.lower()
    assert "startSystemUpgrade()" not in offen and "startSystemUpgrade()" in zu and "Zurückgehalten (3)" in zu
    assert "nichts zu tun" in offen
    (portal.T / "reboot-required").touch()
    assert "nichts zu tun" not in portal.render_system_card([])
    assert k.count("<details") == k.count("</details>") == 2 and "<details class=\"more\" open" not in k


def _pakete_geaendert(sp, versatz=-1):
    """Paketaenderung vor 1 s, letzte Pruefung vor 60 s."""
    stand = sp._lese_json_dict(sp.SYSTEM_PAKETE_PATH)
    stand["geprueft"] = time.time() - 60
    sp._schreibe_json_atomar(sp.SYSTEM_PAKETE_PATH, stand)
    (sp.T / "dpkg.log").touch()
    os.utime(sp.T / "dpkg.log", (time.time() + versatz,) * 2)


def _checks(sp):
    return [a for a in sp.aufrufe() if "--system-check" in a]


def test_karte_nach_paketaenderung(portal):
    """2026-12-30: install.sh hatte die Kamera-Pakete aktualisiert, die Karte
    nannte sie trotzdem weiter als zurueckgehalten."""
    portal.pruefe_systempakete()
    assert "system-wartet" not in portal.render_system_card([]) and _checks(portal) == []
    _pakete_geaendert(portal)
    k = portal.render_system_card([])
    assert "wird geprüft" in k and "system-wartet" in k
    assert "Zurückgehalten" not in k and "Wartende Pakete" not in k and "Zuletzt geprüft" not in k
    portal.render_system_card([])  # zweiter Aufruf startet nichts
    assert len(_checks(portal)) == 1
    (portal.T / "sim").write_text("0 upgraded\n")
    portal.run_system_check()
    k = portal.render_system_card([])
    assert 'pill-ok">aktuell' in k and "system-wartet" not in k and "Zurückgehalten" not in k


def test_veraltet_grenzfaelle(portal):
    portal.pruefe_systempakete()
    assert not portal.paketstand_veraltet({}) and not portal.paketstand_veraltet({"geprueft": time.time()})
    _pakete_geaendert(portal, versatz=3600)  # Uhr war verstellt
    assert not portal.paketstand_veraltet(portal._lese_json_dict(portal.SYSTEM_PAKETE_PATH))


def test_aenderung_waehrend_der_pruefung(portal, monkeypatch):
    echt = portal._apt

    def apt(cmd, **kw):
        erg = echt(cmd, **kw)
        (portal.T / "dpkg.log").touch()
        return erg
    monkeypatch.setattr(portal, "_apt", apt)
    assert portal.paketstand_veraltet(portal.pruefe_systempakete())


def test_keine_pruefung_waehrend_eines_updates(portal):
    portal.pruefe_systempakete()
    _pakete_geaendert(portal)
    with portal.try_acquire_update_lock("Update BeeTown", "imkerei"):
        assert "wird geprüft" in portal.render_system_card([]) and _checks(portal) == []
    portal.render_system_card([])
    assert len(_checks(portal)) == 1


def test_pruefung_scheitert_nach_aenderung(portal):
    portal.pruefe_systempakete()
    _pakete_geaendert(portal)
    (portal.T / "fehler_sim").touch()
    portal.pruefe_systempakete()
    k = portal.render_system_card([])
    assert "noch nicht geprüft" in k and "Sperre" in k and "Zurückgehalten" not in k and "Wartende" not in k


@pytest.mark.parametrize("code", [0, 1])
def test_pruefung_nach_install_sh(portal, monkeypatch, code):
    import io
    import tarfile
    portal.pruefe_systempakete()
    _pakete_geaendert(portal, versatz=-30)
    puffer = io.BytesIO()
    with tarfile.open(fileobj=puffer, mode="w:gz") as tar:
        text = f"exit {code}\n".encode()
        info = tarfile.TarInfo("repo/setup/install.sh")
        info.size = len(text)
        tar.addfile(info, io.BytesIO(text))
    puffer.seek(0)
    monkeypatch.setattr(portal.urllib.request, "urlopen", lambda *a, **k: puffer)
    os.symlink("/bin/bash", portal.T / "bin" / "bash")
    ok, _detail, h = portal._download_and_run_install_script(
        "x/y", "setup/install.sh", "HonigBox", release={"tarball_url": "http://unbenutzt.invalid/"})
    assert ok is (code == 0) and h and len(_checks(portal)) == 1


@pytest.fixture
def netz(portal):
    srv = portal.ThreadingHTTPServer(("127.0.0.1", 0), portal.BaseHandler)
    threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()

    def anfrage(methode, pfad, **kopf):
        c = http.client.HTTPConnection("127.0.0.1", srv.server_port, timeout=10)
        c.request(methode, pfad, headers=kopf)
        r = c.getresponse()
        return r.status, r.read()
    yield anfrage
    srv.shutdown()


def test_karte_einzeln_ohne_github(portal, netz, monkeypatch):
    monkeypatch.setattr(portal, "_fetch_latest_release_for_repo", lambda repo: pytest.fail("GitHub gefragt"))
    portal.pruefe_systempakete()
    status, text = netz("GET", "/update/system-karte")
    assert status == 200 and text.decode().strip().startswith('<div class="msg app-section" id="system-karte">')


def test_routen(portal, netz):
    assert json.loads(netz("POST", "/update/system")[1]) == {"started": True}
    d = json.loads(netz("GET", "/update/status/_system")[1])
    assert d["done"] is False and "elapsed_s" in d
    assert netz("POST", "/update/system", Origin="http://boese.example")[0] == 403


def test_kein_pi(portal, netz, monkeypatch):
    monkeypatch.setattr(portal, "IS_PI", False)
    assert portal.render_system_card([]) == ""
    assert netz("POST", "/update/system")[0] == 404
    portal.starte_system_check()
    assert portal.aufrufe() == []


@pytest.mark.skipif(not os.path.exists("/usr/bin/node"), reason="Node fehlt")
def test_update_seite_javascript_gueltig(portal, monkeypatch):
    """Ein falsch maskierter Zeilenumbruch legt sonst alle Knoepfe der Seite lahm."""
    import re
    import subprocess
    monkeypatch.setattr(portal, "_fetch_latest_release_for_repo", lambda repo: None)
    skripte = re.findall(r"<script>(.*?)</script>", portal.render_update_overview(), re.S)
    assert skripte
    for js in skripte:
        erg = subprocess.run(["/usr/bin/node", "--check", "-"], input=js, capture_output=True, text=True)
        assert erg.returncode == 0, erg.stderr
