#!/usr/bin/env python3
"""
=============================================================================
WICHTIG - AN KI-ASSISTENTEN UND MENSCHEN, DIE DIESE DATEI BEARBEITEN:

Dies ist das eigenstaendige GitHub-Repo "setup-portal" (lokal unter
/media/SSD/Sichern/claude/setup-portal/) - NICHT Teil von HonigBox
(honigbox-webseite/) oder der Imker-App/BeeTown (imker-app/), auch wenn es
von beiden genutzt wird. Frueher (bis 2026-08-10) gab es hiervon noch
manuell synchronisierte Kopien in beiden App-Repos (per sync.sh) - das
entfaellt jetzt vollstaendig:

    - HonigBox und die Imker-App laden dieses Repo per install.sh EINMALIG
      als Bootstrap-Schritt herunter (nur falls /opt/setup-portal noch
      nicht existiert) und fuehren dessen eigenes install.sh aus.
    - Danach aktualisiert sich das Portal SELBST taeglich (--self-update,
      siehe setup-portal-update-check.timer) direkt aus den Releases
      dieses Repos - unabhaengig von jedem weiteren install.sh-Lauf einer
      der beiden Apps.

Workflow fuer Aenderungen: hier bearbeiten, PORTAL_VERSION weiter unten
erhoehen, committen, GitHub-Release mit passendem Tag veroeffentlichen -
fertig, keine zweite Kopie, kein sync.sh mehr noetig.

Warum kein Git submodule/subtree in den beiden App-Repos: der Update-
Mechanismus der Apps laedt automatisch den von GitHub generierten Tarball
eines Release - GitHub packt dabei NIE den Inhalt von Submodulen mit ein
(nur einen Commit-Hash-Verweis). Der Bootstrap-Download hier funktioniert
trotzdem, weil er ein EIGENSTAENDIGES Repo per curl+tar herunterlaedt, kein
Submodul eines anderen Repos ist.

Diese Datei kennt trotzdem NIE App-Namen oder App-spezifische Logik (kein
HonigBox-/BeeTown-Code hier) - alles App-Spezifische kommt ausschliesslich
aus den zur Laufzeit unter apps.d/*.json registrierten Descriptor-Dateien.
=============================================================================

Dauerhaft laufender, generischer Setup-Webserver fuer Raspberry-Pi-Projekte
(ein einziger Port, http://<hostname>.local), faellt auf einen Ausweich-Port
aus (SETUP_PORTAL_LANDING_PORT), falls 80 beim Einrichten schon belegt war.

Anders als die beiden Vorlagen, aus denen dieses Skript entstanden ist
(imkerei_wifi_portal.py fuer "BeeTown", honigbox_setup_portal.py fuer
"HonigBox"), ist hier KEINE Anwendung hart verdrahtet. Stattdessen liest
dieses Skript pro registrierter App eine kleine JSON-Beschreibung aus
APPS_DIR (siehe load_apps()) und rendert Landing-Page, Backup- und
Update-Seiten je nach Anzahl registrierter Apps (0, 1 oder mehrere). Jede
App traegt ihre Beschreibung selbst per eigenem install.sh ein - dieses
Skript hier weiss nichts Anwendungsspezifisches (keine Tuer-Sensor-Logik,
kein Foto-Handling, nichts), es kennt nur das generische Schema.

- Startseite: ein Oeffnen-Button pro registrierter App, IPs, System-Buttons
  (WLAN-Einstellungen + Neustart/Herunterfahren nur auf einem echten
  Raspberry Pi sichtbar bzw. erreichbar, siehe IS_PI)
- /wifi: WLAN einrichten/wechseln/trennen (voellig app-unabhaengig)
- /backup: pro App ein Abschnitt (sichern/wiederherstellen/herunterladen),
  ein gemeinsamer "Alle sichern"-Button, USB-Stick-Einrichtung (geteilt)
- /update: pro App ein Abschnitt (Version pruefen/aktualisieren/
  zurueckwechseln, automatische Updates), ein gemeinsamer
  "Alle aktualisieren"-Button
- Startseite: zusaetzlich pro installierter App ein Hinweis+Button, falls
  ihr Descriptor ein optionales "companion"-Feld setzt (Partner-App, die
  noch nicht registriert ist) - laedt deren neuestes GitHub-Release herunter
  und fuehrt dessen setup/install.sh aus (siehe _run_companion_install_in_
  background). Rein deklarativ: dieses Skript kennt auch dabei keine
  App-Namen, nur was im "companion"-Objekt steht.
- /update: zusaetzlich pro App ein Button "Komplett von GitHub
  aktualisieren" (siehe _run_install_script_in_background) - ein normales, file_map-
  basiertes Update kopiert nur App-eigene Dateien, NIE install.sh-eigene
  Aenderungen (Boot-Bildschirm, apps.d-Descriptor-Felder der jeweiligen App).
  Erspart dafuer den manuellen SSH-Login. Betrifft NICHT den Portal-Code
  selbst - der aktualisiert sich unabhaengig davon selbst, siehe naechster
  Punkt.
- /update: ausserdem eine eigene Karte "Setup-Portal selbst" mit einem
  Button, der den taeglichen Selbst-Update-Check manuell sofort anstoesst
  (siehe trigger_self_update_check()) - ueber den unabhaengigen systemd-
  Dienst (systemctl start --no-block), NICHT als Thread im laufenden
  Webserver-Prozess, aus demselben Sicherheitsgrund wie bei --self-update
  unten.
- CLI --self-update (siehe setup-portal-update-check.timer, taeglich):
  prueft das eigene GitHub-Repo (SELF_UPDATE_GITHUB_REPO) auf ein neueres
  Release und aktualisiert sich bei Bedarf selbst. Bewusst NUR per Timer/
  CLI, nicht per Web-UI-Button (siehe Kommentar bei _self_update()).
- Automatische App-Updates (--check-update, taeglich per App-Timer) werden
  gestaffelt verteilt: jede Installation wartet pro Release eine eigene,
  aus /etc/machine-id abgeleitete Frist von 0..ROLLOUT_WINDOW_DAYS-1 Tagen
  (siehe auto_update_due()) - ein fehlerhaftes Release trifft so nicht alle
  Installationen in derselben Nacht. URGENT_MARKER im Release-Text hebt die
  Frist auf. Hat sich install.sh seit dem letzten vollstaendigen Lauf
  geaendert, startet nach dem normalen Update zusaetzlich automatisch ein
  Komplett-Lauf (abschaltbar, Standard an) - als eigene systemd-run-Einheit
  (CLI --auto-install-sh), siehe _start_auto_install_sh() fuer den Grund.
- Update-Sperre (RUN_DIR/update.lock, flock): Updates, Versionswechsel,
  install.sh-Laeufe, Restore und das Selbst-Update laufen nie gleichzeitig -
  auch nicht prozessuebergreifend (Webserver vs. Timer-Laeufe). Die Timer-
  Laeufe warten, Web-Aktionen melden sofort, was gerade laeuft. Die
  systemneustart.py der Apps pruefen dieselbe Datei. Siehe
  try_acquire_update_lock().
- /update: Karte "Systemupdates" (nur Raspberry Pi, seit v1.8.30): wartende
  Pakete, Neustart noetig?, Knopf fuer ein volles apt-get upgrade. Laeuft als
  eigene systemd-run-Einheit (CLI --system-upgrade), siehe Abschnitt
  "Systemupdates". Kein automatisches Upgrade, kein automatischer Neustart.
  Wurden seit der letzten Pruefung Pakete geaendert, prueft sie sich selbst
  neu und laedt nur die Karte nach (/update/system-karte, seit v1.8.32).
- Nutzungszaehler: --check-update laedt einmal pro Tag ein kleines Asset
  aus dem Release STATS_RELEASE_TAG des App-Repos; GitHub zaehlt die
  Downloads (download_count). Es wird nichts mitgesendet.

Nur Python-Standardbibliothek.
"""
import fcntl
import glob
import hashlib
import html
import http.client
import io
import ipaddress
import json
import mmap
import os
import re
import shlex
import shutil
import socket
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, unquote, urlsplit

PORTAL_VERSION = "1.8.32"

PORTAL_DIR = "/opt/setup-portal"
# Jede App legt hier per eigenem install.sh genau eine Datei <app-id>.json
# ab (siehe load_apps() fuer das erwartete Schema). Wird bei JEDEM Request
# neu eingelesen (kein Cache) - kleine lokale Dateien, kein Perf-Problem,
# dafuer werden neu registrierte Apps ohne Neustart des Portals erkannt.
APPS_DIR = f"{PORTAL_DIR}/apps.d"
# Pro App ein Unterordner <app-id>/ mit update_check.json, update.conf,
# last_update_result.json.
STATE_DIR = f"{PORTAL_DIR}/state"
# Pro App optional ein Unterordner <app-id>/ mit selbst abgelegten
# VPN-Screenshots. "_shared" ist ein reservierter Pseudo-App-Ordner fuer die
# (app-unabhaengige) Fritzbox/WireGuard-Anleitung, siehe _vpn_image_app_id().
HILFE_IMAGES_DIR = f"{PORTAL_DIR}/hilfe-bilder"
# Fluechtige Laufzeitdaten (tmpfs, nach einem Reboot leer): die gemeinsame
# Update-Sperre (siehe try_acquire_update_lock()) und der Status laufender
# Web-Vorgaenge (siehe _set_update_state()). Der Pfad der Sperrdatei ist
# Schnittstelle: die systemneustart.py der Apps fragen ihn ebenfalls ab.
RUN_DIR = "/run/setup-portal"
UPDATE_LOCK_PATH = f"{RUN_DIR}/update.lock"
WEB_UPDATE_STATUS_PATH = f"{RUN_DIR}/update_status.json"

HOST = "0.0.0.0"
PORT_LANDING = int(os.environ.get("SETUP_PORTAL_LANDING_PORT", "80"))

# Wird von do_POST() waehrend eines WLAN-Verbindungsversuchs aktualisiert und
# von GET /wifi/status abgefragt (Polling von der "Verbinde..."-Seite aus).
CONN_STATE = {"done": False, "ok": None, "detail": None, "saved": False, "ssid": None}

# Wird waehrend des (langwierigen) Formatierens eines USB-Sticks aktualisiert
# und von GET /backup/usb/format-status abgefragt. EIN globaler USB-Stick
# fuer alle Apps - kein App-Bezug noetig.
FORMAT_STATE = {"done": True, "ok": None, "detail": None}

# Ein Update-Status je App-ID (plus dem Pseudo-Schluessel "_all" fuer
# "Alle aktualisieren") - anders als CONN_STATE/FORMAT_STATE, die als
# global inhaerent nur einen Vorgang gleichzeitig kennen.
UPDATE_STATE = {}

# Analog zu UPDATE_STATE, aber fuer das Nachinstallieren einer Partner-App
# (siehe "companion"-Feld im Descriptor) - bewusst NICHT UPDATE_STATE
# mitbenutzt: die GET /update/status/<id>-Route lehnt unbekannte App-IDs
# frueh ab (siehe dortiger Kommentar), waehrend eine Partner-App per
# Definition WAEHREND der Installation noch KEINEN eigenen apps.d/-Eintrag
# hat - genau dann muss das Polling trotzdem funktionieren.
COMPANION_INSTALL_STATE = {}

# Die Apps, die das Portal von sich aus zum Installieren anbietet - gleiches
# Format wie das "companion"-Feld im Descriptor. Ausnahme von der Regel
# "das Portal kennt keine App": ist noch GAR KEINE App registriert, gibt es
# keinen Descriptor, aus dem ein companion-Feld kommen koennte, und die
# Startseite haette keinen einzigen Installieren-Knopf (Nutzer 2026-10-11:
# "so kann man ja nichts mit dem Portal anfangen"). Deklariert eine
# registrierte App dieselbe app_id als companion, gilt deren Eintrag.
BEKANNTE_APPS = [
    {
        "app_id": "honigbox",
        "label": "BeeTown HonigBox",
        "emoji": "🍯",
        "github_repo": "Chrischn73/honigbox",
        "beschreibung": ("Überwacht die Tür einer Honig-Verkaufsbox per Kontaktschalter, macht bei jeder "
                         "Öffnung automatisch Fotos und schickt eine Push-Benachrichtigung ans Handy. "
                         "Läuft direkt auf einem Raspberry Pi in der Box."),
        "warnung_ohne_pi": ("Die HonigBox wurde für einen Raspberry Pi entwickelt und benötigt eine kleine "
                            "Kamera (Pi-Kamera oder USB-Kamera) sowie einen Türkontakt-Schalter. Dieses "
                            "System ist kein Raspberry Pi – die Installation ist hier in der Regel nicht sinnvoll."),
    },
    {
        "app_id": "imkerei",
        "label": "BeeTown Imker-App",
        "emoji": "🐝",
        "github_repo": "Chrischn73/beetown",
        "beschreibung": ("App für die Imkerei-Verwaltung: Bienenstände, Rühr-Vorgänge und Honigverkauf "
                         "erfassen und dokumentieren."),
    },
]


def _companion_install_state(app_id):
    return COMPANION_INSTALL_STATE.setdefault(app_id, {"done": True, "ok": None, "detail": None})


def installierbare_apps(apps=None):
    """Alle Apps, die hier noch NICHT registriert sind und installiert werden
    koennen: BEKANNTE_APPS plus die companion-Felder der registrierten Apps
    (letztere gewinnen bei gleicher app_id). Reihenfolge wie BEKANNTE_APPS."""
    if apps is None:
        apps = load_apps()
    kandidaten = {c["app_id"]: c for c in BEKANNTE_APPS}
    for app in apps:
        if app.get("companion"):
            kandidaten[app["companion"]["app_id"]] = app["companion"]
    installed_ids = {a["id"] for a in apps}
    return [c for app_id, c in kandidaten.items() if app_id not in installed_ids]


def installierbare_app(app_id):
    return next((c for c in installierbare_apps() if c["app_id"] == app_id), None)


def _known_companion_ids():
    """Alle App-IDs, die installiert werden KOENNEN (BEKANNTE_APPS + die
    'companion'-Felder registrierter Apps) - Whitelist fuer GET
    /companion/install/status/<id>, damit dort nicht beliebige Pfade
    COMPANION_INSTALL_STATE unbegrenzt wachsen lassen koennen (gleiches
    Muster wie bei GET /update/status/<id>). Bewusst inkl. schon
    installierter: das Polling laeuft nach dem Ende der Installation weiter."""
    return ({c["app_id"] for c in BEKANNTE_APPS}
            | {app["companion"]["app_id"] for app in load_apps() if app.get("companion")})


def _update_state(app_id):
    return UPDATE_STATE.setdefault(app_id, {"done": True, "ok": None, "detail": None})


# Nur der Webserver-Prozess (main()) spiegelt UPDATE_STATE in eine Datei -
# die CLI-Aufrufe (--check-update usw.) wuerden sie sonst mit ihrem eigenen,
# leeren UPDATE_STATE ueberschreiben.
_PERSIST_UPDATE_STATE = False
_UPDATE_STATE_LOCK = threading.Lock()

INTERRUPTED_DETAIL = ("Vorgang wurde unterbrochen, weil das Setup-Portal neu gestartet wurde. "
                      "Bitte den Versionsstand prüfen und den Vorgang ggf. erneut ausführen.")


def _set_update_state(app_id, **fields):
    """Aendert den Status eines Web-Vorgangs (App-ID oder "_all") und schreibt
    ihn nach WEB_UPDATE_STATUS_PATH - damit ein Neustart des Portals mitten
    im Vorgang nicht wie frueher als leere Fehlermeldung ("❌ null") endet,
    sondern beim naechsten Start als "unterbrochen" erkannt wird (siehe
    _load_update_state_at_start())."""
    if fields.get("done") is True and "finished_at" not in fields:
        fields["finished_at"] = time.time()
    with _UPDATE_STATE_LOCK:
        _update_state(app_id).update(fields)
        if not _PERSIST_UPDATE_STATE:
            return
        try:
            os.makedirs(RUN_DIR, exist_ok=True)
            tmp = WEB_UPDATE_STATUS_PATH + ".tmp"
            with open(tmp, "w") as f:
                json.dump(UPDATE_STATE, f)
            os.replace(tmp, WEB_UPDATE_STATUS_PATH)
        except OSError:
            pass  # Anzeige funktioniert dann wie frueher nur aus dem Speicher


def _load_update_state_at_start():
    """Beim Start des Webservers: gespeicherte Vorgaenge uebernehmen. Was noch
    als laufend (done=False) dasteht, kann nicht mehr laufen - der Prozess,
    der es ausgefuehrt hat, ist ja gerade beendet worden."""
    global _PERSIST_UPDATE_STATE
    _PERSIST_UPDATE_STATE = True
    try:
        with open(WEB_UPDATE_STATUS_PATH) as f:
            saved = json.load(f)
    except (OSError, json.JSONDecodeError):
        return
    if not isinstance(saved, dict):
        return
    for key, state in saved.items():
        if not isinstance(state, dict):
            continue
        if state.get("done") is False:
            state = dict(state, done=True, ok=False, detail=INTERRUPTED_DETAIL, progress=None,
                         finished_at=time.time())
            print(f"Vorgang '{key}' wurde durch einen Neustart unterbrochen.", file=sys.stderr)
        _set_update_state(key, **state)


def try_acquire_update_lock(what, state_key=None):
    """Gemeinsame Sperre fuer alles, was App-Dateien/-Dienste umbaut (Update,
    Versionswechsel, install.sh-Lauf, Restore) oder das Portal neu startet
    (Selbst-Update) - ueber ALLE Prozesse hinweg (Webserver, naechtliche
    --check-update-/--auto-install-sh-/--self-update-Laeufe). Anlass
    (2026-10-10): direkt nach dem Booten holten die Timer verpasste Laeufe
    nach, das Selbst-Update startete das Portal mitten in "Alle
    aktualisieren" neu und brach das BeeTown-Update ab. flock() statt
    PID-Datei: der Kernel gibt die Sperre frei, sobald der Prozess endet,
    auch bei einem Absturz. Gibt das offene Datei-Objekt zurueck (Freigabe =
    close()) oder None, wenn die Sperre schon vergeben ist. state_key: App-ID
    bzw. "_all" eines Web-Vorgangs - damit /update nach dem Neuladen (oder
    in einem anderen Browser) den Fortschritt wieder anzeigen kann."""
    try:
        os.makedirs(RUN_DIR, exist_ok=True)
        f = open(UPDATE_LOCK_PATH, "a+")
    except OSError:
        return None
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return None
    f.seek(0)
    f.truncate()
    json.dump({"pid": os.getpid(), "what": what, "since": time.strftime("%H:%M"),
               "started_at": time.time(), "state_key": state_key}, f)
    f.flush()
    return f


def acquire_update_lock_waiting(what, max_wait_s, state_key=None):
    """Wie try_acquire_update_lock(), wartet aber bis zu max_wait_s Sekunden -
    fuer die Hintergrund-Laeufe per Timer, die es nicht eilig haben."""
    deadline = time.time() + max_wait_s
    announced = False
    while True:
        lock = try_acquire_update_lock(what, state_key)
        if lock:
            return lock
        if time.time() >= deadline:
            return None
        if not announced:
            print(f"Warte, bis dieser Vorgang fertig ist: {update_lock_holder() or 'unbekannt'}", file=sys.stderr)
            announced = True
        time.sleep(5)


def update_lock_info():
    """None, wenn die Sperre frei ist, sonst die Angaben des Halters (what,
    since, started_at, state_key, pid - einzelne koennen fehlen, z. B. wenn
    er sie gerade erst schreibt)."""
    try:
        f = open(UPDATE_LOCK_PATH)
    except OSError:
        return None
    with f:
        try:
            fcntl.flock(f, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except OSError:
            try:
                info = json.loads(f.read() or "{}")
            except json.JSONDecodeError:
                info = {}
            return info if isinstance(info, dict) else {}
        return None


def update_lock_holder():
    """None, wenn die Sperre frei ist, sonst ein Text wie
    "Update BeeTown HonigBox (seit 14:36)"."""
    info = update_lock_info()
    if info is None:
        return None
    what = info.get("what") or "ein anderer Vorgang"
    return f"{what} (seit {info['since']})" if info.get("since") else what


# Ab dieser Laufzeit zeigt /update einen Hinweis, dass etwas haengen koennte.
# Laengster regulaerer Vorgang ist ein install.sh-Lauf (Timeout 30 Min.).
LONG_RUNNING_S = 45 * 60


def update_lock_elapsed_s(info):
    started = info.get("started_at") if info else None
    return max(0, int(time.time() - started)) if isinstance(started, (int, float)) else None


def busy_message():
    return (f"Gerade läuft bereits: {update_lock_holder() or 'ein anderer Vorgang'}. "
            "Bitte warten, bis das fertig ist, und dann erneut versuchen.")


def _start_locked_job(lock, what, state_getter, target, *args):
    """Startet einen Web-Vorgang als Thread, der die bereits geholte Sperre am
    Ende in jedem Fall wieder freigibt, und schreibt Start/Ende ins Journal
    (bis 2026-10-10 war im Nachhinein nicht nachvollziehbar, was wann lief)."""
    def runner():
        print(f"Gestartet: {what}", file=sys.stderr)
        try:
            target(*args)
        finally:
            lock.close()
            state = state_getter()
            result = "ok" if state.get("ok") else "FEHLER"
            detail = str(state.get("detail")).replace("\n", " / ")
            print(f"Beendet: {what} - {result}: {detail}", file=sys.stderr)
    threading.Thread(target=runner, daemon=True).start()


def _detect_is_pi():
    """True nur auf einem echten Raspberry Pi (per Device-Tree-Modellname) -
    steuert, ob WLAN-Einstellungen und Neustart/Herunterfahren ueberhaupt
    angeboten werden. Backup und Update bleiben auch ohne Pi nutzbar."""
    try:
        with open("/proc/device-tree/model") as f:
            return "raspberry pi" in f.read().lower()
    except OSError:
        return False


IS_PI = _detect_is_pi()
# Auf einem Linux-Server ist der lokale Backup-Ort keine SD-Karte, sondern
# die normale Server-Platte - "SD-Karte" waere dort irrefuehrend.
LOCAL_BACKUP_LABEL = "SD-Karte" if IS_PI else "Lokal"
LOCAL_BACKUP_PHRASE = "auf der SD-Karte" if IS_PI else "lokal"

HILFE_IMAGE_NAME_RE = re.compile(r"^[A-Za-z0-9_-]+\.(png|jpg|jpeg)$", re.IGNORECASE)

# Backups/USB-Stick sind geteilte, app-unabhaengige Infrastruktur - beide
# Vorlagen-Projekte verwenden bereits dieselben Pfade dafuer.
BACKUP_DIR = "/opt/backup"
BACKUP_CONFIG_PATH = "/opt/backup-scripts/backup.conf"
MIN_MAX_BACKUPS = 20
DEFAULT_MAX_BACKUPS = 30
USB_MOUNT = "/mnt/backup-usb"

STYLE = """
  :root {{
    --bg: #faf6ee; --fg: #241f17; --muted: #6e6353; --box-bg: #ece3d2;
    --msg-ok-bg: #dfd; --msg-err-bg: #fdd; --msg-warn-bg: #fdf0c8;
    --input-bg: #fff; --input-border: #ece3d2;
    --btn-bg: #d98e04; --btn-fg: #fff; --btn-active: #b87503;
    --danger-bg: #c92a2a; --danger-fg: #fff; --danger-active: #a02020;
    --open-bg: #4caf50; --open-fg: #fff; --open-active: #3d8b40;
  }}
  @media (prefers-color-scheme: dark) {{
    :root {{
      --bg: #15120d; --fg: #efe7d8; --muted: #b0a48d; --box-bg: #211c15;
      --msg-ok-bg: #17301d; --msg-err-bg: #3a1c1c; --msg-warn-bg: #3a3017;
      --input-bg: #211c15; --input-border: #352d22;
      --btn-bg: #eaa92a; --btn-fg: #1a1a1a; --btn-active: #c9901a;
      --danger-bg: #ff6b6b; --danger-fg: #1a1a1a; --danger-active: #e05555;
      --open-bg: #66bb6a; --open-fg: #0f1f10; --open-active: #57a05b;
    }}
  }}
  body {{ font-family: sans-serif; max-width: 420px; margin: 2rem auto; padding: 0 1rem;
          background: var(--bg); color: var(--fg); }}
  h1 {{ font-size: 1.3rem; }}
  h2 {{ font-size: 1.05rem; margin-top: 2rem; }}
  p {{ line-height: 1.5; }}
  label {{ display: block; margin-top: 1rem; font-weight: bold; }}
  select, input {{ width: 100%; padding: .6rem; font-size: 1rem; box-sizing: border-box; margin-top: .25rem;
            background: var(--input-bg); color: var(--fg); border: 1px solid var(--input-border); }}
  button, .btn {{ display: block; width: 100%; padding: .8rem; font-size: 1rem; margin-top: 1.5rem;
            background: var(--btn-bg); border: none; border-radius: 8px; box-sizing: border-box;
            text-align: center; text-decoration: none; color: var(--btn-fg); font-weight: bold; }}
  button:active, .btn:active {{ background: var(--btn-active); }}
  .btn-danger {{ background: var(--danger-bg); color: var(--danger-fg); }}
  .btn-danger:active {{ background: var(--danger-active); }}
  .btn-open {{ background: var(--open-bg); color: var(--open-fg); }}
  .btn-open:active {{ background: var(--open-active); }}
  .msg {{ padding: .8rem; border-radius: 6px; margin-bottom: 1rem; background: var(--box-bg); }}
  .err {{ background: var(--msg-err-bg); }}
  .ok  {{ background: var(--msg-ok-bg); }}
  .loading-bee {{ width: 28px; height: 28px; display: inline-block; vertical-align: -0.5em;
              margin-right: .4em; animation: bee-fly 0.5s ease-in-out infinite alternate; }}
  @keyframes bee-fly {{ from {{ transform: translateY(0px) rotate(-4deg); }}
                        to   {{ transform: translateY(-4px) rotate(4deg); }} }}
  .header {{ display: flex; align-items: center; gap: .6rem; margin-bottom: 1rem; }}
  .header .logo {{ font-size: 1.8rem; }}
  .header .name {{ font-weight: bold; font-size: 1.1rem; }}
  .header .name-sub {{ font-size: .78em; font-weight: 650; }}
  .header .portal-version {{ display: block; font-weight: normal; font-size: .7rem; opacity: .6; }}
  .btn-row {{ display: flex; gap: .5rem; margin-top: 1.5rem; }}
  .btn-row form {{ flex: 1; margin: 0; }}
  .btn-small {{ margin-top: 0; padding: .5rem; font-size: .85rem; }}
  .muted {{ color: var(--muted); }}
  .app-section {{ text-align: left; }}
  .app-section h2 {{ margin-top: 0; }}
  .warn {{ background: var(--msg-warn-bg); }}
  .small {{ font-size: .85rem; }}
  .ver-line {{ display: flex; flex-wrap: wrap; align-items: center; gap: .4rem .6rem; }}
  .pill {{ display: inline-block; padding: .15rem .55rem; border-radius: 999px; font-size: .8rem;
           font-weight: bold; }}
  .pill-ok {{ background: var(--msg-ok-bg); }}
  .pill-warn {{ background: var(--msg-warn-bg); }}
  .pill-err {{ background: var(--msg-err-bg); }}
  .pill-stale {{ background: transparent; color: var(--muted); border: 1px solid var(--muted); font-weight: normal; }}
  .btn-quiet {{ background: transparent; color: var(--fg); border: 1px solid var(--muted); font-weight: normal; }}
  .btn-quiet:active {{ background: var(--input-border); }}
  .bk-btns {{ margin-top: .7rem; }}
  .bk-btns > * {{ flex: 1; }}
  .bk-btns form button {{ height: 100%; }}
  .bk-usb {{ display: flex; align-items: center; justify-content: space-between; gap: .6rem; }}
  .bk-usb form {{ margin: 0; flex: none; }}
  .bk-usb button {{ width: auto; }}
  .bk-settings {{ margin: .4rem 0 0; }}
  .bk-list {{ margin-bottom: 1rem; }}
  .bk-row {{ display: flex; align-items: center; gap: .4rem; padding: .55rem 0;
            border-top: 1px solid var(--input-border); }}
  .bk-info {{ flex: 1; min-width: 0; display: flex; flex-direction: column; }}
  .bk-row form {{ margin: 0; }}
  .bk-act {{ width: auto; margin: 0; padding: .45rem .55rem; font-size: .8rem; white-space: nowrap; }}
  details.notes, details.more {{ margin-top: .9rem; }}
  details > summary {{ cursor: pointer; color: var(--muted); }}
  details.more[open] > summary {{ margin-bottom: .3rem; }}
  details.more h3 {{ font-size: .9rem; margin: 1.1rem 0 .3rem; }}
  details.more form button {{ margin-top: .6rem; }}
  .notes-text {{ white-space: pre-wrap; font-size: .85rem; margin-top: .4rem; }}
  .changelog-item {{ margin-bottom: .9rem; font-size: .85rem; }}
  label.check {{ display: flex; align-items: flex-start; gap: .5rem; font-weight: normal; margin-top: .6rem; }}
  label.check input {{ width: auto; margin: .2rem 0 0; }}
  .donate-box {{ margin-top: 1.2rem; padding-top: 1rem; border-top: 1px solid var(--input-border);
                  text-align: center; }}
  .donate-box p {{ color: var(--muted); font-size: .85rem; margin: 0 0 .6rem; }}
  .donate-box .btn {{ display: inline-flex; width: auto; margin-top: 0; padding: .35rem .9rem;
                       font-size: .78rem; font-weight: 500; border-radius: 999px;
                       background: transparent; color: var(--muted); border: 1px solid var(--input-border); }}
  .modal-backdrop {{ display: none; position: fixed; inset: 0; background: rgba(0,0,0,.5);
                      align-items: center; justify-content: center; z-index: 1000; }}
  .modal-backdrop.show {{ display: flex; }}
  .modal-box {{ background: var(--bg); color: var(--fg); border-radius: 12px; padding: 1.5rem;
                max-width: 320px; width: 85%; text-align: center; }}
  .modal-box h1 {{ font-size: 1.1rem; }}
  .busy-bar {{ height: 8px; border-radius: 4px; background: var(--box-bg); overflow: hidden; margin: .8rem 0 .3rem; }}
  .busy-bar > div {{ height: 100%; width: 0; background: var(--btn-bg); transition: width .2s; }}
"""

# Gleiche Wackel-Biene wie in beiden Vorlagen-Projekten - rein kosmetisch,
# App-unabhaengig, daher unveraendert uebernommen (nur umbenannt).
SPINNER_SVG = (
    '<svg class="loading-bee" viewBox="0 0 40 40" aria-hidden="true" xmlns="http://www.w3.org/2000/svg">'
    '<ellipse cx="20" cy="24" rx="9" ry="12" fill="#f5c518"/>'
    '<rect x="11" y="21" width="18" height="4" rx="2" fill="#241f17" opacity=".7"/>'
    '<rect x="11" y="27" width="18" height="4" rx="2" fill="#241f17" opacity=".7"/>'
    '<circle cx="20" cy="12" r="6" fill="#241f17"/>'
    '<line x1="17" y1="7" x2="14" y2="3" stroke="#241f17" stroke-width="1.5" stroke-linecap="round"/>'
    '<line x1="23" y1="7" x2="26" y2="3" stroke="#241f17" stroke-width="1.5" stroke-linecap="round"/>'
    '<circle cx="14" cy="3" r="1.5" fill="#f5c518"/>'
    '<circle cx="26" cy="3" r="1.5" fill="#f5c518"/>'
    '<ellipse cx="10" cy="18" rx="7" ry="4" fill="rgba(200,230,255,0.75)" transform="rotate(-20 10 18)"/>'
    '<ellipse cx="30" cy="18" rx="7" ry="4" fill="rgba(200,230,255,0.75)" transform="rotate(20 30 18)"/>'
    "</svg>"
)

SYSTEM_BUTTONS = """
<div class="btn-row">
<form method="post" action="/system/reboot" onsubmit="return confirm({reboot_frage});">
  <button type="submit" class="btn-danger btn-small">🔄 Neu starten</button>
</form>
<form method="post" action="/system/shutdown" onsubmit="return confirm({shutdown_frage});">
  <button type="submit" class="btn-danger btn-small">⏻ Herunterfahren</button>
</form>
</div>
"""


def _neustart_warnungen():
    """Zusatzhinweise fuer Neustart/Herunterfahren: ein gerade laufender
    Vorgang (Update, install.sh) und die optionalen "reboot_warnung"-Texte
    der Apps (HonigBox: nicht archivierte Fotos im RAM gehen verloren)."""
    warnungen = []
    laeuft = update_lock_holder()
    if laeuft:
        warnungen.append(f"Gerade läuft: {laeuft} - ein Neustart bricht das ab.")
    for app in load_apps():
        if app.get("reboot_warnung"):
            warnungen.append(str(app["reboot_warnung"]))
    return warnungen


def render_system_buttons():
    zusatz = "".join("\n\n" + w for w in _neustart_warnungen())
    frage = lambda text: html.escape(json.dumps(text + zusatz))
    return SYSTEM_BUTTONS.format(
        reboot_frage=frage("Pi wirklich neu starten?"),
        shutdown_frage=frage("Pi wirklich herunterfahren? Danach muss der Strom manuell getrennt und "
                             "wieder verbunden werden, um ihn erneut zu starten."))

# Warte-Fenster fuer Formulare mit data-busy="Titel" (optional data-busy-text,
# data-upload="1"). Anlass 2026-10-11: Ein 83-MB-Backup vom iPhone hochladen
# dauerte, und die Seite zeigte bis zum Ende gar nichts an. Upload-Formulare
# laufen deshalb per XMLHttpRequest mit Fortschritt (die Server-Antwort ist
# dieselbe Seite wie beim normalen Absenden und ersetzt danach die aktuelle).
# Sperrt ausserdem alle Knoepfe gegen Doppeltippen. Laeuft NACH den
# onsubmit-confirm()-Abfragen: abgebrochene Formulare (defaultPrevented)
# werden ignoriert.
BUSY_MODAL = """
<div id="busy-modal" class="modal-backdrop">
  <div class="modal-box">
    <h1>""" + SPINNER_SVG + """<span id="busy-titel"></span></h1>
    <div id="busy-bar" class="busy-bar" hidden><div></div></div>
    <p id="busy-text" class="muted small"></p>
  </div>
</div>
<script>
(function () {
  var laeuft = false;
  var $ = function (id) { return document.getElementById(id); };
  function zeige(titel, text) {
    $('busy-titel').textContent = titel;
    $('busy-text').textContent = text || '';
    $('busy-modal').classList.add('show');
  }
  function knoepfe(an) {
    document.querySelectorAll('button').forEach(function (b) { b.disabled = !an; });
  }
  function mb(bytes) { return (bytes / 1048576).toFixed(bytes < 10485760 ? 1 : 0).replace('.', ','); }
  document.addEventListener('submit', function (e) {
    var form = e.target;
    if (e.defaultPrevented || !form.dataset || !form.dataset.busy) return;
    if (laeuft) { e.preventDefault(); return; }
    laeuft = true;
    zeige(form.dataset.busy, form.dataset.busyText || 'Bitte die Seite nicht schließen.');
    setTimeout(function () { knoepfe(false); }, 0);
    if (!form.dataset.upload || !window.FormData || !window.XMLHttpRequest) return;
    e.preventDefault();
    var xhr = new XMLHttpRequest();
    xhr.open('POST', form.action);
    $('busy-bar').hidden = false;
    xhr.upload.onprogress = function (ev) {
      if (!ev.lengthComputable) return;
      var p = Math.round(ev.loaded * 100 / ev.total);
      $('busy-bar').firstElementChild.style.width = p + '%';
      $('busy-text').textContent = p + ' % (' + mb(ev.loaded) + ' von ' + mb(ev.total) + ' MB)';
    };
    xhr.upload.onload = function () {
      $('busy-bar').hidden = true;
      zeige('Wird eingespielt …', form.dataset.busyNachUpload || 'Gleich fertig.');
    };
    xhr.onload = function () {
      document.open(); document.write(xhr.responseText); document.close();
      window.scrollTo(0, 0);  // Ergebnis-Meldung steht oben
    };
    xhr.onerror = xhr.ontimeout = function () {
      $('busy-bar').hidden = true;
      var biene = document.querySelector('#busy-modal .loading-bee');
      if (biene) biene.style.display = 'none';
      zeige('❌ Hochladen fehlgeschlagen',
            'Die Verbindung zum Gerät wurde unterbrochen. Bitte erneut versuchen.');
      var ok = document.createElement('button');
      ok.type = 'button'; ok.textContent = 'OK';
      ok.onclick = function () { location.reload(); };
      $('busy-text').after(ok);
    };
    xhr.send(new FormData(form));
  });
  // Zurueck-Taste nach dem Absenden (Seite aus dem Browser-Cache): Fenster zu
  window.addEventListener('pageshow', function (e) {
    if (!e.persisted) return;
    laeuft = false; knoepfe(true); $('busy-modal').classList.remove('show');
  });
})();
</script>
"""

PAGE_LANDING = """<!doctype html>
<html lang="de"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>""" + STYLE + """</style>
</head><body>
{header}
{status}
{update_banner}
{app_cards}
{companion_section}
{wifi_link}<a class="btn" href="/backup">📦 Backups</a>
<a class="btn" href="/update">🔄 Update</a>
<a class="btn" href="/hilfe">❓ Hilfe</a>
<div class="msg" style="font-size:.9rem;">
<strong>IP-Adressen:</strong><br>
{ip_lines}
</div>
{stats_line}
{system_buttons}
{donate_section}

<div id="companion-install-modal" class="modal-backdrop" data-adressen="{portal_adressen}">
  <div class="modal-box" id="companion-install-modal-content"></div>
</div>
<script>
// install.sh startet einen frischen Pi am Ende neu (Hostname-Umbenennung).
// Danach ist der Status im Portal leer ({{done: true, ok: null}}), die App aber
// registriert ('installed') - das ist dann Erfolg, kein Abbruch.
var companionInstallFehler = 0;
function companionInstallPoll(appId, label, content) {{
  fetch('/companion/install/status/' + appId).then(r => r.json()).then(function(d) {{
    var neustart = companionInstallFehler >= 3;
    companionInstallFehler = 0;
    if (!d.done) {{ setTimeout(function() {{ companionInstallPoll(appId, label, content); }}, 3000); return; }}
    if (d.ok) {{
      content.innerHTML = '<div class="msg ok">✅ ' + d.detail + '</div>';
    }} else if (d.ok === null && d.installed) {{
      content.innerHTML = '<div class="msg ok">✅ ' + label + ' wurde installiert' +
        (neustart ? ', das Gerät wurde dabei neu gestartet.' : '.') + '</div>';
    }} else {{
      content.innerHTML = '<div class="msg err">❌ ' + (d.detail || 'Installation abgebrochen.') + '</div>';
    }}
    setTimeout(function() {{ window.location.reload(); }}, 3000);
  }}).catch(function() {{
    companionInstallFehler++;
    if (companionInstallFehler === 3) {{
      var adressen = JSON.parse(document.getElementById('companion-install-modal').dataset.adressen || '[]');
      var links = adressen.map(function(a) {{ return '<a href="' + a + '">' + a + '</a>'; }}).join(' oder ');
      var hinweis = document.getElementById('companion-install-neustart');
      if (hinweis) {{
        hinweis.innerHTML = '🔄 Das Gerät startet gerade neu (dauert etwa 1–2 Minuten). ' +
          'Die Seite meldet sich danach von selbst.' +
          (links ? ' Falls nicht, das Portal über die IP-Adresse aufrufen: ' + links : '');
        hinweis.style.display = 'block';
      }}
    }}
    setTimeout(function() {{ companionInstallPoll(appId, label, content); }}, 3000);
  }});
}}
function startCompanionInstall(companionAppId, companionLabel, warning) {{
  var question = companionLabel + ' jetzt automatisch von GitHub herunterladen und installieren?';
  if (warning) {{
    question = '⚠️ Achtung\\n\\n' + warning + '\\n\\n' + companionLabel + ' trotzdem von GitHub herunterladen und installieren?';
  }}
  if (!confirm(question)) {{
    return false;
  }}
  var modal = document.getElementById('companion-install-modal');
  var content = document.getElementById('companion-install-modal-content');
  content.innerHTML = '<h1>""" + SPINNER_SVG + """Installiere ' + companionLabel + '…</h1>' +
    '<p class="muted">Neueste Version wird von GitHub geladen und eingerichtet. ' +
    'Das kann einige Minuten dauern – bitte die Seite nicht schließen.</p>' +
    '<p class="msg warn small" id="companion-install-neustart" style="display:none;"></p>';
  modal.classList.add('show');
  fetch('/app/install/' + companionAppId, {{method: 'POST'}}).then(r => r.json()).then(function(d) {{
    if (!d.started) {{
      content.innerHTML = '<div class="msg err">❌ ' + (d.error || 'Konnte nicht gestartet werden.') + '</div>' +
        '<button type="button" onclick="window.location.reload()">OK</button>';
      return;
    }}
    companionInstallPoll(companionAppId, companionLabel, content);
  }}).catch(function() {{ companionInstallPoll(companionAppId, companionLabel, content); }});
  return false;
}}
</script>
</body></html>
"""

TIPS_CONTENT = """
<p class="muted" style="text-align:center; font-size:.9rem;">Für ein eigenes App-Symbol ohne Adressleiste
auf dem Home-Bildschirm. Die App sieht dann auf dem Handy wie eine echte App aus.</p>

<div class="msg ok" style="margin-top:1.5rem;">
🍎 <strong>iPhone/iPad</strong><br>
Das geht nur im <strong>Safari</strong>-Browser – andere Browser (z. B. Chrome)
können auf dem iPhone kein App-Symbol anlegen.
<ol style="margin:.6rem 0 0; padding-left:1.2rem;">
  <li>Die App im <strong>Safari</strong>-Browser öffnen</li>
  <li>Unten in der Leiste die drei <strong>…</strong> antippen, dann (bei iPad: oben) das
      <strong>Teilen-Symbol</strong> ⬆️ antippen</li>
  <li>Im aufklappenden Menü nach unten scrollen und <strong>„Zum Home-Bildschirm“</strong> antippen</li>
  <li>Oben rechts auf <strong>„Hinzufügen“</strong> tippen</li>
</ol>
</div>

<div class="msg ok" style="margin-top:1.5rem;">
🤖 <strong>Android</strong><br>
Am einfachsten im <strong>Chrome</strong>-Browser:
<ol style="margin:.6rem 0 0; padding-left:1.2rem;">
  <li>Die App in <strong>Chrome</strong> öffnen</li>
  <li>Oben rechts auf das <strong>Drei-Punkte-Menü</strong> ⋮ tippen</li>
  <li><strong>„Zum Startbildschirm hinzufügen“</strong> antippen (heißt je nach
      Chrome-Version auch „App installieren“)</li>
  <li>Mit <strong>„Hinzufügen“</strong> bzw. „Installieren“ bestätigen</li>
</ol>
</div>
"""

PAGE_TIPPS = """<!doctype html>
<html lang="de"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Handy-Tipps</title>
<style>""" + STYLE + """</style>
</head><body>
{header}
<h1>📱 Handy-Tipps</h1>""" + TIPS_CONTENT + """
<a class="btn" href="/">← Zurück zur Übersicht</a>
</body></html>
"""

PAGE_HILFE = """<!doctype html>
<html lang="de"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Hilfe</title>
<style>""" + STYLE + """</style>
</head><body>
{header}
<h1>❓ Hilfe</h1>
{app_beschreibungen}
<a class="btn" href="/tipps">📱 Handy-Tipps</a>
<p class="muted" style="font-size:.85rem; margin-top:.4rem;">Die App sieht dann aus wie eine echte App und wird
nicht direkt im Browser geöffnet.</p>
<a class="btn" href="/hilfe/vpn" style="margin-top:1.5rem;">🔒 VPN-Einrichtung</a>
<p class="muted" style="font-size:.85rem; margin-top:.4rem;">Für den Zugriff von unterwegs, außerhalb
des Heimnetzes.</p>
<a class="btn" href="/" style="margin-top:1.5rem;">← Zurück zur Übersicht</a>
</body></html>
"""

PAGE_VPN = """<!doctype html>
<html lang="de"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>VPN-Einrichtung</title>
<style>""" + STYLE + """
  .hilfe-step {{ margin-top: 1rem; }}
  .hilfe-step img {{ max-width: 100%; border-radius: 8px; margin-top: .5rem; display: block; }}
</style>
</head><body>
{header}
<h1>🔒 VPN-Einrichtung</h1>
<p class="muted">Mit einem VPN lässt sich die App auch von unterwegs sicher erreichen, ohne den Zugriff
öffentlich ins Internet freizugeben. Die folgenden Schritte gelten für eine Fritzbox (ab FRITZ!OS 7.39, WireGuard
ist dort eingebaut) und die WireGuard-App auf dem Handy.</p>

<h2>1. Feste Adresse für zu Hause einrichten (DynDNS)</h2>
<p class="muted">Die Internet-Adresse deines Anschlusses ändert sich regelmäßig. Damit das Handy die Fritzbox
von unterwegs trotzdem findet, bekommt sie einen festen Namen (z. B. <code>honigbox.dynv6.net</code>). Das ist
kostenlos und muss <b>vor</b> dem VPN eingerichtet werden.</p>
<div class="hilfe-step">
  <p>Auf <code>dynv6.com</code> ein kostenloses Konto anlegen und anmelden.</p>
  <img src="{vpn_img_prefix}/dyndns-1.png" alt="" onerror="this.style.display='none'">
</div>
<div class="hilfe-step">
  <p>Dort einen Domainnamen anlegen, z. B. <code>honigbox.dynv6.net</code>.</p>
</div>
<div class="hilfe-step">
  <p>dynv6 zeigt zu diesem Namen eine <b>Update-URL</b> und einen <b>Benutzernamen</b> an (eine lange, zufällige
  Zeichenfolge, z. B. <code>xk27Us3sX4RGEc6j-ELaZ3YxnjxsjK</code>). Beides kopieren bzw. notieren.</p>
</div>
<div class="hilfe-step">
  <p>Auf <code>fritz.box</code> anmelden, zu „Internet" → „Freigaben" → Reiter „DynDNS" wechseln und „DynDns aktiv"
  anhaken. Dann eintragen:</p>
  <ul>
    <li><b>Update-URL:</b> die URL von dynv6 (komplett, so wie angezeigt)</li>
    <li><b>Domainnamen:</b> z. B. <code>honigbox.dynv6.net</code></li>
    <li><b>Benutzername:</b> der Benutzername von dynv6 (die lange Zeichenfolge)</li>
    <li><b>Kennwort:</b> <code>none</code></li>
  </ul>
  <p>Mit „Übernehmen" speichern. Ab jetzt meldet die Fritzbox ihre aktuelle Adresse selbst an dynv6.</p>
  <img src="{vpn_img_prefix}/dyndns-2.png" alt="" onerror="this.style.display='none'">
</div>

<h2>2. VPN-Zugang auf der Fritzbox einrichten</h2>
<div class="hilfe-step">
  <p>Im Heimnetz auf <code>fritz.box</code> mit dem Fritzbox-Kennwort anmelden.</p>
  <img src="{vpn_img_prefix}/fritzbox-1.png" alt="" onerror="this.style.display='none'">
</div>
<div class="hilfe-step">
  <p>Zu „Internet" → „Freigaben" → Reiter „VPN (WireGuard)" wechseln und auf „WireGuard-Verbindung hinzufügen" tippen.</p>
  <img src="{vpn_img_prefix}/fritzbox-2.png" alt="" onerror="this.style.display='none'">
</div>
<div class="hilfe-step">
  <p>„Einzelgerät verbinden" auswählen.</p>
  <img src="{vpn_img_prefix}/fritzbox-3.png" alt="" onerror="this.style.display='none'">
</div>
<div class="hilfe-step">
  <p>Einen beliebigen Namen vergeben (z. B. „Handy CF").</p>
  <img src="{vpn_img_prefix}/fritzbox-4.png" alt="" onerror="this.style.display='none'">
</div>
<div class="hilfe-step">
  <p>Zur Bestätigung muss an der Fritzbox nun ein beliebiger Knopf gedrückt werden.</p>
  <img src="{vpn_img_prefix}/fritzbox-5.png" alt="" onerror="this.style.display='none'">
</div>
<div class="hilfe-step">
  <p>Nun wird ein QR-Code angezeigt. Diesen abspeichern und danach mit der WireGuard-App am Handy einscannen.</p>
  <img src="{vpn_img_prefix}/fritzbox-6.png" alt="" onerror="this.style.display='none'">
</div>

<h2>3. WireGuard auf dem Handy einrichten</h2>
<div class="hilfe-step">
  <p>Die App „WireGuard" aus dem App Store (iPhone) bzw. Play Store (Android) installieren.</p>
  <img src="{vpn_img_prefix}/wireguard-1.png" alt="" onerror="this.style.display='none'">
</div>
<div class="hilfe-step">
  <p>App öffnen, auf „+" tippen und „Aus QR-Code scannen" wählen, dann den QR-Code von der Fritzbox-Seite abscannen.</p>
  <img src="{vpn_img_prefix}/wireguard-2.png" alt="" onerror="this.style.display='none'">
</div>
<div class="hilfe-step">
  <p>Verbindung benennen und speichern.</p>
  <img src="{vpn_img_prefix}/wireguard-3.png" alt="" onerror="this.style.display='none'">
</div>

<div class="msg ok" style="margin-top:1.5rem;">Von unterwegs: in der WireGuard-App den Schalter aktivieren, um sich
mit dem Heimnetz zu verbinden – danach ist die App wie gewohnt erreichbar.</div>

<p class="muted" style="font-size:.8rem; margin-top:1rem;">Menübezeichnungen können sich je nach FRITZ!OS-/App-Version
leicht unterscheiden.</p>

<a class="btn" href="/hilfe" style="margin-top:1.5rem;">← Zurück zur Hilfe</a>
</body></html>
"""

PAGE_FORM = """<!doctype html>
<html lang="de"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>WLAN-Einstellungen</title>
<style>""" + STYLE + """</style>
</head><body>
{header}
<h1>📶 WLAN-Einstellungen</h1>
{status}
{message}
<form method="post" action="/wifi/connect">
  <label for="ssid">WLAN-Name (SSID)</label>
  <div id="ssid-loading" class="msg">""" + SPINNER_SVG + """Suche nach WLAN-Netzen…</div>
  <select id="ssid" name="ssid" style="display:none"></select>
  <input id="ssid_manual" name="ssid_manual" placeholder="SSID manuell" style="display:none; margin-top:.5rem">
  <label for="password">WLAN-Passwort</label>
  <input type="password" id="password" name="password" autocomplete="off">
  <button type="submit">Verbinden</button>
</form>
{disconnect_form}
{saved_profiles}
<a class="btn" href="/" style="margin-top:1.5rem;">← Zurück zur Übersicht</a>
<script>
fetch('/wifi/networks').then(r => r.json()).then(function(nets) {{
  var loading = document.getElementById('ssid-loading');
  var sel = document.getElementById('ssid');
  var manual = document.getElementById('ssid_manual');
  if (nets && nets.length) {{
    nets.forEach(function(n) {{
      var opt = document.createElement('option');
      opt.value = n.ssid; opt.textContent = n.ssid;
      sel.appendChild(opt);
    }});
    var manualOpt = document.createElement('option');
    manualOpt.value = ''; manualOpt.textContent = '– manuell eingeben –';
    sel.appendChild(manualOpt);
    sel.style.display = '';
  }} else {{
    manual.placeholder = 'SSID (kein Netz gefunden)';
  }}
  manual.style.display = '';
  loading.style.display = 'none';
}}).catch(function() {{
  var loading = document.getElementById('ssid-loading');
  loading.textContent = '❌ Fehler beim Suchen nach WLAN-Netzen.';
  document.getElementById('ssid_manual').style.display = '';
}});
</script>
</body></html>
"""

DISCONNECT_FORM = """
<form method="post" action="/wifi/disconnect" onsubmit="return confirmDisconnect()">
  <button type="submit" class="btn-danger">🔌 WLAN trennen</button>
</form>
<script>
function confirmDisconnect() {
  if (!confirm('WLAN wirklich trennen? Die App ist danach eventuell ' +
               'nicht mehr erreichbar, falls kein Netzwerkkabel angeschlossen ist.')) {
    return false;
  }
  return confirm('Ganz sicher? Diese WLAN-Einstellungen-Seite bleibt zwar erreichbar, ' +
                  'aber die App kann offline gehen, bis ein neues WLAN eingerichtet ist.');
}
</script>
"""

PAGE_CONNECTING = """<!doctype html>
<html lang="de"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Verbinde…</title>
<style>""" + STYLE + """</style>
</head><body>
<div id="status">
  <h1>""" + SPINNER_SVG + """Verbinde mit „{ssid}“…</h1>
  <p>Der Pi verbindet sich jetzt mit dem WLAN. Falls gerade eine andere
  WLAN-Verbindung aktiv war, bleibt sie bestehen, falls die neue nicht
  klappt.</p>
</div>
<a class="btn" href="/">← Zurück zur Übersicht</a>
<script>
function esc(t) {{ var d = document.createElement('div'); d.textContent = t; return d.innerHTML; }}
(function poll() {{
  fetch('/wifi/status').then(r => r.json()).then(data => {{
    if (!data.done) {{ setTimeout(poll, 1500); return; }}
    var el = document.getElementById('status');
    if (data.ok) {{
      el.innerHTML = '<div class="msg ok">✅ Verbindung erfolgreich hergestellt! ' +
        'Weiter zur Setup-Seite …</div>';
      setTimeout(function() {{
        window.location.href = 'http://' + location.hostname + '/';
      }}, 2500);
    }} else if (data.saved) {{
      el.innerHTML = '<div class="msg warn">⚠️ Verbindung jetzt nicht möglich'
        + (data.detail ? ' (' + esc(data.detail) + ')' : '') + '.<br><br>'
        + '💾 Die Zugangsdaten für „' + esc(data.ssid) + '“ sind aber gespeichert. Die Box verbindet '
        + 'sich automatisch, sobald dieses WLAN in Reichweite ist.</div>'
        + '<a class="btn" href="/wifi">Zurück zu den WLAN-Einstellungen</a>';
    }} else {{
      el.innerHTML = '<div class="msg err">❌ Verbindung fehlgeschlagen'
        + (data.detail ? ': ' + esc(data.detail) : '') + '</div>'
        + '<a class="btn" href="/wifi">Zurück zu den WLAN-Einstellungen</a>';
    }}
  }}).catch(() => setTimeout(poll, 1500));
}})();
</script>
</body></html>
"""

PAGE_BACKUP = """<!doctype html>
<html lang="de"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Backups</title>
<style>""" + STYLE + """</style>
</head><body>
{header}
<h1>📦 Backups</h1>
{message}
{all_backup_button}
{app_sections}
{usb_section}

<details class="more bk-settings">
<summary>⚙️ Einstellungen · max. {max_backups} Backups je Ort, nachts 03:30</summary>
<p class="muted small">Backups laufen automatisch jede Nacht (03:30 Uhr) – aber nur, wenn sich
seit dem letzten Backup etwas geändert hat (schont die SD-Karte). Aufbewahrung
nach dem Vater-Sohn-Prinzip: die letzten 14 Tage einzeln, danach ausgedünnt auf
eine Sicherung pro Woche, Monat und Jahr. Einzige Einstellung ist die Gesamtanzahl
(gilt gemeinsam für alle Apps je Ort).</p>
<form method="post" action="/backup/settings">
  <label for="max_backups">Max. Anzahl Backups insgesamt (je Ort)</label>
  <input type="number" id="max_backups" name="max_backups" min="20" max="200" value="{max_backups}">
  <button type="submit">Einstellung speichern</button>
</form>
</details>

<a class="btn" href="/">← Zurück zur Übersicht</a>
{busy_modal}
<div id="format-modal" class="modal-backdrop">
  <div class="modal-box" id="format-modal-content"></div>
</div>
<script>
function confirmFormat(warning) {{
  return confirm(warning) &&
         confirm('Wirklich ganz sicher? Formatieren löscht alle vorhandenen Daten auf dem Stick unwiderruflich.');
}}
function startFormat(form, warning) {{
  if (!confirmFormat(warning)) return false;
  var modal = document.getElementById('format-modal');
  var content = document.getElementById('format-modal-content');
  content.innerHTML = '<h1>""" + SPINNER_SVG + """Formatiere…</h1>' +
    '<p class="muted">Bitte warten – das kann je nach Stick-Größe einige Minuten dauern.</p>';
  modal.classList.add('show');
  fetch('/backup/usb/format', {{method: 'POST', body: new URLSearchParams(new FormData(form))}});
  (function poll() {{
    fetch('/backup/usb/format-status').then(r => r.json()).then(function(d) {{
      if (!d.done) {{ setTimeout(poll, 2000); return; }}
      content.innerHTML = d.ok
        ? '<div class="msg ok">✅ ' + d.detail + '</div>'
        : '<div class="msg err">❌ ' + d.detail + '</div>';
      setTimeout(function() {{ window.location.reload(); }}, 2000);
    }}).catch(function() {{ setTimeout(poll, 2000); }});
  }})();
  return false;
}}
</script>
</body></html>
"""

# Eine Seite je App fuer Herunterladen UND Wiederherstellen (bis 2026-10-11
# zwei getrennte Seiten mit je einer Auswahlliste - auf dem Handy doppelt und
# unuebersichtlich). Erreichbar ueber /backup/app/<id>; die alten Adressen
# /backup/restore/<id> und /backup/downloads/<id> zeigen dieselbe Seite.
PAGE_APP_BACKUPS = """<!doctype html>
<html lang="de"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Backups {app_label}</title>
<style>""" + STYLE + """</style>
</head><body>
{header}
<h1>{app_emoji} {app_label} – Backups</h1>
{message}
<form method="post" action="/backup/create/{app_id}" data-busy="Backup wird erstellt …">
  <input type="hidden" name="zurueck" value="app">
  <button type="submit">📦 Jetzt sichern</button>
</form>
<h2>Vorhandene Backups</h2>
<p class="muted small">⬇ Laden speichert das Backup auf diesem Gerät. ♻ Einspielen ersetzt
<strong>{restored_label}</strong> durch diesen Stand – der App-Code bleibt unangetastet,
{app_label} startet danach automatisch neu.</p>
{backup_list}

<details class="more">
<summary>♻ Backup-Datei von diesem Gerät einspielen</summary>
<!-- Bewusst KEIN accept-Attribut: Safari auf dem iPhone kann ".tar.gz" keinem
     Dateityp zuordnen, "Datei auswählen" tat dort gar nichts (2026-10-11).
     Was hochgeladen wird, prueft restore_backup_from_file() ohnehin selbst. -->
<form method="post" action="/backup/restore-upload/{app_id}" enctype="multipart/form-data"
      onsubmit="return confirmRestore('der ausgewählten Datei')"
      data-busy="Backup wird hochgeladen …" data-upload="1"
      data-busy-text="Bitte die Seite nicht schließen."
      data-busy-nach-upload="{app_label} wird kurz angehalten und mit dem Backup neu gestartet.">
  <label for="upload_file">Backup-Datei auswählen (.tar.gz oder .tar)</label>
  <input type="file" id="upload_file" name="file" required>
  <button type="submit" class="btn-danger">♻ Datei einspielen</button>
</form>
</details>

<a class="btn" href="/backup">← Zurück</a>
{busy_modal}
<script>
var RESTORED_LABEL = {restored_label_js};
function confirmRestore(name) {{
  return confirm(RESTORED_LABEL + ' wirklich aus „' + name + '“ wiederherstellen? ' +
                 'Alle Änderungen seit diesem Backup gehen dabei verloren.') &&
         confirm('Ganz sicher? Dieser Schritt lässt sich nicht rückgängig machen.');
}}
</script>
</body></html>
"""

PAGE_UPDATE = """<!doctype html>
<html lang="de"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Update</title>
<style>""" + STYLE + """</style>
</head><body>
{header}
<h1>🔄 Update</h1>
{message}
{run_status}
{summary}
{app_sections}
{system_card}
{self_update_card}
<a class="btn" href="/">← Zurück zur Übersicht</a>

<div id="update-modal" class="modal-backdrop">
  <div class="modal-box" id="update-modal-content"></div>
</div>
<script>
var SPINNER = '""" + SPINNER_SVG + """';
function openUpdateModal(title, hint) {{
  var content = document.getElementById('update-modal-content');
  content.innerHTML = '<h1>' + SPINNER + title + '</h1>' +
    '<p class="update-progress" style="font-weight:600; min-height:1.4em;"></p>' +
    '<p class="muted">' + hint + '</p>' +
    '<div class="update-long"></div>';
  document.getElementById('update-modal').classList.add('show');
  return content;
}}
// Nach einem Selbst-Update startet das Portal neu - dann nicht auf einer
// Fehlerseite landen, sondern warten, bis es wieder antwortet.
function reloadWhenReachable() {{
  fetch('/update', {{cache: 'no-store'}}).then(function(r) {{
    if (r.ok) {{ window.location.reload(); }} else {{ setTimeout(reloadWhenReachable, 3000); }}
  }}).catch(function() {{ setTimeout(reloadWhenReachable, 3000); }});
}}
// ok: true/false/null (null = kein Ergebnis bekannt). Text per textContent,
// Fehlermeldungen koennen Ausgaben von install.sh enthalten. Erfolg laedt
// automatisch neu, alles andere bleibt zum Lesen stehen.
function showResult(content, ok, text) {{
  var box = document.createElement('div');
  box.className = ok === true ? 'msg ok' : (ok === false ? 'msg err' : 'msg');
  box.style.whiteSpace = 'pre-line';
  if (text.indexOf('\\n') >= 0) box.style.textAlign = 'left';
  box.textContent = (ok === true ? '✅ ' : (ok === false ? '❌ ' : 'ℹ️ ')) + text;
  content.innerHTML = '';
  content.appendChild(box);
  if (ok === true) {{ setTimeout(reloadWhenReachable, 2500); return; }}
  var btn = document.createElement('button');
  btn.type = 'button';
  btn.textContent = 'OK';
  btn.onclick = reloadWhenReachable;
  content.appendChild(btn);
}}
function updatePoll(appId, content) {{
  fetch('/update/status/' + appId, {{cache: 'no-store'}}).then(r => r.json()).then(function(d) {{
    if (!d.done) {{
      var p = content.querySelector('.update-progress');
      if (p && d.progress) p.textContent = d.progress;
      showLongHint(content.querySelector('.update-long'), d.elapsed_s, d.long_running_s);
      setTimeout(function() {{ updatePoll(appId, content); }}, 2000);
      return;
    }}
    if (d.ok === true || d.ok === false) {{
      showResult(content, d.ok, d.detail || (d.ok ? 'Fertig.' : 'Fehlgeschlagen (keine Details).'));
    }} else {{
      showResult(content, null, 'Zu diesem Vorgang liegt kein Ergebnis vor. Bitte den Stand auf der Seite prüfen.');
    }}
  }}).catch(function() {{ setTimeout(function() {{ updatePoll(appId, content); }}, 2000); }});
}}
// Erst die Antwort auf den Start abwarten, dann pollen - frueher lief beides
// gleichzeitig, und eine zu fruehe Statusabfrage meldete "fertig" ohne
// Ergebnis (das leere ❌).
function startJob(url, body, appId, content) {{
  var init = {{method: 'POST'}};
  if (body) init.body = body;
  fetch(url, init).then(r => r.json()).then(function(d) {{
    if (!d.started) {{ showResult(content, false, d.error || 'Konnte nicht gestartet werden.'); return; }}
    updatePoll(appId, content);
  }}).catch(function() {{ updatePoll(appId, content); }});
}}
var CAN_REBOOT = {can_reboot};
var LONG_HINT = {long_running_hint};
// Hinweis + (auf dem Pi) Neustart-Button, wenn ein Vorgang ungewoehnlich lange
// laeuft - sonst gaebe es keinen Ausweg aus einem haengenden Vorgang.
function showLongHint(el, elapsed, limit) {{
  if (!el || el.dataset.shown || !elapsed || !limit || elapsed < limit) return;
  el.dataset.shown = '1';
  var p = document.createElement('p');
  p.textContent = '⚠️ ' + LONG_HINT;
  el.appendChild(p);
  if (CAN_REBOOT) {{
    var f = document.createElement('form');
    f.method = 'post';
    f.action = '/system/reboot?force=1';
    f.onsubmit = function() {{ return confirm('Pi jetzt neu starten? Der laufende Vorgang wird dabei abgebrochen.'); }};
    var b = document.createElement('button');
    b.type = 'submit';
    b.className = 'btn-danger btn-small';
    b.textContent = '🔄 Pi neu starten';
    f.appendChild(b);
    el.appendChild(f);
  }}
}}
// Seite wurde geoeffnet, waehrend ein Web-Vorgang laeuft: Dialog wieder zeigen.
function resumeJob(key, what) {{
  var content = openUpdateModal(what + '…',
    'Dieser Vorgang läuft bereits. Du kannst die Seite schließen, er läuft auf dem Gerät weiter.');
  updatePoll(key, content);
}}
// Fremder Vorgang (naechtlicher Lauf, Selbst-Update): warten, dann neu laden.
function watchLock() {{
  fetch('/update/lock-status', {{cache: 'no-store'}}).then(r => r.json()).then(function(d) {{
    if (!d.busy) {{ reloadWhenReachable(); return; }}
    showLongHint(document.getElementById('lock-long'), d.elapsed_s, d.long_running_s);
    setTimeout(watchLock, 5000);
  }}).catch(function() {{ setTimeout(watchLock, 5000); }});
}}
function startUpdate(appId, tag) {{
  if (!confirm('Auf Version ' + tag + ' aktualisieren? Vorher wird automatisch ein Backup erstellt.')) {{
    return false;
  }}
  var content = openUpdateModal('Aktualisiere…',
    'Backup wird erstellt, neue Version heruntergeladen und installiert. ' +
    'Das kann einige Minuten dauern – bitte die Seite nicht schließen.');
  startJob('/update/run/' + appId, null, appId, content);
  return false;
}}
function startVersionSwitch(form, appId) {{
  var tag = form.querySelector('select').value;
  if (!tag) return false;
  if (!confirm('Wirklich auf Version ' + tag + ' wechseln? Vorher wird automatisch ein Backup erstellt.')) {{
    return false;
  }}
  var content = openUpdateModal('Wechsle Version…',
    'Backup wird erstellt, gewählte Version heruntergeladen und installiert. ' +
    'Das kann einige Minuten dauern – bitte die Seite nicht schließen.');
  startJob('/update/switch/' + appId, new URLSearchParams(new FormData(form)), appId, content);
  return false;
}}
function startUpdateAll() {{
  if (!confirm('Alle Apps mit neuer Version aktualisieren? Vorher wird pro App automatisch ein Backup erstellt.')) {{
    return false;
  }}
  var content = openUpdateModal('Aktualisiere alle Apps…',
    'Die Apps werden nacheinander aktualisiert, bereits aktuelle übersprungen. ' +
    'Das kann einige Minuten dauern – bitte die Seite nicht schließen.');
  startJob('/update/run-all', null, '_all', content);
  return false;
}}
function startInstallRun(appId) {{
  if (!confirm('install.sh jetzt erneut von GitHub laden und ausführen? Sinnvoll nach einem ' +
               'Update, das auch install.sh selbst betrifft (z. B. neue Setup-Funktionen).')) {{
    return false;
  }}
  var content = openUpdateModal('install.sh wird ausgeführt…',
    'Lädt die neueste Version von GitHub und führt deren install.sh aus. ' +
    'Das kann einige Minuten dauern – bitte die Seite nicht schließen.');
  startJob('/update/run-install/' + appId, null, appId, content);
  return false;
}}
// Solange der Paketstand noch ermittelt wird: nur die Karte nachladen (nicht
// die ganze Seite, die fragt GitHub ab). Gibt nach etwa 2 Minuten auf.
function warteAufPaketstand(versuch) {{
  var hinweis = document.getElementById('system-wartet');
  if (!hinweis) {{ return; }}
  if (versuch > 40) {{
    hinweis.textContent = 'Der Paketstand wird noch ermittelt. Bitte die Seite später neu laden.';
    return;
  }}
  setTimeout(function() {{
    fetch('/update/system-karte', {{cache: 'no-store'}}).then(function(r) {{
      if (!r.ok) {{ throw new Error(r.status); }}
      return r.text();
    }}).then(function(t) {{
      // Wartet die Karte noch, bleibt die alte stehen: Aufgeklapptes klappt sonst zu.
      if (t && t.indexOf('id="system-wartet"') < 0) {{
        document.getElementById('system-karte').outerHTML = t;
      }}
    }}).catch(function() {{}}).then(function() {{ warteAufPaketstand(versuch + 1); }});
  }}, 3000);
}}
warteAufPaketstand(1);

function startSystemUpgrade() {{
  if (!confirm('Jetzt alle Pakete des Raspberry Pi aktualisieren?\\n\\n' +
               'Das dauert einige Minuten. Bitte solange nicht den Strom trennen. ' +
               'Auch Kernel und Kamera-Software können dabei sein. Das lässt sich nicht rückgängig machen. ' +
               'Danach bitte die Kamera testen.')) {{
    return false;
  }}
  var content = openUpdateModal('Systemupdates…',
    'Pakete werden heruntergeladen und installiert. Du kannst die Seite schließen, ' +
    'das Update läuft auf dem Gerät weiter.');
  startJob('/update/system', null, '_system', content);
  return false;
}}
function updateVersionSwitchButton(select, appId) {{
  var btn = document.getElementById('version-switch-btn-' + appId);
  var isCurrent = select.value === select.dataset.current;
  var opt = select.options[select.selectedIndex];
  var isOlder = !!(opt && opt.dataset.older);
  btn.disabled = isCurrent;
  btn.classList.toggle('btn-danger', isOlder);
  btn.classList.toggle('btn-quiet', !isOlder);
  btn.textContent = isOlder ? 'Auf ältere Version zurückwechseln' : 'Version installieren';
  btn.style.opacity = isCurrent ? '.5' : '1';
}}
document.querySelectorAll('select[data-app-id]').forEach(function(sel) {{
  updateVersionSwitchButton(sel, sel.dataset.appId);
}});
function selfUpdatePoll(content) {{
  fetch('/update/self-update-check/status', {{cache: 'no-store'}}).then(r => r.json()).then(function(d) {{
    if (!d.done) {{ setTimeout(function() {{ selfUpdatePoll(content); }}, 2000); return; }}
    showResult(content, d.ok === true, d.detail || (d.ok ? 'Fertig.' : 'Fehler.'));
  }}).catch(function() {{ setTimeout(function() {{ selfUpdatePoll(content); }}, 2000); }});
}}
function startSelfUpdateCheck() {{
  if (!confirm('Jetzt auf eine neue Portal-Version prüfen? Falls eine gefunden wird, startet der Dienst kurz neu - diese Seite ist dann kurz nicht erreichbar.')) {{
    return false;
  }}
  var content = openUpdateModal('Prüfe auf neue Version…', 'Das kann bis zu einer Minute dauern.');
  fetch('/update/self-update-check', {{method: 'POST'}}).then(r => r.json()).then(function(d) {{
    if (!d.started) {{ showResult(content, false, d.error || 'Konnte nicht gestartet werden.'); return; }}
    selfUpdatePoll(content);
  }}).catch(function() {{
    selfUpdatePoll(content);
  }});
  return false;
}}
{run_status_js}
</script>
</body></html>
"""

PAGE_SYSTEM_ACTION = """<!doctype html>
<html lang="de"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{action}…</title>
<style>""" + STYLE + """</style>
</head><body>
<h1>""" + SPINNER_SVG + """Pi {verb}…</h1>
<p>{hint}</p>
{retry_script}
</body></html>
"""

PAGE_SYSTEM_ACTION_BESTAETIGEN = """<!doctype html>
<html lang="de"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Vorgang läuft</title>
<style>""" + STYLE + """</style>
</head><body>
{header}
<div class="msg err">⚠️ Gerade läuft: {laeuft}. Wenn der Pi jetzt {aktion} wird, bricht das
diesen Vorgang ab - eine App kann danach halb aktualisiert sein.</div>
<p>Besser abwarten, bis der Vorgang fertig ist (Seite „Update“ zeigt den Fortschritt).</p>
<div class="btn-row">
<a class="btn" href="/">← Abbrechen</a>
<form method="post" action="{pfad}?force=1">
  <button type="submit" class="btn-danger btn-small">Trotzdem {aktion}</button>
</form>
</div>
</body></html>
"""

RETRY_SCRIPT = """
<script>
setTimeout(function poll() {
  fetch('/', {cache: 'no-store'}).then(function(r) {
    if (r.ok) { window.location.href = '/'; } else { setTimeout(poll, 3000); }
  }).catch(function() { setTimeout(poll, 3000); });
}, 15000);
</script>
"""

STOP_SPINNER_SCRIPT = """
<script>
setTimeout(function() {
  var el = document.querySelector('.loading-bee');
  if (el) { el.style.animation = 'none'; el.style.opacity = '.4'; }
}, 20000);
</script>
"""


# --------------------------------------------------------------------------
# App-Registry
# --------------------------------------------------------------------------

# Optionale Felder (nicht in _REQUIRED_TOP_LEVEL_FIELDS, weil ein Descriptor
# ohne sie trotzdem vollstaendig gueltig ist):
#   "donate": {"text", "url", "button_label"} - Spenden-Hinweis auf der Startseite.
#   "companion": {"app_id", "label", "github_repo"} + optional "emoji",
#     "install_script_path" (Default "setup/install.sh"), "beschreibung" -
#     Partner-App, die sich per Button dieser App aus nachinstallieren laesst
#     (siehe render_landing()/_run_companion_install_in_background()).
#     Zusaetzlich optional im "companion"-Objekt "warnung_ohne_pi": Text, der
#     auf Systemen OHNE Raspberry Pi vor dem Installieren per confirm()
#     angezeigt wird (nur Warnung, keine Sperre).
#   "beschreibung": kurzer Text, was die App macht - erscheint auf /hilfe
#     (siehe render_app_beschreibungen()).
#   "busy_check": {"json_file", "key"} - JSON-Datei der App mit einem Bool-Feld;
#     ist es wahr (z. B. Tuer offen = Foto-Zyklus laeuft), startet die nachtliche
#     Auto-Reparatur (install.sh) in dieser Nacht nicht (siehe
#     app_is_busy()/run_update_check_once()).
_REQUIRED_TOP_LEVEL_FIELDS = (
    "id", "label", "emoji", "app_port_default", "app_port_env_file", "app_port_env_var",
    "backup", "update",
)
_REQUIRED_BACKUP_FIELDS = ("script", "prefix", "restore_data_prefix", "restore_target_dir")
_REQUIRED_UPDATE_FIELDS = ("github_repo", "version_file", "version_regex")


def _validate_app_descriptor(app, name):
    """Prueft, ob ein Descriptor alle Felder mitbringt, die render_header()/
    render_landing()/render_backup_overview()/render_update_overview() und
    die Backup-/Update-Engine ungeprueft per app[...] auslesen. Nur 'id' zu
    pruefen (wie fruehere Version) reichte nicht - ein Descriptor mit z.B.
    'id' aber ohne 'label' liess den kompletten Server bei JEDER Seite mit
    KeyError abstuerzen, nicht nur bei der betroffenen App. Gibt (True, None)
    oder (False, Fehlertext) zurueck."""
    if not isinstance(app, dict) or not app.get("id"):
        return False, "kein gueltiges 'id'-Feld"
    for field in _REQUIRED_TOP_LEVEL_FIELDS:
        if field not in app:
            return False, f"Feld '{field}' fehlt"
    if not isinstance(app["backup"], dict):
        return False, "'backup' ist kein Objekt"
    for field in _REQUIRED_BACKUP_FIELDS:
        if field not in app["backup"]:
            return False, f"Feld 'backup.{field}' fehlt"
    if not isinstance(app["update"], dict):
        return False, "'update' ist kein Objekt"
    for field in _REQUIRED_UPDATE_FIELDS:
        if field not in app["update"]:
            return False, f"Feld 'update.{field}' fehlt"
    return True, None


def load_apps():
    """Liest alle *.json-Beschreibungen aus APPS_DIR ein (siehe Modul-
    Docstring fuer das erwartete Schema). Kaputte/unvollstaendige Dateien
    werden uebersprungen (nach stderr geloggt) statt den Server abstuerzen
    zu lassen. Kein Cache - immer frisch von der Platte, damit eine frisch
    per install.sh registrierte App ohne Neustart dieses Portals auftaucht."""
    apps = []
    try:
        names = sorted(os.listdir(APPS_DIR))
    except OSError:
        return []
    for name in names:
        if not name.endswith(".json"):
            continue
        path = os.path.join(APPS_DIR, name)
        try:
            with open(path, encoding="utf-8") as f:
                app = json.load(f)
        except (OSError, json.JSONDecodeError) as e:
            print(f"setup_portal: apps.d/{name} konnte nicht gelesen werden: {e}", file=sys.stderr)
            continue
        valid, reason = _validate_app_descriptor(app, name)
        if not valid:
            print(f"setup_portal: apps.d/{name} ist unvollstaendig ({reason}) - ignoriert.", file=sys.stderr)
            continue
        apps.append(app)
    apps.sort(key=lambda a: a["id"])
    return apps


def get_app(app_id):
    for app in load_apps():
        if app["id"] == app_id:
            return app
    return None


def _read_env_port(path, var_name, default):
    """Liest einen Port aus einer systemd-EnvironmentFile-artigen Datei
    (KEY=VALUE je Zeile) - fuer Ports, die ein ANDERER Dienst (mit eigenem
    Prozess/Environment) gewaehlt hat, z. B. die eigentliche App."""
    try:
        with open(path) as f:
            content = f.read()
        m = re.search(rf"^{re.escape(var_name)}=(\d+)", content, re.MULTILINE)
        if m:
            return int(m.group(1))
    except OSError:
        pass
    return default


def _host_without_port(host):
    if host.startswith("["):  # IPv6-Literal, z.B. [::1]:8080
        idx = host.rfind("]")
        return host[:idx + 1] if idx != -1 else host
    return host.rsplit(":", 1)[0] if ":" in host else host


# Schutz gegen fremde Webseiten: Das Portal hat bewusst keinen Login (LAN),
# aber jede Internetseite, die ein Geraet im Heimnetz oeffnet, konnte per
# Formular-Autosubmit bzw. fetch(no-cors) schreibende Aktionen ausloesen
# (Herunterfahren, USB-Stick formatieren, Backup einspielen) und ueber DNS-
# Rebinding sogar Backups mit Pushover-/Telegram-Tokens lesen. Deshalb:
# Host-Header nur mit lokalen Namen/IPs, und bei POST muss Origin/Referer
# zum Host passen. Weitere Namen: SETUP_PORTAL_ERLAUBTE_HOSTS (kommagetrennt)
# in /etc/default/setup-portal.
_LOKALE_HOST_ENDUNGEN = (".local", ".lan", ".home", ".home.arpa", ".internal", ".intranet",
                         ".localdomain", ".fritz.box", ".box")


def _host_erlaubt(host_header):
    name = _host_without_port((host_header or "").strip()).strip("[]").lower().rstrip(".")
    if not name or "." not in name or name.endswith(_LOKALE_HOST_ENDUNGEN):
        return True
    try:
        ipaddress.ip_address(name)
        return True
    except ValueError:
        pass
    if name in (socket.gethostname().lower(), socket.getfqdn().lower()):
        return True
    extra = os.environ.get("SETUP_PORTAL_ERLAUBTE_HOSTS", "")
    return name in {h.strip().lower() for h in extra.split(",") if h.strip()}


def _herkunft_passt(origin, referer, host_header):
    """True, wenn ein POST von einer Seite dieses Portals selbst kommt.
    Ohne Origin und Referer (curl, Skripte) erlaubt - Browser schicken bei
    POST immer einen Origin."""
    quelle = origin or referer
    if not quelle:
        return True
    if quelle == "null":
        return False
    try:
        netloc = urlsplit(quelle).netloc
    except ValueError:
        return False
    return netloc.lower() == (host_header or "").strip().lower()


# Markierungen fuer Neustarts, die das Portal ohne Login ausloest (Update,
# Wiederherstellung, install.sh, "Neu starten"): Die Apps oeffnen nach einem
# so ausgeloesten Start kein Passwort-Reset-Fenster - sonst koennte jeder im
# LAN per Portal-Klick (oder durch Abpassen des Auto-Updates) ein neues
# Passwort setzen. Gelesen von honigbox galerie_server.py / imker-app server.py.
AUTO_NEUSTART_DIR = "/var/lib/beetown-auto-neustart"


def markiere_auto_neustart(namen):
    try:
        os.makedirs(AUTO_NEUSTART_DIR, mode=0o755, exist_ok=True)
        for name in namen:
            if re.fullmatch(r"[A-Za-z0-9@._-]+", name or ""):
                with open(os.path.join(AUTO_NEUSTART_DIR, name), "w") as f:
                    f.write(f"{int(time.time())}\n")
    except OSError:
        pass


def app_url(app, request_host=None):
    port = _read_env_port(app["app_port_env_file"], app["app_port_env_var"], app["app_port_default"])
    host = _host_without_port(request_host) if request_host else f"{socket.gethostname()}.local"
    return f"http://{host}" if port == 80 else f"http://{host}:{port}"


def _apps_heading():
    """(Emoji-Praefix, Titel-Text) fuer Header/Landing-Titel. Nutzerwunsch
    2026-08-10: fest auf "BeeTown Setup-Portal" statt frueher dynamisch aus
    Anzahl registrierter Apps/IS_PI abgeleitet (z.B. "BeeTown-Pi" vs.
    "BeeTown-Setup" je nach Geraet) - verwirrte mehr, als es half, sobald
    HonigBox und die Imkerei-App (beide unter der Marke "BeeTown") auf
    unterschiedlichen Geraeten liefen. Einzige Konstante hier bewusst NICHT
    ueber apps.d/*.json konfigurierbar (anders als donate/companion/
    beschreibung) - der Nutzer hat nur genau diese beiden BeeTown-Apps,
    ein generischer Mechanismus wuerde hier keinen echten Zweck erfuellen."""
    return "🐝", "BeeTown Setup-Portal"


def _heading_html(text):
    """Erstes Wort gross, Rest kleiner (einheitlich mit BeeTown/HonigBox:
    "BeeTown" gross, Zusatz wie "Setup-Portal" kleiner dahinter)."""
    first, _, rest = text.partition(" ")
    if not rest:
        return html.escape(text)
    return f'{html.escape(first)} <span class="name-sub">{html.escape(rest)}</span>'


def render_header():
    emoji, text = _apps_heading()
    return (f'<div class="header"><span class="logo">{emoji or "🐝"}</span>'
            f'<div class="name">{_heading_html(text)}'
            f'<span class="portal-version">v{PORTAL_VERSION}</span></div></div>')


def render_app_beschreibungen():
    """Kurzbeschreibung jeder installierten App mit optionalem "beschreibung"-
    Feld im Descriptor - rein deklarativ, dieses Skript kennt auch hier keine
    App-Namen. Leerer String, falls keine App eine Beschreibung mitbringt
    (z. B. noch komplett frische Portal-Installation ohne registrierte App)."""
    parts = []
    for app in load_apps():
        beschreibung = app.get("beschreibung")
        if not beschreibung:
            continue
        parts.append(
            '<div class="msg" style="margin-bottom:.8rem;">'
            f'<p><strong>{app.get("emoji", "")} {html.escape(app["label"])}</strong></p>'
            f'<p style="margin-top:.3rem;">{html.escape(beschreibung)}</p>'
            '</div>'
        )
    return "".join(parts)


def render_hilfe():
    return PAGE_HILFE.format(header=render_header(), app_beschreibungen=render_app_beschreibungen())


def _landing_title():
    emoji, text = _apps_heading()
    return f"{emoji} {text}" if emoji else text


def _vpn_image_app_id():
    """Die VPN/Fritzbox-Anleitung ist app-unabhaengig (jede App profitiert
    gleich davon) - Screenshots liegen deshalb unter dem reservierten
    Pseudo-App-Ordner '_shared', nicht unter einer bestimmten App-ID."""
    return "_shared"


# --------------------------------------------------------------------------
# WLAN (komplett app-unabhaengig, unveraendert aus den Vorlagen uebernommen)
# --------------------------------------------------------------------------

def scan_networks():
    try:
        out = subprocess.run(
            ["nmcli", "-t", "-f", "SSID,SIGNAL", "device", "wifi", "list", "--rescan", "yes"],
            capture_output=True, text=True, timeout=15,
        ).stdout
    except (subprocess.TimeoutExpired, OSError):
        return []
    seen, nets = set(), []
    for line in out.splitlines():
        if not line or ":" not in line:
            continue
        ssid, _, signal = line.rpartition(":")
        ssid = ssid.strip()
        if not ssid or ssid in seen:
            continue
        seen.add(ssid)
        nets.append((ssid, signal))
    nets.sort(key=lambda t: int(t[1] or 0), reverse=True)
    return nets


def current_wifi_connection():
    """(ssid, connected) fuer wlan0 - ssid ist None wenn nicht verbunden."""
    try:
        out = subprocess.run(
            ["nmcli", "-t", "-f", "DEVICE,STATE,CONNECTION", "device", "status"],
            capture_output=True, text=True, timeout=10,
        ).stdout
    except (subprocess.TimeoutExpired, OSError):
        return None, False
    for line in out.splitlines():
        parts = line.split(":")
        if len(parts) >= 3 and parts[0] == "wlan0":
            connected = parts[1] == "connected"
            ssid = parts[2] if connected and parts[2] != "--" else None
            return ssid, connected
    return None, False


def get_ip(iface):
    try:
        out = subprocess.run(
            ["nmcli", "-g", "IP4.ADDRESS", "device", "show", iface],
            capture_output=True, text=True, timeout=5,
        ).stdout.strip()
    except (subprocess.TimeoutExpired, OSError):
        return None
    return out.split("/")[0] if out else None


def all_ips():
    """Alle IPv4-Adressen ueber 'ip' ermitteln - fuer den (seltenen) Fall
    eines Nicht-Pi-Systems, auf dem nmcli das Interface nicht verwaltet."""
    try:
        out = subprocess.run(
            ["ip", "-4", "-o", "addr", "show"],
            capture_output=True, text=True, timeout=5,
        ).stdout
    except (subprocess.TimeoutExpired, OSError):
        return []
    result = []
    for line in out.splitlines():
        parts = line.split()
        if len(parts) < 4 or parts[1] == "lo":
            continue
        result.append((parts[1], parts[3].split("/")[0]))
    return result


def status_banner():
    ssid, connected = current_wifi_connection()
    if connected:
        # html.escape: Der WLAN-Name kommt von aussen (jeder Nachbar kann ein
        # Netz z. B. "<script src=…>" nennen) und darf nie als HTML wirken.
        return f'<div class="msg ok">📶 Aktuell verbunden mit <strong>{html.escape(ssid)}</strong></div>'
    return '<div class="msg err">📡 Kein WLAN verbunden</div>'


def previously_active_connection():
    """Name des aktuell aktiven Verbindungsprofils auf wlan0 (oder None)."""
    try:
        out = subprocess.run(
            ["nmcli", "-t", "-f", "NAME,DEVICE", "connection", "show", "--active"],
            capture_output=True, text=True, timeout=10,
        ).stdout
    except (subprocess.TimeoutExpired, OSError):
        return None
    for line in out.splitlines():
        name, _, device = line.partition(":")
        if device == "wlan0":
            return name
    return None


def connect_wifi(ssid, password):
    previous = previously_active_connection()
    if previous == ssid:
        # Bug (2026-08-10): war hier vorher nur "previous = None" (kein
        # Rueckfall-Netz noetig) - das eigentliche "nmcli connection delete"
        # weiter unten lief aber TROTZDEM, und loeschte damit das GERADE
        # AKTIVE Verbindungsprofil. Das trennt die bestehende Verbindung
        # sofort, noch bevor "nmcli device wifi connect" ueberhaupt versucht
        # wird - schlaegt dieser Versuch dann fehl (z.B. weil das Formular
        # kein Passwort mitschickt, man ist ja "schon verbunden" und tippt es
        # nicht erneut ein), gibt es wegen des genullten "previous" auch
        # keinen Rueckfall mehr. Ergebnis: aus dem WLAN geflogen, nur noch per
        # Kabel wieder erreichbar. Fix: bei bereits aktiver Verbindung zum
        # SELBEN Netz gar nichts tun - insbesondere NICHT das Profil loeschen.
        return True, f"Bereits mit '{ssid}' verbunden."

    subprocess.run(["nmcli", "connection", "delete", ssid], capture_output=True, text=True)

    cmd = ["nmcli", "device", "wifi", "connect", ssid, "ifname", "wlan0"]
    if password:
        cmd += ["password", password]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=45)
        ok = result.returncode == 0
        detail = (result.stderr or result.stdout).strip()
    except subprocess.TimeoutExpired:
        ok, detail = False, "Zeitüberschreitung beim Verbinden"

    if not ok and previous:
        rollback = subprocess.run(
            ["nmcli", "connection", "up", previous],
            capture_output=True, text=True, timeout=30,
        )
        if rollback.returncode == 0:
            detail += f" (alte Verbindung '{previous}' wiederhergestellt)"
        else:
            detail += f" (Wiederherstellen von '{previous}' ebenfalls fehlgeschlagen!)"

    return ok, detail


def save_wifi_profile(ssid, password):
    """Legt ein WLAN-Profil an, OHNE sich zu verbinden - fuer den Fall, dass
    die Box fuer ein Netz vorbereitet wird, das gerade nicht in Reichweite ist.
    Hintergrund: "nmcli device wifi connect" legt bei nicht gefundenem Netz gar
    kein Profil an und loescht es bei fehlgeschlagener Aktivierung wieder.
    Mit autoconnect verbindet NetworkManager sich spaeter von selbst, sobald
    das Netz auftaucht und wlan0 frei ist (eine bestehende Verbindung wird
    dabei nicht verdraengt). Erst NACH dem Rueckfall auf die alte Verbindung
    aufrufen, sonst konkurriert das neue Profil darum.
    Rueckgabe (ok, fehlertext)."""
    if password and not (8 <= len(password) <= 63
                         or (len(password) == 64 and re.fullmatch(r"[0-9a-fA-F]{64}", password))):
        return False, "WLAN-Passwörter (WPA) müssen 8 bis 63 Zeichen lang sein."
    # Ein evtl. halb angelegtes Profil gleichen Namens vorher entfernen.
    subprocess.run(["nmcli", "connection", "delete", ssid], capture_output=True, text=True)
    cmd = ["nmcli", "connection", "add", "type", "wifi", "con-name", ssid,
           "ifname", "wlan0", "ssid", ssid, "connection.autoconnect", "yes"]
    if password:
        cmd += ["wifi-sec.key-mgmt", "wpa-psk", "wifi-sec.psk", password]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
    except subprocess.TimeoutExpired:
        return False, "Zeitüberschreitung beim Speichern"
    return result.returncode == 0, (result.stderr or result.stdout).strip()


def _nmcli_unescape(feld):
    """nmcli -t maskiert ':' und '\\' in Feldern mit Backslash."""
    return re.sub(r"\\(.)", r"\1", feld)


def saved_wifi_profiles():
    """Liste (uuid, name, aktiv) aller gespeicherten WLAN-Profile."""
    try:
        alle = subprocess.run(
            ["nmcli", "-t", "-f", "UUID,TYPE,NAME", "connection", "show"],
            capture_output=True, text=True, timeout=10,
        ).stdout
        aktiv = subprocess.run(
            ["nmcli", "-t", "-f", "UUID", "connection", "show", "--active"],
            capture_output=True, text=True, timeout=10,
        ).stdout.split()
    except (subprocess.TimeoutExpired, OSError):
        return []
    profile = []
    for line in alle.splitlines():
        # UUID und TYPE enthalten nie ':' - der Rest ist der (maskierte) Name.
        parts = line.split(":", 2)
        if len(parts) == 3 and parts[1] == "802-11-wireless":
            profile.append((parts[0], _nmcli_unescape(parts[2]), parts[0] in aktiv))
    profile.sort(key=lambda p: p[1].lower())
    return profile


def delete_wifi_profile(uuid):
    """Loescht ein gespeichertes WLAN-Profil - nie das gerade aktive."""
    if not re.fullmatch(r"[0-9a-fA-F-]{36}", uuid or ""):
        return False, "Ungültige Profil-ID."
    for p_uuid, name, aktiv in saved_wifi_profiles():
        if p_uuid == uuid:
            if aktiv:
                return False, f"„{name}“ ist gerade verbunden und kann nicht gelöscht werden."
            r = subprocess.run(["nmcli", "connection", "delete", "uuid", uuid],
                               capture_output=True, text=True, timeout=15)
            return r.returncode == 0, name if r.returncode == 0 else (r.stderr or r.stdout).strip()
    return False, "Profil nicht gefunden."


def render_saved_profiles():
    profile = saved_wifi_profiles()
    if not profile:
        return ""
    zeilen = []
    for uuid, name, aktiv in profile:
        if aktiv:
            knopf = '<span class="pill pill-ok">verbunden</span>'
        else:
            knopf = (f'<form method="post" action="/wifi/delete" style="margin:0" '
                     f'onsubmit="return confirm(\'Gespeichertes WLAN wirklich löschen?\')">'
                     f'<input type="hidden" name="uuid" value="{html.escape(uuid)}">'
                     f'<button type="submit" class="btn-danger btn-small" title="Löschen">🗑</button></form>')
        zeilen.append(f'<div style="display:flex; align-items:center; justify-content:space-between; '
                      f'gap:.5rem; padding:.4rem 0; border-bottom:1px solid var(--muted);">'
                      f'<span>{html.escape(name)}</span>{knopf}</div>')
    return ('<h2>💾 Gespeicherte WLANs</h2>'
            '<p class="muted small">Die Box verbindet sich automatisch mit einem dieser Netze, '
            'sobald es in Reichweite ist.</p>' + "".join(zeilen))


def disconnect_wifi():
    name = previously_active_connection()
    if name:
        subprocess.run(["nmcli", "connection", "modify", name, "autoconnect", "no"],
                        capture_output=True, text=True)
    result = subprocess.run(["nmcli", "device", "disconnect", "wlan0"],
                             capture_output=True, text=True, timeout=15)
    return result.returncode == 0, (result.stderr or result.stdout).strip()


def render_form(request_host=None, message=""):
    _, connected = current_wifi_connection()
    return PAGE_FORM.format(
        header=render_header(),
        status=status_banner(),
        message=message,
        disconnect_form=DISCONNECT_FORM if connected else "",
        saved_profiles=render_saved_profiles(),
    )


# --------------------------------------------------------------------------
# Backup (geteilte Infrastruktur je App-Prefix, USB-Stick global)
# --------------------------------------------------------------------------

def backup_name_re(prefix):
    return re.compile(rf"^{re.escape(prefix)}-[0-9-]+\.tar\.gz$")


def list_backups(directory, prefix):
    name_re = backup_name_re(prefix)
    try:
        names = [f for f in os.listdir(directory) if name_re.match(f)]
    except OSError:
        return []
    names.sort(reverse=True)
    backups = []
    for name in names:
        path = os.path.join(directory, name)
        try:
            st = os.stat(path)
            size_mb = f"{st.st_size / (1024 * 1024):.1f}"
            mtime = time.strftime("%Y-%m-%d %H:%M", time.localtime(st.st_mtime))
        except OSError:
            size_mb, mtime = "?", "?"
        backups.append({"name": name, "size_mb": size_mb, "mtime": mtime})
    return backups


def create_backup_now(app):
    try:
        result = subprocess.run(["bash", app["backup"]["script"]], capture_output=True, text=True, timeout=180)
    except (subprocess.TimeoutExpired, OSError) as e:
        return False, str(e)
    return result.returncode == 0, (result.stderr or result.stdout).strip()


def _falsches_archiv_meldung(app, members, label):
    """Fehlertext, wenn im Archiv der Daten-Ordner der App fehlt - mit dem,
    was tatsaechlich drin ist, und (falls erkennbar) zu welcher anderen App
    es gehoert. Anlass 2026-10-11: HonigBox-Backup versehentlich bei der
    Imker-App hochgeladen, die Meldung "'imkerei/data' nicht im Archiv
    gefunden" verriet nicht, was stattdessen ankam."""
    oben = sorted({m.name.split("/", 1)[0] for m in members if m.name.strip("/")})
    inhalt = ", ".join(f"{n}/" for n in oben[:5]) if oben else "nichts"
    if len(oben) > 5:
        inhalt += f" und {len(oben) - 5} weitere"
    passt_zu = [a["label"] for a in load_apps() if a["id"] != app["id"]
                and a["backup"]["restore_data_prefix"].split("/", 1)[0] in oben]
    text = (f"„{label}“ ist kein Backup von {app['label']}: der Ordner "
            f"'{app['backup']['restore_data_prefix']}' fehlt, enthalten ist {inhalt}.")
    if passt_zu:
        text += f" Das ist vermutlich ein Backup von {passt_zu[0]}."
    return text + f" {app['label']} wurde nicht verändert."


def _restore_from_tar(app, tar, label):
    """Ersetzt genau den in app['backup']['restore_target_dir'] konfigurierten
    Ordner durch den Inhalt des geoeffneten tar-Archivs (App-Code bleibt
    unangetastet), stoppt/startet dabei die konfigurierten Dienste und setzt
    danach entweder einen Besitzer (restore_owner) oder einen Modus
    (restore_chmod) - je nachdem, was die App in ihrem Deskriptor angibt.

    filter="data" bei extractall() ist sicherheitskritisch: ohne das wuerde
    ein Tar-Mitglied mit z.B. "<prefix>/../../../etc/cron.d/x" den Praefix-
    Check bestehen (reiner String-Vergleich) und trotzdem ausserhalb von
    tmpdir landen - dieser Endpunkt nimmt beliebige hochgeladene .tar.gz
    ohne Login an, das laeuft als root."""
    backup_cfg = app["backup"]
    prefix = backup_cfg["restore_data_prefix"]
    target_dir = backup_cfg["restore_target_dir"]
    stop_services = backup_cfg.get("restore_stop_services", [])
    start_services = backup_cfg.get("restore_start_services", [])
    pre_hook = backup_cfg.get("pre_restore_hook")
    post_hook = backup_cfg.get("post_restore_hook")

    def _restart_services():
        markiere_auto_neustart(start_services)
        for svc in start_services:
            subprocess.run(["systemctl", "start", svc], capture_output=True, text=True)

    def _run_hook(hook_cmd):
        # Generischer Erweiterungspunkt fuer Apps, die vor/nach dem Restore
        # noch etwas Eigenes erledigen muessen - z.B. HonigBox: falls
        # restore_target_dir einen aktiven tmpfs-Mount (RAM-Disk) enthaelt,
        # wuerde das rmtree() weiter unten versehentlich dessen Inhalt
        # loeschen UND den Mount hinterher verwaist zuruecklassen. Der Hook
        # schaltet dafuer vorher auf Platte um und danach wieder zurueck.
        # hook_cmd ist ein simpler, von der App selbst vorgegebener Text
        # (kein Nutzereingabe-Pfad) - shlex.split() reicht daher aus.
        if not hook_cmd:
            return
        try:
            subprocess.run(shlex.split(hook_cmd), capture_output=True, text=True, timeout=120)
        except (OSError, subprocess.TimeoutExpired, ValueError):
            pass  # Hook-Fehler duerfen den eigentlichen Restore nicht verhindern

    # Erst pruefen, dann Dienste anhalten: bei einer falschen Datei bleibt
    # die App einfach weiterlaufen (bis v1.8.25 Stopp + Neustart umsonst).
    alle = tar.getmembers()
    members = [m for m in alle if m.name == prefix or m.name.startswith(prefix + "/")]
    if not members:
        return False, _falsches_archiv_meldung(app, alle, label)

    for svc in stop_services:
        subprocess.run(["systemctl", "stop", svc], capture_output=True, text=True)
    _run_hook(pre_hook)
    try:
        with tempfile.TemporaryDirectory() as tmpdir:
            tar.extractall(path=tmpdir, members=members, filter="data")
            extracted_dir = os.path.join(tmpdir, prefix)
            # Vorherigen Ordner erst zur Seite umbenennen statt sofort zu
            # loeschen (rename ist atomar, gleiches Dateisystem) - schlaegt
            # der anschliessende move() fehl (z.B. ENOSPC bei einem
            # Cross-Filesystem-Fallback auf Kopieren), sind die alten Daten
            # noch da und werden zurueckgeholt, statt komplett verloren zu
            # gehen.
            aside_dir = None
            if os.path.isdir(target_dir):
                aside_dir = target_dir.rstrip("/") + ".vor-wiederherstellung"
                shutil.rmtree(aside_dir, ignore_errors=True)
                os.rename(target_dir, aside_dir)
            try:
                shutil.move(extracted_dir, target_dir)
            except OSError:
                if aside_dir is not None:
                    shutil.rmtree(target_dir, ignore_errors=True)
                    os.rename(aside_dir, target_dir)
                raise
            if aside_dir is not None:
                shutil.rmtree(aside_dir, ignore_errors=True)
        if backup_cfg.get("restore_chmod"):
            subprocess.run(["chmod", "-R", backup_cfg["restore_chmod"], target_dir],
                            capture_output=True, text=True)
        elif backup_cfg.get("restore_owner"):
            subprocess.run(["chown", "-R", backup_cfg["restore_owner"], target_dir],
                            capture_output=True, text=True)
    except (OSError, tarfile.TarError) as e:
        _run_hook(post_hook)
        _restart_services()
        return False, f"Fehler bei der Wiederherstellung: {e}"
    _run_hook(post_hook)
    _restart_services()
    restored_label = backup_cfg.get("restored_label", "Daten")
    return True, f"{restored_label} aus '{label}' wiederhergestellt – {app['label']} läuft wieder."


def restore_backup(app, location, filename):
    prefix = app["backup"]["prefix"]
    if not filename or not backup_name_re(prefix).match(filename):
        return False, "Ungültiger Dateiname."
    directory = USB_MOUNT if location == "usb" else BACKUP_DIR
    path = os.path.join(directory, filename)
    if not os.path.isfile(path):
        return False, "Backup nicht gefunden."
    try:
        with tarfile.open(path, "r:gz") as tar:
            return _restore_from_tar(app, tar, filename)
    except (tarfile.TarError, OSError) as e:
        return False, f"Fehler beim Lesen des Archivs: {e}"


def restore_backup_from_file(app, pfad, filename):
    # "r:*" statt "r:gz": Safari/Dateien-App auf dem iPhone entpacken einen
    # .tar.gz-Download gern selbst zu .tar - das soll trotzdem gehen.
    try:
        with tarfile.open(pfad, mode="r:*") as tar:
            return _restore_from_tar(app, tar, filename or "der hochgeladenen Datei")
    except tarfile.ReadError:
        return False, "Die ausgewählte Datei ist kein Backup-Archiv (.tar.gz oder .tar)."
    except (tarfile.TarError, OSError, EOFError) as e:
        return False, f"Fehler beim Lesen der hochgeladenen Datei: {e}"


# Hochgeladene Backups landen auf der Platte statt im RAM: frueher lag die
# Datei per rfile.read() + split()/Slicing bis zu viermal im Speicher - ein
# Imker-App-Backup mit Fotos (mehrere 100 MB) liess auf einem Pi den
# OOM-Killer zuschlagen. /var/tmp statt /tmp: /tmp ist unter Debian 13 RAM.
UPLOAD_TMP_DIR = "/var/tmp"


def upload_in_datei_lesen(rfile, laenge, ziel):
    rest = laenge
    while rest > 0:
        block = rfile.read(min(rest, 1024 * 1024))
        if not block:
            break
        ziel.write(block)
        rest -= len(block)
    ziel.flush()


def parse_multipart_datei(quelle, content_type, ziel):
    """multipart/form-data-Parser fuer genau EIN Datei-Feld, arbeitet per
    mmap auf der hochgeladenen Datei 'quelle' und schreibt den Dateiinhalt
    blockweise nach 'ziel' (Pfad). Gibt den Dateinamen zurueck oder None."""
    m = re.search(r'boundary="?([^";]+)"?', content_type)
    if not m or os.path.getsize(quelle) == 0:
        return None
    boundary = ("--" + m.group(1)).encode()
    with open(quelle, "rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as mm:
        pos = mm.find(boundary)
        while pos != -1:
            naechste = mm.find(boundary, pos + len(boundary))
            if naechste == -1:
                break
            teil_start = pos + len(boundary)
            header_ende = mm.find(b"\r\n\r\n", teil_start, naechste)
            if header_ende != -1:
                headers = mm[teil_start:header_ende].decode("utf-8", "replace")
                fm = re.search(r'filename="([^"]*)"', headers)
                if "Content-Disposition" in headers and fm and fm.group(1):
                    start, ende = header_ende + 4, naechste
                    if mm[ende - 2:ende] == b"\r\n":
                        ende -= 2
                    if ende <= start:
                        return None
                    with open(ziel, "wb") as out:
                        for i in range(start, ende, 1024 * 1024):
                            out.write(mm[i:min(i + 1024 * 1024, ende)])
                    return fm.group(1)
            pos = naechste
    return None


def get_max_backups():
    try:
        with open(BACKUP_CONFIG_PATH) as f:
            content = f.read()
        m = re.search(r"^MAX_BACKUPS=(\d+)", content, re.MULTILINE)
        if m:
            return int(m.group(1))
    except OSError:
        pass
    return DEFAULT_MAX_BACKUPS


def set_backup_settings(max_backups_raw):
    try:
        max_backups = int(max_backups_raw)
    except (TypeError, ValueError):
        return False, "Ungültige Anzahl."
    if not (MIN_MAX_BACKUPS <= max_backups <= 200):
        return False, f"Anzahl muss zwischen {MIN_MAX_BACKUPS} und 200 liegen."
    try:
        os.makedirs(os.path.dirname(BACKUP_CONFIG_PATH), exist_ok=True)
        with open(BACKUP_CONFIG_PATH, "w") as f:
            f.write(f"MAX_BACKUPS={max_backups}\n")
    except OSError as e:
        return False, str(e)
    return True, f"Aufbewahrung gespeichert (max. {max_backups} Backups je Ort, Vater-Sohn-Rotation)."


def get_root_disk():
    """Name (z. B. 'mmcblk0') der Festplatte, von der das System bootet."""
    try:
        src = subprocess.run(["findmnt", "-n", "-o", "SOURCE", "/"],
                              capture_output=True, text=True, timeout=5).stdout.strip()
        pkname = subprocess.run(["lsblk", "-no", "PKNAME", src],
                                 capture_output=True, text=True, timeout=5).stdout.strip()
        return pkname or re.sub(r"p?\d+$", "", src.replace("/dev/", ""))
    except (subprocess.TimeoutExpired, OSError):
        return None


def list_usb_disks():
    """Per USB angeschlossene Festplatten, OHNE die System-Platte - reine
    Sicherheitsmassnahme, damit diese niemals formatierbar angeboten wird.
    Faellt bewusst geschlossen aus: kann get_root_disk() die System-Platte
    nicht sicher bestimmen (z.B. weil findmnt/lsblk gerade haengen oder
    unerwartet leer antworten), wird lieber GAR KEIN USB-Stick angeboten,
    statt die laufende System-Platte faelschlich als formatierbar zu
    listen (z.B. bei einem von USB-SSD bootenden Pi 4/5)."""
    root_disk = get_root_disk()
    if not root_disk:
        return []
    try:
        out = subprocess.run(
            ["lsblk", "-J", "-o", "NAME,TRAN,SIZE,FSTYPE,LABEL,MOUNTPOINT,TYPE"],
            capture_output=True, text=True, timeout=10,
        ).stdout
        data = json.loads(out)
    except (subprocess.TimeoutExpired, OSError, json.JSONDecodeError):
        return []
    disks = []
    for dev in data.get("blockdevices", []):
        if dev.get("type") != "disk" or dev.get("tran") != "usb":
            continue
        if dev.get("name") == root_disk:
            continue
        mountpoints = [dev.get("mountpoint")] + [c.get("mountpoint") for c in dev.get("children", []) or []]
        labels = [dev.get("label")] + [c.get("label") for c in dev.get("children", []) or []]
        disks.append({
            "name": dev["name"],
            "size": dev.get("size") or "?",
            "fstype": dev.get("fstype") or "unformatiert",
            "is_target": USB_MOUNT in mountpoints,
            "is_known_backup_stick": "BACKUP" in [l for l in labels if l],
        })
    return disks


def _register_fstab_and_mount(device):
    """Traegt das Dateisystem von `device` (per UUID) in /etc/fstab fuer
    USB_MOUNT ein und haengt es ein."""
    try:
        uuid = subprocess.run(["blkid", "-s", "UUID", "-o", "value", device],
                              capture_output=True, text=True, timeout=10).stdout.strip()
    except (subprocess.TimeoutExpired, OSError) as e:
        return False, f"UUID konnte nicht ermittelt werden: {e}"
    if not uuid:
        return False, "UUID des Dateisystems konnte nicht ermittelt werden."

    try:
        os.makedirs(USB_MOUNT, exist_ok=True)
    except OSError as e:
        return False, f"{USB_MOUNT} konnte nicht angelegt werden: {e}"
    try:
        try:
            with open("/etc/fstab") as f:
                lines = [l for l in f if USB_MOUNT not in l]
        except FileNotFoundError:
            lines = []
        lines.append(f"UUID={uuid} {USB_MOUNT} ext4 defaults,nofail,x-systemd.device-timeout=5 0 2\n")
        with open("/etc/fstab", "w") as f:
            f.writelines(lines)
    except OSError as e:
        return False, f"/etc/fstab konnte nicht aktualisiert werden: {e}"

    subprocess.run(["systemctl", "daemon-reload"], capture_output=True, text=True)
    mount_result = subprocess.run(["mount", USB_MOUNT], capture_output=True, text=True, timeout=30)
    if mount_result.returncode != 0:
        return False, f"Einhängen fehlgeschlagen: {(mount_result.stderr or mount_result.stdout).strip()}"
    return True, None


def format_and_setup_usb(device_name):
    if not re.match(r"^[a-z][a-z0-9]*$", device_name or ""):
        return False, "Ungültiger Gerätename."
    root_disk = get_root_disk()
    if device_name == root_disk:
        return False, "Sicherheitsstopp: das ist die System-Festplatte - wird nicht formatiert."
    if device_name not in {d["name"] for d in list_usb_disks()}:
        return False, "Gerät ist kein erkannter USB-Stick."
    device = f"/dev/{device_name}"

    subprocess.run(["umount", USB_MOUNT], capture_output=True, text=True)
    subprocess.run(["umount", device], capture_output=True, text=True)
    for i in range(1, 5):
        subprocess.run(["umount", f"{device}{i}"], capture_output=True, text=True)

    result = subprocess.run(["mkfs.ext4", "-F", "-L", "BACKUP", device],
                             capture_output=True, text=True, timeout=300)
    if result.returncode != 0:
        return False, f"Formatieren fehlgeschlagen: {(result.stderr or result.stdout).strip()}"

    ok, err = _register_fstab_and_mount(device)
    if not ok:
        return False, f"Formatiert, aber {err}"
    return True, f"USB-Stick formatiert und als zusätzliches Backup-Ziel eingerichtet ({USB_MOUNT})."


def mount_existing_usb(device_name):
    """Bindet einen USB-Stick ein, der bereits frueher als Backup-Ziel
    formatiert wurde - OHNE ihn neu zu formatieren."""
    if not re.match(r"^[a-z][a-z0-9]*$", device_name or ""):
        return False, "Ungültiger Gerätename."
    root_disk = get_root_disk()
    if device_name == root_disk:
        return False, "Sicherheitsstopp: das ist die System-Festplatte."
    if device_name not in {d["name"] for d in list_usb_disks()}:
        return False, "Gerät ist kein erkannter USB-Stick."
    device = f"/dev/{device_name}"

    ok, err = _register_fstab_and_mount(device)
    if not ok:
        return False, err
    return True, f"Vorhandener USB-Stick eingebunden ({USB_MOUNT}) – bestehende Backups sind erhalten."


def eject_usb():
    result = subprocess.run(["umount", USB_MOUNT], capture_output=True, text=True, timeout=15)
    return result.returncode == 0, (result.stderr or result.stdout).strip()


def try_remount_usb():
    """Bestversuch: haengt einen bereits eingerichteten USB-Stick automatisch
    wieder ein, falls er zwischenzeitlich ab- und wieder angesteckt wurde."""
    if os.path.ismount(USB_MOUNT):
        return
    subprocess.run(["mount", USB_MOUNT], capture_output=True, text=True, timeout=15)


def _run_format_in_background(device_name):
    # Sicherheitsnetz: irgendeine unerwartete Ausnahme hier wuerde den
    # Hintergrund-Thread stillschweigend beenden, OHNE FORMAT_STATE auf
    # done=True zu setzen - das "Formatiere..."-Overlay im Browser wuerde
    # dann fuer immer weiterpollen, ohne jemals ein Ergebnis zu zeigen.
    try:
        ok, detail = format_and_setup_usb(device_name)
    except Exception as e:
        ok, detail = False, f"Unerwarteter Fehler: {e}"
    FORMAT_STATE.update(done=True, ok=ok, detail=detail)


def disk_usage(path):
    try:
        usage = shutil.disk_usage(path)
        free_gb = usage.free / (1024 ** 3)
        total_gb = usage.total / (1024 ** 3)
        return f"{free_gb:.1f} GB frei von {total_gb:.1f} GB"
    except OSError:
        return "?"


def _usb_section_html():
    usb_mounted = os.path.ismount(USB_MOUNT)
    usb_disks = list_usb_disks()
    parts = []
    if usb_mounted:
        # Eine Zeile statt Kasten + grossem Knopf (Uebersicht passt so aufs Handy)
        parts.append(
            '<div class="msg ok bk-usb">'
            f'<span>💾 USB-Stick: {disk_usage(USB_MOUNT)}</span>'
            '<form method="post" action="/backup/usb/eject" '
            'onsubmit="return confirm(\'USB-Stick sicher aushängen? Danach kann er entfernt werden.\');">'
            '<button type="submit" class="btn-small btn-quiet">⏏ Auswerfen</button></form></div>'
        )
    elif usb_disks:
        for d in usb_disks:
            if d.get("is_known_backup_stick"):
                parts.append(f"""
<div class="msg ok">
  Bekannter Backup-Stick gefunden: <strong>/dev/{d['name']}</strong> ({d['size']}) –
  aktuell nicht eingebunden (z. B. nach einer Neuinstallation dieses Pi).
  Vorhandene Backups bleiben beim Einbinden erhalten.
  <form method="post" action="/backup/usb/mount">
    <input type="hidden" name="device" value="{d['name']}">
    <button type="submit">📌 Vorhandenen Stick einbinden</button>
  </form>
</div>""")
                continue
            warn = (f"USB-Stick /dev/{d['name']} ({d['size']}, {d['fstype']}) wirklich formatieren? "
                    f"ALLE Daten darauf gehen unwiderruflich verloren!")
            parts.append(f"""
<div class="msg err">
  USB-Stick gefunden: <strong>/dev/{d['name']}</strong> ({d['size']}, {d['fstype']}) –
  noch nicht als Backup-Ziel eingerichtet.
  <form onsubmit="return startFormat(this, '{warn}')">
    <input type="hidden" name="device" value="{d['name']}">
    <button type="submit" class="btn-danger">⚙ Formatieren &amp; als Backup-Ziel einrichten</button>
  </form>
</div>""")
    elif IS_PI:
        parts.append(
            '<div class="msg err">⚠️ <strong>Kein USB-Stick angeschlossen.</strong> '
            'Backups liegen nur auf der SD-Karte – bei einem Ausfall der SD-Karte sind dann '
            '<strong>alle</strong> Daten unwiderruflich verloren. Einen Stick anschließen und '
            'diese Seite neu laden, um ihn einzurichten.</div>'
        )
    else:
        parts.append('<p class="muted small">💾 Kein USB-Stick angeschlossen – optional, nicht erforderlich.</p>')
    return "".join(parts)


def _backup_eintraege(app):
    """Alle Backups einer App, neueste zuerst. Liegt dasselbe Backup lokal UND
    auf dem USB-Stick, ist das EIN Eintrag mit beiden Orten (vorher stand es
    doppelt in der Auswahlliste). Aktionen nutzen den ersten Ort (lokal)."""
    try_remount_usb()
    prefix = app["backup"]["prefix"]
    quellen = [("local", LOCAL_BACKUP_LABEL, BACKUP_DIR)]
    if os.path.ismount(USB_MOUNT):
        quellen.append(("usb", "USB", USB_MOUNT))
    eintraege = {}
    for loc, label, directory in quellen:
        for b in list_backups(directory, prefix):
            e = eintraege.setdefault(b["name"], dict(b, orte=[], loc=loc))
            e["orte"].append(label)
    return sorted(eintraege.values(), key=lambda e: e["name"], reverse=True)


def _backup_zeit(mtime):
    """'2026-10-11 14:55' -> 'heute 14:55' / 'gestern 03:30' / '05.10.2026 03:30'."""
    try:
        t = datetime.strptime(mtime, "%Y-%m-%d %H:%M")
    except (TypeError, ValueError):
        return mtime or "?"
    tage = (datetime.now().date() - t.date()).days
    tag = {0: "heute", 1: "gestern"}.get(tage, t.strftime("%d.%m.%Y"))
    return f"{tag} {t.strftime('%H:%M')}"


def _backup_groesse(size_mb):
    return f"{size_mb} MB".replace(".", ",")


def render_backup_overview(message="", skip_remount=False):
    if not skip_remount:
        try_remount_usb()
    apps = load_apps()

    if not apps:
        app_sections = ('<p class="muted">Noch keine Anwendung installiert – '
                        '<a href="/">auf der Startseite installieren</a>.</p>')
        all_backup_button = ""
    else:
        sections = []
        for app in apps:
            eintraege = _backup_eintraege(app)
            if eintraege:
                e0 = eintraege[0]
                status = (f'Letztes: {_backup_zeit(e0["mtime"])} · {" + ".join(e0["orte"])} · '
                          f'{len(eintraege)} Backup{"s" if len(eintraege) != 1 else ""}')
            else:
                status = "Noch kein Backup"
            sections.append(f"""
<div class="msg app-section">
<h2>{app['emoji']} {html.escape(app['label'])}</h2>
<p class="muted small" style="margin:.3rem 0 0;">{status}</p>
<div class="btn-row bk-btns">
  <form method="post" action="/backup/create/{app['id']}" data-busy="{html.escape(app['label'], quote=True)} wird gesichert …"><button type="submit" class="btn-small">📦 Sichern</button></form>
  <a class="btn btn-small btn-quiet" href="/backup/app/{app['id']}">🗂 Laden / Einspielen</a>
</div>
</div>""")
        app_sections = "".join(sections)
        if len(apps) > 1:
            all_backup_button = """
<form method="post" action="/backup/create-all" data-busy="Alle Apps werden gesichert …">
  <button type="submit" style="margin:0 0 1rem;">📦 Alle jetzt sichern</button>
</form>"""
        else:
            all_backup_button = ""

    return PAGE_BACKUP.format(
        header=render_header(),
        message=message,
        app_sections=app_sections,
        all_backup_button=all_backup_button,
        usb_section=_usb_section_html(),
        max_backups=get_max_backups(),
        busy_modal=BUSY_MODAL,
    )


# So viele Backups stehen offen in der Liste, der Rest unter "Aeltere Backups".
BACKUP_LISTE_SICHTBAR = 8


def _backup_liste_html(app):
    eintraege = _backup_eintraege(app)
    if not eintraege:
        return '<p class="muted">Noch keine Backups vorhanden.</p>'
    zeilen = []
    label_attr = html.escape(app["label"], quote=True)
    for e in eintraege:
        name = html.escape(e["name"])
        key = html.escape(f'{e["loc"]}|{e["name"]}', quote=True)
        name_js = html.escape(json.dumps(f'{_backup_zeit(e["mtime"])} ({e["name"]})'), quote=True)
        zeilen.append(
            '<div class="bk-row">'
            f'<div class="bk-info"><strong>{_backup_zeit(e["mtime"])}</strong>'
            f'<span class="muted small">{_backup_groesse(e["size_mb"])} · {" + ".join(e["orte"])}</span></div>'
            f'<a class="btn btn-small btn-quiet bk-act" href="/backup/download/{app["id"]}/{e["loc"]}/{name}" '
            f'title="{name} herunterladen">⬇ Laden</a>'
            f'<form method="post" action="/backup/restore/{app["id"]}" onsubmit="return confirmRestore({name_js})" '
            f'data-busy="Backup wird eingespielt …" data-busy-text="{label_attr} wird kurz angehalten und neu gestartet.">'
            f'<input type="hidden" name="backup_key" value="{key}">'
            '<button type="submit" class="btn-small btn-quiet bk-act">♻ Einspielen</button></form>'
            '</div>'
        )
    sichtbar = "".join(zeilen[:BACKUP_LISTE_SICHTBAR])
    rest = zeilen[BACKUP_LISTE_SICHTBAR:]
    if rest:
        sichtbar += (f'<details class="more"><summary>Ältere Backups ({len(rest)})</summary>'
                     + "".join(rest) + '</details>')
    return f'<div class="bk-list">{sichtbar}</div>'


def render_app_backups_page(app, message=""):
    restored_label = app["backup"].get("restored_label", "Daten")
    return PAGE_APP_BACKUPS.format(
        header=render_header(),
        message=message,
        backup_list=_backup_liste_html(app),
        app_id=app["id"],
        app_emoji=app["emoji"],
        app_label=html.escape(app["label"]),
        restored_label=html.escape(restored_label),
        restored_label_js=json.dumps(restored_label),
        busy_modal=BUSY_MODAL,
    )


# --------------------------------------------------------------------------
# Update
# --------------------------------------------------------------------------

def _state_dir(app_id):
    return os.path.join(STATE_DIR, app_id)


def _update_check_state_path(app_id):
    return os.path.join(_state_dir(app_id), "update_check.json")


def _auto_update_config_path(app_id):
    return os.path.join(_state_dir(app_id), "update.conf")


def _install_sh_hash_path(app_id):
    return os.path.join(_state_dir(app_id), "install_sh.sha256")


def _read_installed_install_sh_hash(app_id):
    """Hash des install.sh-Standes, mit dem zuletzt ein VOLLSTAENDIGER Lauf
    (Erst-Installation oder "Komplett von GitHub aktualisieren") ausgefuehrt
    wurde. None, wenn das noch nie erfasst wurde (z. B. Installationen von
    vor dieser Funktion, oder eine App, die noch nie ueber diesen
    Mechanismus voll installiert wurde) - wird dann als "unbekannt, sicherheits-
    halber lieber empfehlen" behandelt, siehe render_update_card()."""
    try:
        with open(_install_sh_hash_path(app_id)) as f:
            return f.read().strip() or None
    except OSError:
        return None


def _write_installed_install_sh_hash(app_id, digest):
    try:
        path = _install_sh_hash_path(app_id)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(digest)
    except OSError:
        pass


def install_sh_changed(app, tag):
    """True, wenn install.sh im Release 'tag' vom zuletzt VOLLSTAENDIG
    ausgefuehrten Stand abweicht - auch, wenn es noch gar keinen
    Vergleichswert gibt (im Zweifel lieber einmal zu oft voll installieren,
    siehe render_update_card()). False, wenn gleich ODER install.sh nicht
    abrufbar war (kein Internet o.ae. - dann lieber nichts ausloesen)."""
    install_script_path = app.get("install_script_path", "setup/install.sh")
    raw_install_sh = _fetch_raw_file(app["update"]["github_repo"], tag, install_script_path)
    if raw_install_sh is None:
        return False
    return hashlib.sha256(raw_install_sh).hexdigest() != _read_installed_install_sh_hash(app["id"])


def install_sh_out_of_sync(app):
    """True, wenn die INSTALLIERTE Version ein anderes install.sh mitbringt als
    das, mit dem zuletzt vollstaendig installiert wurde - klassischer Fall:
    ein normales (file_map-)Update lief, install.sh aber nie (neue Pakete/
    Timer/Descriptor-Felder fehlen dann). Fehlender Vergleichswert zaehlt
    wie bei install_sh_changed() als "abweichend": Seit HonigBox v1.3.48/
    BeeTown v2.9.46 schreibt install.sh den Hash auch bei einem Lauf per
    SSH selbst - fehlt er, lief das Setup zuletzt mit einem aelteren
    install.sh (2026-10-10: so blieb eine per SSH installierte HonigBox
    ohne Hash unbemerkt auf dem Setup-Stand vom 6.10. - kein Systemcheck-
    Timer, alter Name). NIE True, wenn install.sh nicht abrufbar ist."""
    gespeichert = _read_installed_install_sh_hash(app["id"])
    version = app_version(app)
    if version == "?":
        return False
    raw = _fetch_raw_file(app["update"]["github_repo"], version,
                          app.get("install_script_path", "setup/install.sh"))
    if raw is None:
        return False
    return hashlib.sha256(raw).hexdigest() != gespeichert


def app_is_busy(app):
    """True, wenn die App per optionalem Descriptor-Feld 'busy_check' meldet,
    dass sie gerade arbeitet (z. B. HonigBox: Tuer offen). Fehlendes Feld,
    fehlende/kaputte Datei = nicht beschaeftigt."""
    check = app.get("busy_check")
    if not isinstance(check, dict):
        return False
    try:
        with open(check["json_file"]) as f:
            return bool(json.load(f).get(check["key"]))
    except (OSError, KeyError, TypeError, json.JSONDecodeError, AttributeError):
        return False


# Gestaffelte Verteilung automatischer Updates, siehe auto_update_due().
ROLLOUT_WINDOW_DAYS = 14
# Steht dieser Text (Gross-/Kleinschreibung egal) im Release-Text, gilt fuer
# dieses Release keine Wartefrist - fuer dringende Fixes.
URGENT_MARKER = "[urgent]"


def _machine_id():
    """Stabile, geraeteeigene Kennung - verlaesst das Geraet NIE, dient nur
    als Startwert fuer die Wartefrist. Fallback Hostname (z. B. Container
    ohne /etc/machine-id)."""
    try:
        with open("/etc/machine-id") as f:
            mid = f.read().strip()
        if mid:
            return mid
    except OSError:
        pass
    return socket.gethostname()


def rollout_delay_days(app_id, tag):
    """Wartefrist dieser Installation fuer GENAU dieses Release, 0..ROLLOUT_
    WINDOW_DAYS-1 Tage. Pro Release neu gewuerfelt (Tag geht in den Hash
    ein), damit nicht immer dieselben Installationen zuerst dran sind -
    aber deterministisch, also ohne gespeicherten Zustand und bei jedem
    Check gleich."""
    digest = hashlib.sha256(f"{_machine_id()}:{app_id}:{tag}".encode("utf-8")).hexdigest()
    return int(digest, 16) % ROLLOUT_WINDOW_DAYS


def _parse_github_time(value):
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()
    except (TypeError, ValueError):
        return None


def auto_update_due(app, current, releases):
    """Ab wann diese Installation ein neueres Release automatisch
    installieren darf: (Zeitpunkt als Unix-Zeit, dringend?) oder (None,
    False), wenn es nichts Neueres gibt. Die Frist zaehlt ab dem AELTESTEN
    noch nicht installierten Release, nicht ab dem neuesten - sonst koennte
    eine Installation mit langer Frist bei haeufigen Releases nie dran
    kommen, weil jedes neue Release die Uhr zuruecksetzt. Installiert wird
    dann trotzdem immer das neueste. Fehlt das Veroeffentlichungsdatum,
    wird nicht gewartet (lieber aktualisieren als ewig haengen)."""
    pending = [r for r in releases
               if not r.get("prerelease") and parse_version(r["tag"]) > parse_version(current)]
    if not pending:
        return None, False
    if any(URGENT_MARKER in (r.get("notes") or "").lower() for r in pending):
        return 0, True
    oldest = min(pending, key=lambda r: parse_version(r["tag"]))
    published = _parse_github_time(oldest.get("published_at"))
    if published is None:
        return 0, False
    return published + rollout_delay_days(app["id"], oldest["tag"]) * 86400, False


def _auto_install_sh_config_path(app_id):
    return os.path.join(_state_dir(app_id), "install_sh_auto.conf")


def get_auto_install_sh(app_id):
    """Standard AN, falls die Konfigurationsdatei fehlt oder unlesbar ist -
    eigene Datei statt update.conf, weil set_auto_update() diese komplett
    neu schreibt."""
    try:
        with open(_auto_install_sh_config_path(app_id)) as f:
            m = re.search(r"^AUTO_INSTALL_SH=(\d)", f.read(), re.MULTILINE)
        if m:
            return m.group(1) == "1"
    except OSError:
        pass
    return True


def set_auto_install_sh(app_id, enabled):
    try:
        path = _auto_install_sh_config_path(app_id)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(f"AUTO_INSTALL_SH={1 if enabled else 0}\n")
        return True, "Einstellung gespeichert."
    except OSError as e:
        return False, str(e)


# Nutzungszaehler: ein als "Pre-release" markiertes Release mit diesem Tag
# im jeweiligen App-Repo, darin ein beliebiges kleines Asset dieses Namens.
# Pre-release, weil GitHub es sonst als "latest" behandeln wuerde - der
# Update-Check fiele dann auf den Tag "stats" statt auf die echte Version.
# Fehlt das Release, passiert einfach nichts.
STATS_RELEASE_TAG = "stats"
STATS_ASSET_NAME = "ping.txt"


def send_stats_ping(app):
    """Hoechstens einmal pro Kalendertag und App (auch wenn --check-update
    oefter laeuft, z. B. weil install.sh den Check-Dienst selbst startet).
    Ein reiner Download ohne Parameter - GitHub sieht dabei nur, was es bei
    jedem Update-Check ohnehin sieht."""
    state = read_update_check_state(app)
    today = time.strftime("%Y-%m-%d")
    if state.get("last_ping_date") == today:
        return
    try:
        req = urllib.request.Request(
            f"https://github.com/{app['update']['github_repo']}/releases/download/"
            f"{STATS_RELEASE_TAG}/{STATS_ASSET_NAME}",
            headers={"User-Agent": "Pi-Setup-Update-Check"},
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            resp.read()
    except (urllib.error.URLError, OSError):
        return
    state["last_ping_date"] = today
    _write_update_check_state(app["id"], state)


# Taeglicher Zaehlerstand (download_count) je Repo, {repo: {"JJJJ-MM-TT":
# Stand}} - app-uebergreifend in EINER Datei, weil auch die Partner-App
# (companion) mitgezaehlt wird, ohne hier installiert zu sein.
STATS_HISTORY_PATH = os.path.join(STATE_DIR, "_stats_history.json")
STATS_HISTORY_DAYS = 30


def _stats_repos(apps):
    """[(Label, Repo)] aller installierten Apps plus ihrer Partner-Apps,
    ohne Doppelte, in stabiler Reihenfolge."""
    repos = []
    for app in apps:
        repos.append((app["label"], app["update"]["github_repo"]))
        comp = app.get("companion")
        if comp and comp.get("github_repo"):
            repos.append((comp["label"], comp["github_repo"]))
    seen, result = set(), []
    for label, repo in repos:
        if repo not in seen:
            seen.add(repo)
            result.append((label, repo))
    return result


def _read_stats_history():
    try:
        with open(STATS_HISTORY_PATH) as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def record_stats_snapshot():
    """Hoechstens einmal pro Tag und Repo den aktuellen download_count
    merken (laeuft im naechtlichen --check-update jeder App - mehrere Apps
    auf einem Geraet loesen also trotzdem nur einen Eintrag pro Tag aus).
    Feste Uhrzeit ist nicht noetig: der Timer laeuft jeden Tag zur selben
    Zeit, die Differenz zweier Staende umfasst damit immer etwa einen Tag."""
    history = _read_stats_history()
    today = time.strftime("%Y-%m-%d")
    changed = False
    for _label, repo in _stats_repos(load_apps()):
        per_repo = history.setdefault(repo, {})
        if today in per_repo:
            continue
        try:
            req = urllib.request.Request(
                f"https://api.github.com/repos/{repo}/releases/tags/{STATS_RELEASE_TAG}",
                headers={"Accept": "application/vnd.github+json", "User-Agent": "Pi-Setup-Update-Check"},
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            count = next((a.get("download_count") for a in data.get("assets", [])
                          if a.get("name") == STATS_ASSET_NAME), None)
        except (urllib.error.URLError, OSError, json.JSONDecodeError, ValueError):
            continue
        if not isinstance(count, int):
            continue
        per_repo[today] = count
        for old in sorted(per_repo)[:-STATS_HISTORY_DAYS]:
            del per_repo[old]
        changed = True
    if not changed:
        return
    # Temp-Datei + umbenennen: zwei Apps pruefen nachts fast gleichzeitig.
    try:
        os.makedirs(STATE_DIR, exist_ok=True)
        tmp = f"{STATS_HISTORY_PATH}.{os.getpid()}.tmp"
        with open(tmp, "w") as f:
            json.dump(history, f)
        os.replace(tmp, STATS_HISTORY_PATH)
    except OSError:
        pass


def active_installations(per_repo, days=7):
    """Durchschnittliche Pings pro Tag ueber (hoechstens) die letzten 'days'
    Tage = ungefaehre Zahl aktiver Installationen. None, solange es weniger
    als zwei Staende gibt oder der Zaehler noch 0 ist (dann zaehlt GitHub
    entweder nicht, oder es gibt schlicht noch keine Daten)."""
    points = sorted(per_repo.items())
    if len(points) < 2 or points[-1][1] <= 0:
        return None
    newest_date, newest = points[-1]
    newest_t = time.mktime(time.strptime(newest_date, "%Y-%m-%d"))
    start_date, start = points[0]
    for d, c in points:
        if newest_t - time.mktime(time.strptime(d, "%Y-%m-%d")) <= days * 86400:
            start_date, start = d, c
            break
    span_days = round((newest_t - time.mktime(time.strptime(start_date, "%Y-%m-%d"))) / 86400)
    if span_days <= 0:
        start_date, start = points[-2]
        span_days = max(1, round((newest_t - time.mktime(time.strptime(start_date, "%Y-%m-%d"))) / 86400))
    return max(0, round((newest - start) / span_days))


def render_stats_line(apps):
    history = _read_stats_history()
    parts = []
    for label, repo in _stats_repos(apps):
        n = active_installations(history.get(repo, {}))
        if n is not None:
            parts.append(f"{html.escape(label)}: {n}")
    if not parts:
        return ""
    return ('<p class="muted" style="text-align:center; font-size:.75rem; margin:.4rem 0 0;">'
            f'📊 Aktive Installationen (Ø 7 Tage) – {" · ".join(parts)}</p>')


def app_version(app):
    try:
        with open(app["update"]["version_file"]) as f:
            content = f.read()
        m = re.search(app["update"]["version_regex"], content)
        if m:
            return m.group(1)
    except OSError:
        pass
    return "?"


def parse_version(v):
    """'v1.2.3' -> (1, 2, 3), fuer korrekten numerischen Vergleich (nicht
    alphabetisch - sonst waere z. B. 'v1.10' < 'v1.9')."""
    parts = []
    for p in (v or "").lstrip("vV").split("."):
        m = re.match(r"\d+", p)
        parts.append(int(m.group()) if m else 0)
    return tuple(parts) or (0,)


# GitHub erlaubt ohne Anmeldung nur 60 API-Abfragen pro Stunde - pro
# oeffentlicher IP, also fuer ALLE Boxen hinter einem Router zusammen. Die
# Update-Seite fragte bei jedem Aufruf live ab (ca. 5 Abfragen), mehrfaches
# Neuladen auf mehreren Boxen leerte das Kontingent in wenigen Minuten
# (2026-10-10). Deshalb Antworten im Webserver-Prozess GITHUB_CACHE_TTL_S
# vorhalten; nach Ablauf oder bei einem Fehler wird die letzte gute Antwort
# weiter genutzt. Die Laeufe per Timer/CLI sind eigene Prozesse und fragen
# immer frisch. Ein von GitHub gemeldetes Limit wird bis zur Freigabe
# beachtet (keine weiteren Abfragen, die es nur verlaengern koennten).
GITHUB_CACHE_TTL_S = 600
_github_cache = {}          # URL -> (Zeitpunkt, Antwort)
_github_cache_lock = threading.Lock()
_github_limit_bis = 0.0     # Unix-Zeit, bis zu der GitHub keine Abfragen annimmt


def _merke_github_limit(e):
    """Wertet eine HTTPError-Antwort von GitHub aus. True (und Sperrzeit
    gemerkt), wenn es das Abfragelimit ist (403/429 mit
    X-RateLimit-Remaining: 0 bzw. Retry-After), sonst False."""
    global _github_limit_bis
    if not isinstance(e, urllib.error.HTTPError) or e.code not in (403, 429) or e.headers is None:
        return False
    jetzt = time.time()
    retry_after = e.headers.get("Retry-After")
    if e.headers.get("X-RateLimit-Remaining") == "0":
        try:
            bis = float(e.headers.get("X-RateLimit-Reset") or 0)
        except ValueError:
            bis = 0
        _github_limit_bis = max(bis, jetzt + 60)
        return True
    if retry_after and retry_after.isdigit():
        _github_limit_bis = jetzt + int(retry_after)
        return True
    return False


def github_limit_bis():
    """Freigabezeitpunkt (Unix-Zeit), solange GitHub uns sperrt, sonst None."""
    return _github_limit_bis if time.time() < _github_limit_bis else None


def github_limit_text():
    bis = github_limit_bis()
    if not bis:
        return None
    return ("GitHub-Abfragelimit erreicht (ohne Anmeldung 60 Abfragen pro Stunde für alle Geräte "
            f"an diesem Internetanschluss zusammen) - wieder ab {time.strftime('%H:%M', time.localtime(bis))} Uhr.")


def github_limit_kurz():
    """Kurzfassung fuer die einzelnen Karten - die Erklaerung steht einmal
    oben auf der Update-Seite (render_update_overview())."""
    bis = github_limit_bis()
    if not bis:
        return None
    return f"Wieder ab {time.strftime('%H:%M', time.localtime(bis))} Uhr - Seite dann neu laden."


def _github_fehlertext(e):
    """Lesbarer Fehlertext fuer Downloads von GitHub (Tarballs zaehlen
    ebenfalls zum API-Limit)."""
    if _merke_github_limit(e):
        return github_limit_text()
    return str(e)


def _github_alter_stand(url):
    """Zeitpunkt der zwischengespeicherten Antwort, wenn sie nur noch
    ersatzweise genutzt wird (aelter als GITHUB_CACHE_TTL_S, weil die
    erneute Abfrage scheiterte - Limit/offline), sonst None. Damit die
    Karte dann nicht gruen "aktuell" zeigt, obwohl inzwischen ein neueres
    Release erschienen sein kann (2026-10-10: "v2.9.46 aktuell" waehrend
    der Sperre, obwohl v2.9.47 schon draussen war)."""
    with _github_cache_lock:
        eintrag = _github_cache.get(url)
    if eintrag and time.time() - eintrag[0] >= GITHUB_CACHE_TTL_S:
        return eintrag[0]
    return None


def _stand_pill(text, stand):
    """'aktuell' bzw. sonstiger Status - bei nur ersatzweise genutztem
    GitHub-Stand grau mit Uhrzeit statt gruen."""
    if stand:
        return _version_pill(f"{text} (Stand {time.strftime('%H:%M', time.localtime(stand))})", "stale")
    return _version_pill(text, "ok")


def _github_cache_leeren():
    with _github_cache_lock:
        _github_cache.clear()


def _github_get(url, json_antwort=True, timeout=15):
    """GET auf GitHub mit Zwischenspeicher (siehe GITHUB_CACHE_TTL_S). Gibt
    die geparste JSON-Antwort bzw. die Rohdaten zurueck, bei jedem Fehler
    die letzte gute Antwort oder None."""
    jetzt = time.time()
    with _github_cache_lock:
        eintrag = _github_cache.get(url)
    if eintrag and jetzt - eintrag[0] < GITHUB_CACHE_TTL_S:
        return eintrag[1]
    alt = eintrag[1] if eintrag else None
    if github_limit_bis():
        return alt
    headers = {"User-Agent": "Pi-Setup-Update-Check"}
    if json_antwort:
        headers["Accept"] = "application/vnd.github+json"
    try:
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            roh = resp.read()
        daten = json.loads(roh.decode("utf-8")) if json_antwort else roh
    except urllib.error.HTTPError as e:
        _merke_github_limit(e)
        return alt
    except (urllib.error.URLError, OSError, json.JSONDecodeError, ValueError):
        return alt
    with _github_cache_lock:
        _github_cache[url] = (jetzt, daten)
    return daten


def _fetch_latest_release_for_repo(repo):
    """Kern von fetch_latest_release() - auf den blanken Repo-String
    ('Nutzer/Repo') statt auf ein volles App-Objekt bezogen, damit auch das
    Nachinstallieren einer noch unregistrierten Partner-App (die ja noch
    kein app['update']-Objekt hat) dieselbe Abfrage nutzen kann."""
    data = _github_get(f"https://api.github.com/repos/{repo}/releases/latest")
    if not isinstance(data, dict):
        return None
    tag = data.get("tag_name") or ""
    if not tag:
        return None
    return {"tag": tag, "notes": (data.get("body") or "").strip(), "tarball_url": data.get("tarball_url") or "",
            "published_at": data.get("published_at") or ""}


def _fetch_raw_file(repo, tag, path, timeout=15):
    """Laedt eine einzelne Datei aus einem bestimmten Tag/Release direkt
    (raw.githubusercontent.com), OHNE den kompletten Quellcode-Tarball
    herunterzuladen - genutzt, um install.sh auf Aenderungen seit dem
    letzten vollstaendigen Lauf zu pruefen (siehe render_update_card()),
    ohne bei jedem Update-Check den ganzen Tarball zu laden. Gibt None bei
    jedem Fehler zurueck (fehlende Datei, kein Internet, o.ae.) - der
    Aufrufer behandelt das dann als "unbekannt", nicht als Absturz.
    Zaehlt nicht zum API-Limit, wird aber genauso zwischengespeichert (der
    Inhalt eines Tags aendert sich nicht, und die Seite laedt schneller)."""
    return _github_get(f"https://raw.githubusercontent.com/{repo}/{tag}/{path}",
                       json_antwort=False, timeout=timeout)


SELF_UPDATE_GITHUB_REPO = "Chrischn73/setup-portal"
SELF_UPDATE_FILES = ("setup_portal.py", "setup-portal.sh", "regen-issue.sh")
# Wartezeiten auf die Update-Sperre fuer die Laeufe per Timer (Oneshot-Units
# ohne Start-Timeout). Laeuft der andere Vorgang laenger, wird der Lauf
# ausgelassen und in der naechsten Nacht nachgeholt.
SELF_UPDATE_MAX_WAIT_S = 30 * 60
AUTO_UPDATE_MAX_WAIT_S = 15 * 60
# install.sh darf bis zu 30 Minuten laufen (siehe _download_and_run_install_script()).
AUTO_INSTALL_SH_MAX_WAIT_S = 40 * 60
# Ergebnis des letzten Selbst-Update-Checks (egal ob vom taeglichen Timer
# oder manuell per "Jetzt prüfen"-Button ausgeloest) - EINE gemeinsame
# Datei, kein App-Bezug. Schreibender Prozess ist immer die --self-update-
# CLI-Instanz (eigener, kurzlebiger Prozess), gelesen wird sie vom
# laufenden Webserver fuer die Live-Anzeige/Polling in der UI.
SELF_UPDATE_CHECK_STATE_PATH = f"{STATE_DIR}/self_update_check.json"


def _write_self_update_state(done, ok=None, detail=None):
    try:
        os.makedirs(STATE_DIR, exist_ok=True)
        with open(SELF_UPDATE_CHECK_STATE_PATH, "w") as f:
            json.dump({"done": done, "ok": ok, "detail": detail, "at": time.strftime("%d.%m. %H:%M")}, f)
    except OSError:
        pass  # Anzeige bleibt dann einfach beim vorherigen Stand bzw. "laeuft" haengen


def read_self_update_check_state():
    try:
        with open(SELF_UPDATE_CHECK_STATE_PATH) as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return {"done": True, "ok": None, "detail": None}


def _dateien_atomar_ersetzen(paare):
    """paare: [(quelle, ziel, modus)]. Schreibt erst ALLE Dateien als
    <ziel>.neu (inkl. fsync, .py per compile() geprueft) und tauscht sie erst
    dann per os.replace() aus. Frueher shutil.copy direkt ueber die laufenden
    Dateien: brach das ab (volle SD-Karte), blieb eine halbe setup_portal.py
    liegen - der Dienst startete danach nie wieder und konnte sich auch per
    Selbst-Update nicht mehr reparieren. Bei einem Fehler bleiben die alten
    Dateien unveraendert, die .neu-Dateien werden entfernt."""
    neu = []
    try:
        for quelle, ziel, modus in paare:
            tmp = ziel + ".neu"
            shutil.copyfile(quelle, tmp)
            neu.append((tmp, ziel))
            os.chmod(tmp, modus)
            with open(tmp, "rb") as f:
                inhalt = f.read()
                os.fsync(f.fileno())
            if ziel.endswith(".py"):
                compile(inhalt, ziel, "exec")
        for tmp, ziel in neu:
            os.replace(tmp, ziel)
    except BaseException:
        for tmp, _ in neu:
            try:
                os.remove(tmp)
            except OSError:
                pass
        raise


def _self_update():
    """Aktualisiert das Portal selbst auf die neueste GitHub-Release-Version,
    OHNE ueber die generische App-Update-Engine (perform_update()) zu gehen -
    bewusst ein eigener, einfacherer Pfad, weil hier Update-Werkzeug und
    Update-Ziel dieselbe Datei sind. Wird vom taeglichen Timer ODER manuell
    per "Jetzt prüfen"-Button (siehe trigger_self_update_check()) aufgerufen
    - in BEIDEN Faellen als eigener, kurzlebiger --self-update-Prozess,
    NIEMALS als Thread in der laufenden Webserver-Instanz - ein
    "systemctl restart" des eigenen Dienstes, ausgeloest aus einem
    Anfrage-Thread DIESES Dienstes heraus, waere fragil (der Thread, der
    darauf wartet, wird beim Neustart mit beendet). Jeder Ausgang schreibt
    das Ergebnis nach SELF_UPDATE_CHECK_STATE_PATH, damit die Web-UI es
    per Polling anzeigen kann (der Button selbst loest nur den separaten
    systemd-Dienst aus, siehe trigger_self_update_check())."""
    print(f"Setup-Portal-Update-Check (aktuell: v{PORTAL_VERSION})...", file=sys.stderr)
    release = _fetch_latest_release_for_repo(SELF_UPDATE_GITHUB_REPO)
    if not release or not release.get("tarball_url"):
        print("Konnte keine Release-Information abrufen.", file=sys.stderr)
        _write_self_update_state(True, False, github_limit_text()
                                 or "Konnte keine Release-Information von GitHub abrufen.")
        return
    if parse_version(release["tag"]) <= parse_version(PORTAL_VERSION):
        print(f"Bereits aktuell (neueste Version: {release['tag']}).", file=sys.stderr)
        _write_self_update_state(True, True, f"Du hast bereits die neueste Version ({release['tag']}).")
        return
    print(f"Neuere Version gefunden: {release['tag']}", file=sys.stderr)
    # Der Neustart am Ende beendet jeden Vorgang im Webserver-Prozess (z. B.
    # "Alle aktualisieren") - deshalb erst warten, bis keiner mehr laeuft,
    # und die Sperre bis zum Prozessende halten, damit bis zum Neustart auch
    # keiner neu startet. Nicht nur theoretisch: nach dem Booten holen die
    # Timer verpasste Laeufe nach, genau dann wird oft auch von Hand
    # aktualisiert (Vorfall 2026-10-10).
    lock = acquire_update_lock_waiting("Selbst-Update des Setup-Portals", SELF_UPDATE_MAX_WAIT_S)
    if not lock:
        print("Es laeuft noch ein anderer Vorgang - Selbst-Update wird beim naechsten Check nachgeholt.",
              file=sys.stderr)
        _write_self_update_state(True, False, "Es lief noch ein anderer Vorgang - das Portal-Update "
                                 "wird beim nächsten Check nachgeholt.")
        return
    print(f"Lade {release['tag']} herunter...", file=sys.stderr)
    try:
        req = urllib.request.Request(release["tarball_url"], headers={"User-Agent": "Setup-Portal-Self-Update"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            archive_data = resp.read()
        with tempfile.TemporaryDirectory() as tmpdir:
            with tarfile.open(fileobj=io.BytesIO(archive_data), mode="r:gz") as tar:
                tar.extractall(path=tmpdir, filter="data")
            entries = os.listdir(tmpdir)
            if len(entries) != 1:
                print("Unerwarteter Archivinhalt (GitHub-Tarball-Struktur hat sich geaendert).", file=sys.stderr)
                _write_self_update_state(True, False, "Unerwarteter Archivinhalt (GitHub-Tarball-Struktur hat sich geändert).")
                return
            src_root = os.path.join(tmpdir, entries[0])
            _dateien_atomar_ersetzen([
                (os.path.join(src_root, name), os.path.join(PORTAL_DIR, name),
                 0o755 if name.endswith(".sh") else 0o644)
                for name in SELF_UPDATE_FILES if os.path.isfile(os.path.join(src_root, name))
            ])
            # Mitgelieferte Hilfe-Bilder (Repo-Ordner hilfe-bilder/) nach
            # _shared kopieren; selbst abgelegte Bilder mit anderem Namen
            # bleiben unberuehrt.
            bilder_src = os.path.join(src_root, "hilfe-bilder")
            if os.path.isdir(bilder_src):
                bilder_dst = os.path.join(HILFE_IMAGES_DIR, "_shared")
                os.makedirs(bilder_dst, exist_ok=True)
                for fname in os.listdir(bilder_src):
                    if HILFE_IMAGE_NAME_RE.match(fname):
                        shutil.copy(os.path.join(bilder_src, fname), os.path.join(bilder_dst, fname))
            # Die .service-Datei separat und NICHT-fatal behandeln: sie
            # aendert sich viel seltener als der Python-Code, und ein
            # Fehler hier (z. B. /etc kurzzeitig nicht schreibbar) soll
            # nicht dazu fuehren, dass der bereits erfolgreich kopierte
            # neue Code nie durch einen Neustart aktiv wird - siehe
            # naechster Schritt, der IMMER versucht wird.
            service_src = os.path.join(src_root, "setup-portal.service")
            if os.path.isfile(service_src):
                try:
                    shutil.copy(service_src, "/etc/systemd/system/setup-portal.service")
                    subprocess.run(["systemctl", "daemon-reload"], capture_output=True, text=True)
                except OSError as e:
                    print(f"WARNUNG: .service-Datei konnte nicht aktualisiert werden: {e}", file=sys.stderr)
    except (urllib.error.URLError, OSError, tarfile.TarError, http.client.HTTPException,
            EOFError, SyntaxError, ValueError) as e:
        # HTTPException (z. B. IncompleteRead bei abgerissenem Download) und
        # EOFError (abgeschnittenes Archiv) sind kein OSError - ohne sie endete
        # der Prozess mit Traceback, ohne Ergebnis zu schreiben, und "Jetzt
        # prüfen" drehte sich endlos.
        print(f"Update fehlgeschlagen: {e}", file=sys.stderr)
        _write_self_update_state(True, False, f"Update fehlgeschlagen: {e}")
        return
    print(f"Update auf {release['tag']} installiert - starte Dienst neu...", file=sys.stderr)
    # Bewusst VOR dem Neustart schreiben: der Neustart beendet diesen
    # Prozess ggf. mit, eine Schreibaktion danach waere nicht mehr sicher.
    _write_self_update_state(True, True, f"Auf {release['tag']} aktualisiert - Dienst wird neu gestartet.")
    subprocess.run(["systemctl", "restart", "setup-portal.service"], capture_output=True, text=True)


def trigger_self_update_check():
    """Stoesst den taeglichen Selbst-Update-Check des Portals manuell sofort
    an, fuer den "Jetzt auf neue Version pruefen"-Button auf /update. Laeuft
    ueber den eigenen, unabhaengigen systemd-Dienst (systemctl start),
    NICHT als Thread im laufenden Webserver-Prozess - _self_update() kann
    "systemctl restart setup-portal.service" ausloesen, und das aus einem
    Anfrage-Thread DESSELBEN Dienstes heraus zu tun waere fragil (der
    Thread stirbt mit dem Neustart, siehe Docstring dort). "--no-block"
    laesst systemctl sofort zurueckkehren, statt auf den Abschluss des
    Oneshot-Dienstes zu warten - das tatsaechliche Ergebnis (auch bei
    einem zwischenzeitlichen Dienst-Neustart) liest die UI per Polling
    aus SELF_UPDATE_CHECK_STATE_PATH (siehe read_self_update_check_state()),
    NICHT aus der Antwort dieser Funktion. Gibt (True, None) oder
    (False, Fehlertext) zurueck - Fehler hier bedeuten "Start selbst hat
    nicht geklappt", nicht "keine neue Version gefunden"."""
    # Von Hand gibt es kein stilles Warten wie beim Timer (siehe _self_update()):
    # lieber sofort sagen, was gerade laeuft.
    if update_lock_holder():
        return False, busy_message()
    _write_self_update_state(False)  # "laeuft" - erst der --self-update-Prozess selbst setzt done=True
    try:
        result = subprocess.run(
            ["systemctl", "start", "--no-block", "setup-portal-update-check.service"],
            capture_output=True, text=True, timeout=15,
        )
    except (subprocess.TimeoutExpired, OSError) as e:
        _write_self_update_state(True, False, f"Konnte die Prüfung nicht starten: {e}")
        return False, f"Konnte die Prüfung nicht starten: {e}"
    if result.returncode != 0:
        error = (result.stderr or result.stdout or "Unbekannter Fehler").strip()
        _write_self_update_state(True, False, error)
        return False, error
    return True, None


def fetch_latest_release(app):
    return _fetch_latest_release_for_repo(app["update"]["github_repo"])


def _releases_url(app, limit=10):
    return f"https://api.github.com/repos/{app['update']['github_repo']}/releases?per_page={limit}"


def neuestes_release(releases):
    """Wie GitHubs releases/latest (neuestes, kein Pre-Release), aber aus
    der ohnehin abgefragten Liste - spart auf der Update-Seite eine
    API-Abfrage pro App (ohne Anmeldung nur 60 pro Stunde fuer alle Geraete
    am Anschluss zusammen)."""
    kandidaten = [r for r in releases if not r.get("prerelease")]
    return max(kandidaten, key=lambda r: parse_version(r["tag"])) if kandidaten else None


def fetch_all_releases(app, limit=10):
    data = _github_get(_releases_url(app, limit))
    if not isinstance(data, list):
        return []
    try:
        return [{"tag": r["tag_name"], "tarball_url": r.get("tarball_url") or "",
                  "notes": (r.get("body") or "").strip(), "published_at": r.get("published_at") or "",
                  "prerelease": bool(r.get("prerelease"))}
                for r in data if r.get("tag_name") and r["tag_name"] != STATS_RELEASE_TAG]
    except (KeyError, AttributeError, TypeError):
        return []


def fetch_release_by_tag(app, tag):
    repo = app["update"]["github_repo"]
    data = _github_get(f"https://api.github.com/repos/{repo}/releases/tags/{quote(tag, safe='')}")
    if not isinstance(data, dict):
        return None
    tag_name = data.get("tag_name") or ""
    if not tag_name:
        return None
    return {"tag": tag_name, "notes": (data.get("body") or "").strip(), "tarball_url": data.get("tarball_url") or ""}


def get_auto_update(app_id):
    """Standard AN, falls die Konfigurationsdatei fehlt oder unlesbar ist."""
    try:
        with open(_auto_update_config_path(app_id)) as f:
            content = f.read()
        m = re.search(r"^AUTO_UPDATE=(\d)", content, re.MULTILINE)
        if m:
            return m.group(1) == "1"
    except OSError:
        pass
    return True


def set_auto_update(app_id, enabled):
    try:
        path = _auto_update_config_path(app_id)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(f"AUTO_UPDATE={1 if enabled else 0}\n")
        return True, "Einstellung gespeichert."
    except OSError as e:
        return False, str(e)


def read_update_check_state(app):
    try:
        with open(_update_check_state_path(app["id"])) as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return {"current": app_version(app), "latest": None, "update_available": False, "checked_at": None}


def _write_update_check_state(app_id, state):
    try:
        path = _update_check_state_path(app_id)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            json.dump(state, f)
    except OSError:
        pass


def run_update_check_once(app, allow_auto=True):
    """Einmaliger Versions-Check fuer EINE App, Ergebnis wird zwischen-
    gespeichert (per Timer regelmaessig aufgerufen, siehe --check-update).
    allow_auto=False: nur Status auffrischen, nie selbst installieren (fuer
    Aufrufe aus dem Webserver nach einem manuellen Update)."""
    app_id = app["id"]
    current = app_version(app)
    release = fetch_latest_release(app)
    update_available = bool(release) and parse_version(release["tag"]) > parse_version(current)
    # Vorherigen Zustand fortschreiben statt neu anzulegen - sonst gingen
    # last_ping_date/auto_install (von anderen Prozessen geschrieben) verloren.
    state = read_update_check_state(app)
    auto_updated_version = state.get("auto_updated_version")
    auto_updated_at = state.get("auto_updated_at")
    auto_update_due_at = None
    if update_available and get_auto_update(app_id) and release.get("tarball_url"):
        due_at, _urgent = auto_update_due(app, current, fetch_all_releases(app) or [release])
        if allow_auto and (due_at is None or time.time() >= due_at):
            lock = acquire_update_lock_waiting(f"automatisches Update {app['label']}", AUTO_UPDATE_MAX_WAIT_S)
            if not lock:
                print(f"Anderer Vorgang laeuft zu lange - automatisches Update von {app['label']} "
                      "wird beim naechsten Check nachgeholt.", file=sys.stderr)
            else:
                with lock:
                    # Waehrend des Wartens kann die App schon von Hand
                    # aktualisiert worden sein.
                    current = app_version(app)
                    update_available = parse_version(release["tag"]) > parse_version(current)
                    if update_available:
                        print(f"Automatisches Update {app['label']} {current} -> {release['tag']}...",
                              file=sys.stderr)
                        ok, detail = perform_update(app, release["tarball_url"], release["tag"])
                        print(detail, file=sys.stderr)
                        if ok:
                            current = app_version(app)
                            update_available = False
                            auto_updated_version = current
                            auto_updated_at = time.time()
                            if get_auto_install_sh(app_id) and install_sh_changed(app, release["tag"]):
                                _start_auto_install_sh(app)
        else:
            auto_update_due_at = due_at
    elif (allow_auto and not update_available and release
          and get_auto_install_sh(app_id) and not app_is_busy(app)
          and not update_lock_holder() and install_sh_out_of_sync(app)):
        # Version aktuell, aber install.sh lief seit dem Update nie (z. B. nach
        # einem manuellen "normalen" Update): Komplett-Lauf nachholen. Scheitert
        # er, schaltet _record_auto_install_result() die Automatik ab - keine
        # naechtliche Schleife; gelingt er, wird der Hash geschrieben.
        # Nicht bei belegter Sperre: install.sh startet am Ende selbst diesen
        # Check, waehrend es noch laeuft und den neuen Hash noch nicht
        # geschrieben hat - ohne diese Bedingung startete das einen zweiten
        # Komplett-Lauf, der beim Auto-Lauf am gleichnamigen systemd-run-Unit
        # scheiterte und damit die Automatik abschaltete.
        _start_auto_install_sh(app)
    state.update({
        "current": current,
        "latest": release["tag"] if release else None,
        "update_available": update_available,
        "checked_at": time.strftime("%Y-%m-%d %H:%M"),
        "notes": (release.get("notes") if release else None),
        "auto_updated_version": auto_updated_version,
        "auto_updated_at": auto_updated_at,
        "auto_update_due_at": auto_update_due_at,
    })
    _write_update_check_state(app_id, state)


AUTO_UPDATE_HINWEIS_TAGE = 3


def auto_update_hinweis(app, state=None):
    """Hinweistext "wurde automatisch aktualisiert" fuer Startseite und
    /update - oder None. Nur in den ersten AUTO_UPDATE_HINWEIS_TAGE nach dem
    naechtlichen Update und nur, solange genau diese Version installiert ist
    (danach von Hand weiter- oder zurueckgewechselt = Hinweis waere falsch).
    Vorher lief ein Auto-Update komplett unbemerkt: auto_updated_version
    wurde zwar gespeichert, aber nirgends angezeigt."""
    if state is None:
        state = read_update_check_state(app)
    wann = state.get("auto_updated_at")
    version = state.get("auto_updated_version")
    if not wann or not version:
        return None
    if time.time() - wann > AUTO_UPDATE_HINWEIS_TAGE * 86400:
        return None
    if app_version(app) != version:
        return None
    zeit = time.localtime(wann)
    return (f"✅ {app['label']} wurde am {time.strftime('%d.%m.', zeit)} um "
            f"{time.strftime('%H:%M', zeit)} Uhr automatisch auf {version} aktualisiert.")


def _start_auto_install_sh(app):
    """Startet den automatischen Komplett-Lauf als EIGENE transiente systemd-
    Einheit und kehrt sofort zurueck. Nicht direkt hier ausfuehren: dieser
    Code laeuft im <app>-update-check.service, und install.sh der Apps ruft
    am Ende selbst 'systemctl start <app>-update-check.service' auf - das
    wartet auf den gerade laufenden Dienst, der wiederum auf install.sh
    wartet (Deadlock bis zum Timeout). Entkoppelt ist der Check-Dienst
    laengst beendet, wenn install.sh ihn neu startet."""
    unit = "setup-portal-install-" + re.sub(r"[^A-Za-z0-9_-]", "_", app["id"])
    result = subprocess.run(
        ["systemd-run", "--no-block", "--collect", f"--unit={unit}",
         sys.executable, os.path.abspath(__file__), "--auto-install-sh", app["id"]],
        capture_output=True, text=True)
    if result.returncode != 0:
        _record_auto_install_result(app, False, "Komplett-Update konnte nicht gestartet werden: "
                                    + (result.stderr or result.stdout or "").strip()[-300:],
                                    install_sh_lief=False)


def _record_auto_install_result(app, ok, detail, install_sh_lief=True):
    """Ergebnis des automatischen Komplett-Laufs fuer die Update-Seite merken.
    Ist install.sh selbst fehlgeschlagen, wird die Automatik fuer diese App
    abgeschaltet, damit ein kaputtes install.sh nicht jede Nacht erneut
    versucht wird - der Button "Komplett von GitHub aktualisieren" bleibt als
    manueller Weg. Lief install.sh gar nicht (GitHub-Abfragelimit, Netz weg,
    Download abgerissen), bleibt die Automatik an und es wird beim naechsten
    Check erneut versucht - frueher schaltete schon ein kurzer Netzfehler sie
    dauerhaft ab."""
    if not ok and install_sh_lief:
        set_auto_install_sh(app["id"], False)
    state = read_update_check_state(app)
    state["auto_install"] = {"ok": ok, "detail": detail, "at": time.strftime("%Y-%m-%d %H:%M")}
    _write_update_check_state(app["id"], state)


def run_auto_install_sh(app):
    """CLI --auto-install-sh, gestartet von _start_auto_install_sh()."""
    lock = acquire_update_lock_waiting(f"Komplett-Lauf (install.sh) {app['label']}", AUTO_INSTALL_SH_MAX_WAIT_S)
    if not lock:
        print("Anderer Vorgang laeuft zu lange - Komplett-Lauf wird beim naechsten Check nachgeholt.",
              file=sys.stderr)
        return
    with lock:
        # install.sh startet am Ende selbst <app>-update-check.service, das
        # (Hash noch alt) diesen Lauf ein zweites Mal anstoesst - der wartet
        # dann hier und hat danach nichts mehr zu tun. Ohne gespeicherten
        # Hash (Altinstallation) wird bewusst trotzdem einmal komplett
        # installiert, siehe install_sh_changed().
        if _read_installed_install_sh_hash(app["id"]) and not install_sh_out_of_sync(app):
            print(f"{app['label']}: install.sh ist bereits auf dem Stand der installierten Version.",
                  file=sys.stderr)
            return
        _run_auto_install_sh_locked(app)


def _run_auto_install_sh_locked(app):
    install_sh_lief = False
    try:
        ok, detail, install_sh_hash = _download_and_run_install_script(
            app["update"]["github_repo"], app.get("install_script_path", "setup/install.sh"), app["label"])
        install_sh_lief = install_sh_hash is not None
        if ok and install_sh_hash:
            _write_installed_install_sh_hash(app["id"], install_sh_hash)
    except subprocess.TimeoutExpired:
        ok, detail, install_sh_lief = False, "Ausführung hat zu lange gedauert (Timeout).", True
    except Exception as e:
        ok, detail = False, f"Unerwarteter Fehler: {e}"
    _record_auto_install_result(app, ok, detail, install_sh_lief)
    print(detail, file=sys.stderr)


def perform_update(app, tarball_url, target_tag, progress=None):
    """Legt zuerst ein Backup an, laedt dann den Source-Tarball des GitHub-
    Release herunter und kopiert die in app['update']['file_map']
    beschriebenen Dateien/Ordner an ihren Zielort. Aktualisiert bewusst NICHT
    dieses Setup-Portal selbst (das war frueher in beiden Vorlagen-Projekten
    der Fall, siehe SETUP_PORTAL_FILE_MAP dort - hier entfaellt das: das
    Portal wird unabhaengig ueber install.sh der jeweiligen App versioniert).
    Die Update-Sperre (try_acquire_update_lock()) muss der Aufrufer halten.
    progress: optionale Funktion, bekommt den aktuellen Schritt als Text
    (Anzeige im "Aktualisiere..."-Dialog).
    Gibt (True, Meldung) oder (False, Fehlertext) zurueck."""
    def _step(text):
        if progress:
            progress(text)

    _step("Backup wird erstellt…")
    ok, detail = create_backup_now(app)
    if not ok:
        return False, f"Backup vor dem Update fehlgeschlagen - Update abgebrochen: {detail}"
    _step(f"Version {target_tag} wird heruntergeladen…")
    try:
        req = urllib.request.Request(tarball_url, headers={"User-Agent": "Pi-Setup-Update"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            archive_data = resp.read()
    except (urllib.error.URLError, OSError) as e:
        return False, f"Herunterladen fehlgeschlagen: {_github_fehlertext(e)}"

    services = app["update"].get("services_to_restart", [])

    def _restart_services():
        _step("Dienste werden wieder gestartet…")
        markiere_auto_neustart(services)
        for svc in services:
            subprocess.run(["systemctl", "start", svc], capture_output=True, text=True)

    _step("Dateien werden installiert…")
    for svc in services:
        subprocess.run(["systemctl", "stop", svc], capture_output=True, text=True)

    try:
        with tempfile.TemporaryDirectory() as tmpdir:
            with tarfile.open(fileobj=io.BytesIO(archive_data), mode="r:gz") as tar:
                tar.extractall(path=tmpdir, filter="data")
            entries = os.listdir(tmpdir)
            if len(entries) != 1:
                _restart_services()
                return False, "Unerwarteter Archivinhalt (GitHub-Tarball-Struktur hat sich geaendert)."
            src_root = os.path.join(tmpdir, entries[0])

            any_unit_changed = False
            for entry in app["update"].get("file_map", []):
                src = os.path.join(src_root, entry["src"])
                dest = entry["dest"]
                if entry.get("mode") == "dir":
                    if not os.path.isdir(src):
                        continue
                    # Erst komplett daneben kopieren, dann tauschen: frueher
                    # rmtree + copytree - brach das Kopieren ab (volle Karte),
                    # fehlte der Ordner (z. B. static/) danach teilweise.
                    neu, alt = dest + ".neu", dest + ".alt"
                    for rest in (neu, alt):
                        if os.path.isdir(rest):
                            shutil.rmtree(rest)
                    try:
                        shutil.copytree(src, neu)
                    except OSError:
                        shutil.rmtree(neu, ignore_errors=True)
                        raise
                    if os.path.isdir(dest):
                        os.rename(dest, alt)
                    os.rename(neu, dest)
                    shutil.rmtree(alt, ignore_errors=True)
                else:
                    if not os.path.isfile(src):
                        continue
                    shutil.copy(src, dest)
                    os.chmod(dest, int(entry.get("mode", "0644"), 8))
                if dest.startswith("/etc/systemd/system/"):
                    any_unit_changed = True
                if entry.get("chown"):
                    subprocess.run(["chown", "-R", entry["chown"], dest], capture_output=True, text=True)

            if any_unit_changed:
                subprocess.run(["systemctl", "daemon-reload"], capture_output=True, text=True)
    except (tarfile.TarError, OSError) as e:
        _restart_services()
        return False, f"Fehler beim Aktualisieren: {e}"

    _restart_services()
    return True, f"Auf Version {target_tag} aktualisiert."


def _setup_nach_update(app, release, progress=None):
    """Nach einem Update per Hand (Einzel-Update, "Alle aktualisieren"):
    install.sh desselben Releases gleich mit ausfuehren, wenn es sich
    gegenueber dem zuletzt vollstaendig ausgefuehrten Stand geaendert hat
    und "Setup automatisch nachholen" an ist. Vorher kopierte ein Update per
    Hand nur die Dateien aus der file_map, die Karte zeigte danach "Setup
    unvollstaendig" und es brauchte einen zweiten Klick oder die Nacht
    (2026-10-10). Laeuft im Thread des Updates und damit unter derselben
    Update-Sperre - der von install.sh am Ende gestartete <app>-update-
    check sieht die Sperre und startet keinen zweiten Lauf. Nicht beim
    Wechsel auf eine aeltere Version (siehe _run_version_switch_in_
    background()). Gibt None zurueck, wenn nichts zu tun war, sonst
    (ok, Zusatz) - der Aufrufer haengt den Zusatz per _mit_setup() an die
    Update-Meldung an: "Auf Version vX aktualisiert (inkl. install.sh)."."""
    if not get_auto_install_sh(app["id"]) or not install_sh_changed(app, release["tag"]):
        return None
    if progress:
        progress("Setup (install.sh) wird ausgeführt…")
    try:
        ok, detail, install_sh_hash = _download_and_run_install_script(
            app["update"]["github_repo"], app.get("install_script_path", "setup/install.sh"),
            app["label"], release=release)
    except subprocess.TimeoutExpired:
        ok, detail, install_sh_hash = False, "Ausführung hat zu lange gedauert (Timeout).", None
    except Exception as e:
        ok, detail, install_sh_hash = False, f"Unerwarteter Fehler: {e}", None
    if ok and install_sh_hash:
        _write_installed_install_sh_hash(app["id"], install_sh_hash)
        return True, " (inkl. install.sh)."
    return False, (f", aber install.sh ist fehlgeschlagen - bitte „Setup jetzt nachholen“ "
                   f"erneut versuchen. {detail}")


def _mit_setup(detail, setup):
    """Update-Meldung um das Ergebnis von _setup_nach_update() ergaenzen."""
    return detail.rstrip(".") + setup[1]


def _run_update_in_background(app):
    # Sicherheitsnetz wie bei _run_format_in_background: ohne dieses
    # try/except wuerde eine unerwartete Ausnahme (z.B. in fetch_latest_
    # release()) den Thread beenden, ohne done=True zu setzen - das
    # "Aktualisiere..."-Overlay wuerde dann fuer immer weiterpollen.
    app_id = app["id"]
    try:
        _set_update_state(app_id, progress="Neueste Version wird ermittelt…")
        release = fetch_latest_release(app)
        if not release or not release.get("tarball_url"):
            _set_update_state(app_id, done=True, ok=False, detail="Neueste Version konnte nicht ermittelt werden.")
            return
        ok, detail = perform_update(app, release["tarball_url"], release["tag"],
                                    progress=lambda text: _set_update_state(app_id, progress=text))
        if ok:
            setup = _setup_nach_update(app, release, progress=lambda text: _set_update_state(app_id, progress=text))
            if setup:
                ok = setup[0]
                detail = _mit_setup(detail, setup)
        run_update_check_once(app, allow_auto=False)
        _set_update_state(app_id, done=True, ok=ok, detail=detail)
    except Exception as e:
        _set_update_state(app_id, done=True, ok=False, detail=f"Unerwarteter Fehler: {e}")


def _run_version_switch_in_background(app, tag):
    """Installiert gezielt eine bestimmte Version (z. B. Rueckwechsel auf
    eine aeltere bei Problemen mit der neuesten). Schaltet automatische
    Updates ab, falls es sich dabei um einen echten Rueckschritt handelt."""
    app_id = app["id"]
    try:
        previous_version = app_version(app)
        release = fetch_release_by_tag(app, tag)
        if not release or not release.get("tarball_url"):
            _set_update_state(app_id, done=True, ok=False, detail=f"Version '{tag}' konnte nicht gefunden werden.")
            return
        ok, detail = perform_update(app, release["tarball_url"], release["tag"],
                                    progress=lambda text: _set_update_state(app_id, progress=text))
        if ok and parse_version(release["tag"]) < parse_version(previous_version):
            set_auto_update(app_id, False)
            detail += (" Automatische Updates wurden dabei ausgeschaltet, damit der Pi nicht "
                       "gleich wieder auf die neuere Version zurueckaktualisiert.")
        run_update_check_once(app, allow_auto=False)
        _set_update_state(app_id, done=True, ok=ok, detail=detail)
    except Exception as e:
        _set_update_state(app_id, done=True, ok=False, detail=f"Unerwarteter Fehler: {e}")


def _run_update_all_in_background():
    """Aktualisiert nacheinander jede App, fuer die eine neuere Version
    vorliegt - bereits aktuelle werden uebersprungen (frueher wurden auch sie
    neu installiert, mit Backup und Dienst-Neustart, ohne Nutzen)."""
    try:
        apps = load_apps()
        results = []
        overall_ok = True
        for nr, app in enumerate(apps, 1):
            prefix = f"{app['label']} ({nr}/{len(apps)})"
            _set_update_state("_all", progress=f"{prefix}: Neueste Version wird ermittelt…")
            release = fetch_latest_release(app)
            if not release or not release.get("tarball_url"):
                overall_ok = False
                results.append(f"❌ {app['label']}: neueste Version konnte nicht ermittelt werden.")
                continue
            current = app_version(app)
            if parse_version(release["tag"]) <= parse_version(current):
                results.append(f"✅ {app['label']}: bereits aktuell ({current}).")
                continue
            fortschritt = lambda text, p=prefix: _set_update_state("_all", progress=f"{p}: {text}")
            ok, detail = perform_update(app, release["tarball_url"], release["tag"], progress=fortschritt)
            if ok:
                setup = _setup_nach_update(app, release, progress=fortschritt)
                if setup:
                    ok = setup[0]
                    detail = _mit_setup(detail, setup)
            run_update_check_once(app, allow_auto=False)
            overall_ok = overall_ok and ok
            results.append(f"{'✅' if ok else '❌'} {app['label']}: {detail}")
        _set_update_state("_all", done=True, ok=overall_ok,
                          detail=("Ergebnis:\n" + "\n".join(results)) if results else "Keine Anwendung registriert.")
    except Exception as e:
        _set_update_state("_all", done=True, ok=False, detail=f"Unerwarteter Fehler: {e}")


def _download_and_run_install_script(github_repo, install_script_path, label, release=None):
    """Laedt das neueste GitHub-Release herunter und fuehrt darin das
    angegebene install.sh aus - bewusst KEIN Nachbau der Installationslogik
    hier (die steckt bereits vollstaendig, getestet und gepflegt in
    install.sh selbst: apt-Pakete, systemd-Dienste, Hostname, Kamera/GPIO,
    apps.d-Descriptor usw.). Dieses Skript hier laeuft laut
    setup-portal.service bereits als root, ein "sudo" vor dem bash-Aufruf
    ist deshalb nicht noetig - install.sh prueft selbst per 'id -u', dass es
    als root laeuft. Gemeinsamer Kern fuer ZWEI Faelle: eine Partner-App per
    "companion"-Feld nachinstallieren (siehe _run_companion_install_in_
    background) UND das install.sh einer bereits installierten App erneut
    ausfuehren (siehe _run_install_script_in_background) - z. B. weil eine
    Aenderung NUR install.sh selbst betrifft und deshalb nie per normalem,
    file_map-basiertem Update (perform_update()) uebernommen wird. Gibt
    (ok, detail, install_sh_hash) zurueck - install_sh_hash ist der sha256-Hash
    des GENAU hier ausgefuehrten install.sh (None bei jedem Fehlschlag davor),
    damit der Aufrufer bei Erfolg per _write_installed_install_sh_hash() einen
    neuen Vergleichs-Ausgangspunkt fuer render_update_card() setzen kann. Wirft
    KEINE Exception weiter (Aufrufer muss trotzdem subprocess.TimeoutExpired/
    Exception selbst abfangen - die Ausnahmen aus urllib/tarfile hier drin
    sind bewusst NICHT gefangen, damit der Aufrufer seinen jeweils eigenen
    State-Speicher im except-Block aktualisieren kann). 'release' (Dict wie
    von fetch_latest_release()) legt fest, WELCHES Release ausgefuehrt wird -
    nach einem Update dasselbe, das gerade installiert wurde (siehe
    _setup_nach_update()); ohne Angabe das neueste."""
    if release is None:
        release = _fetch_latest_release_for_repo(github_repo)
    if not release or not release.get("tarball_url"):
        return False, github_limit_text() or "Neueste Version konnte nicht ermittelt werden.", None
    req = urllib.request.Request(release["tarball_url"], headers={"User-Agent": "Pi-Setup-Install-Run"})
    # Netz-/Downloadfehler (auch ein abgerissener Download: IncompleteRead ist
    # kein OSError) als normales Ergebnis ohne Hash zurueckgeben - der
    # Aufrufer unterscheidet daran "install.sh lief nicht" von "install.sh
    # ist fehlgeschlagen" (siehe _run_auto_install_sh_locked()).
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            archive_data = resp.read()
    except (urllib.error.URLError, OSError, http.client.HTTPException) as e:
        return False, f"Herunterladen fehlgeschlagen: {_github_fehlertext(e)}", None
    with tempfile.TemporaryDirectory() as tmpdir:
        try:
            with tarfile.open(fileobj=io.BytesIO(archive_data), mode="r:gz") as tar:
                tar.extractall(path=tmpdir, filter="data")
        except (tarfile.TarError, EOFError, OSError) as e:
            return False, f"Heruntergeladenes Archiv ist unvollständig oder beschädigt: {e}", None
        entries = os.listdir(tmpdir)
        if len(entries) != 1:
            return False, "Unerwarteter Archivinhalt (GitHub-Tarball-Struktur hat sich geaendert).", None
        src_root = os.path.join(tmpdir, entries[0])
        script = os.path.join(src_root, install_script_path)
        if not os.path.isfile(script):
            return False, f"Installationsskript nicht gefunden ({install_script_path}).", None
        with open(script, "rb") as f:
            script_hash = hashlib.sha256(f.read()).hexdigest()
        # Kann je nach App mehrere Minuten dauern (apt-get, Kamera-Setup
        # usw.) - grosszuegiges Timeout, damit ein echter Haenger trotzdem
        # irgendwann als Fehler zurueckkommt statt den Thread fuer immer zu
        # blockieren.
        markiere_auto_neustart(["alle"])
        result = subprocess.run(["bash", script], cwd=src_root, capture_output=True, text=True, timeout=1800)
        markiere_auto_neustart(["alle"])
        # install.sh aktualisiert auch Pakete - auch nach einem Fehlschlag.
        starte_system_check()
        if result.returncode == 0:
            return True, f"{label}: install.sh wurde erfolgreich ausgefuehrt.", script_hash
        fehlerausgabe = (result.stderr or result.stdout or "").strip()[-800:]
        # Hash auch bei Fehlschlag: zeigt dem Aufrufer, dass install.sh selbst
        # lief (geschrieben wird er nur bei Erfolg, siehe "ok and hash").
        return False, f"install.sh fehlgeschlagen (Exit-Code {result.returncode}): {fehlerausgabe}", script_hash


def _run_companion_install_in_background(companion):
    app_id = companion["app_id"]
    try:
        ok, detail, install_sh_hash = _download_and_run_install_script(
            companion["github_repo"], companion.get("install_script_path", "setup/install.sh"), companion["label"])
        if ok and install_sh_hash:
            _write_installed_install_sh_hash(app_id, install_sh_hash)
        _companion_install_state(app_id).update(done=True, ok=ok, detail=detail)
    except subprocess.TimeoutExpired:
        _companion_install_state(app_id).update(
            done=True, ok=False, detail="Installation hat zu lange gedauert (Timeout).")
    except Exception as e:
        _companion_install_state(app_id).update(done=True, ok=False, detail=f"Unerwarteter Fehler: {e}")


def _run_install_script_in_background(app):
    """Fuehrt install.sh der App SELBST erneut aus (die App ist hier -
    anders als bei _run_companion_install_in_background - schon registriert).
    Fuer Aenderungen, die ausschliesslich install.sh selbst betreffen und
    deshalb nie per normalem Update (perform_update(), kopiert nur die
    Dateien aus 'update.file_map') uebernommen werden: Boot-Bildschirm
    (/etc/issue), apps.d/<id>.json-Descriptor-Felder, der gemeinsame
    Portal-Code selbst (siehe Warnhinweis in perform_update()). Nutzt
    bewusst UPDATE_STATE/_update_state() statt eines eigenen State-Speichers -
    anders als bei einer noch unregistrierten Partner-App blockt die GET
    /update/status/<id>-Route hier nichts, die App ist ja schon in apps.d/
    vorhanden."""
    app_id = app["id"]
    try:
        # install.sh der INSTALLIERTEN Version - dagegen vergleicht auch
        # install_sh_out_of_sync(). Frueher immer das neueste Release; stand
        # eine neuere Version schon bereit, passten Setup und Programmdateien
        # danach nicht zusammen. Nicht gefunden (z. B. lokal gebaute
        # Version ohne Release) -> wie bisher das neueste.
        version = app_version(app)
        release = fetch_release_by_tag(app, version) if version != "?" else None
        ok, detail, install_sh_hash = _download_and_run_install_script(
            app["update"]["github_repo"], app.get("install_script_path", "setup/install.sh"), app["label"],
            release=release)
        if ok and install_sh_hash:
            _write_installed_install_sh_hash(app_id, install_sh_hash)
        _set_update_state(app_id, done=True, ok=ok, detail=detail)
    except subprocess.TimeoutExpired:
        _set_update_state(app_id, done=True, ok=False, detail="Ausführung hat zu lange gedauert (Timeout).")
    except Exception as e:
        _set_update_state(app_id, done=True, ok=False, detail=f"Unerwarteter Fehler: {e}")


# --------------------------------------------------------------------------
# Systemupdates (nur Raspberry Pi, seit v1.8.30)
#
# unattended-upgrades (install.sh der Apps) holt nur Debian-Sicherheitsupdates.
# Kernel, Firmware und Kamera kamen bisher nur mit einem install.sh-Lauf. Hier
# laesst sich ein volles Upgrade von Hand starten. Bewusst NICHT automatisch:
# ein neuer Kernel oder Kamera-Stack kann die Kamera lahmlegen.
# --------------------------------------------------------------------------

SYSTEM_KEY = "_system"  # Pseudo-ID fuer /update/status/ und die Update-Sperre
SYSTEM_WHAT = "Systemupdates"
SYSTEM_PAKETE_PATH = os.path.join(STATE_DIR, "system_pakete.json")
SYSTEM_LAUF_PATH = os.path.join(STATE_DIR, "system_lauf.json")
APT_LISTEN_DIR = "/var/lib/apt/lists"
DPKG_LOG = "/var/log/dpkg.log"
MODULES_DIR = "/lib/modules"
REBOOT_REQUIRED_PATH = "/run/reboot-required"
BOOT_DIR = "/boot/firmware"
SYSTEM_MIN_FREI = 500 * 1024 * 1024
SYSTEM_MIN_FREI_BOOT = 100 * 1024 * 1024
SYSTEM_PRUEFUNG_ALLE_S = 20 * 3600
SYSTEM_PRUEFUNG_ABSTAND_S = 60  # hoechstens so oft vom Seitenaufruf aus starten
APT_LISTEN_MAX_ALTER_S = 7 * 86400
# So lange darf zwischen Knopfdruck und Sperre des eigentlichen Laufs vergehen.
SYSTEM_START_FRIST_S = 60
# Wie install.sh der Apps: auf andere apt-Laeufe warten, eigene Configs behalten.
APT_OPTIONEN = ["-o", "DPkg::Lock::Timeout=600", "-o", "Dpkg::Options::=--force-confdef",
                "-o", "Dpkg::Options::=--force-confold"]
# --with-new-pkgs: ein neuer Kernel ist ein NEUES Paket, ohne die Option haelt
# apt-get ihn zurueck. Entfernt wird bei "upgrade" nie etwas (anders als bei
# full-upgrade) - braucht ein Update das, bleibt es "zurueckgehalten".
APT_UPGRADE = ["--with-new-pkgs", "upgrade"]
KAMERA_PAKET_RE = re.compile(r"^(rpicam|librpicam|libcamera|libpisp)")
KERNEL_PAKET_RE = re.compile(r"^(linux-|raspi-firmware|rpi-eeprom|firmware-)")
_SYSTEM_START_LOCK = threading.Lock()


def _lese_json_dict(pfad):
    try:
        with open(pfad) as f:
            daten = json.load(f)
    except (OSError, ValueError):
        return {}
    return daten if isinstance(daten, dict) else {}


def _schreibe_json_atomar(pfad, daten):
    os.makedirs(os.path.dirname(pfad), exist_ok=True)
    tmp = pfad + ".tmp"
    with open(tmp, "w") as f:
        json.dump(daten, f)
    os.replace(tmp, pfad)


def _apt(args, timeout=None):
    """Ruft apt-get/dpkg auf, ohne Rueckfragen und mit englischer Ausgabe
    (wird ausgewertet). Liefert (ok, Ausgabe)."""
    env = dict(os.environ, DEBIAN_FRONTEND="noninteractive", APT_LISTCHANGES_FRONTEND="none", LC_ALL="C")
    env.setdefault("PATH", "/usr/sbin:/usr/bin:/sbin:/bin")
    try:
        erg = subprocess.run(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True, errors="replace", env=env, timeout=timeout)
    except subprocess.TimeoutExpired:
        return False, f"{args[0]} hat zu lange gedauert (Timeout)."
    except OSError as e:
        return False, str(e)
    return erg.returncode == 0, erg.stdout


def parse_apt_simulation(text):
    """Wertet "apt-get -s upgrade" (LC_ALL=C) aus: ([{name, alt, neu}], [zurueckgehalten])."""
    pakete, gehalten, im_block = [], [], False
    for zeile in text.splitlines():
        if im_block and zeile.startswith("  "):
            gehalten += zeile.split()
            continue
        im_block = "have been kept back" in zeile
        m = re.match(r"^Inst (\S+)(?: \[([^\]]*)\])? \((\S+)", zeile)
        if m:
            pakete.append({"name": m.group(1), "alt": m.group(2) or "", "neu": m.group(3)})
    return pakete, gehalten


def pruefe_systempakete(listen_holen=False):
    """Ermittelt die wartenden Pakete und merkt sie fuer die Karte. Die
    Simulation dauert auf dem Pi einige Sekunden - deshalb nie beim
    Seitenaufruf. Bei einem Fehler bleibt der alte Stand mit Hinweis."""
    fehler = None
    if listen_holen:
        ok, ausgabe = _apt(["apt-get", *APT_OPTIONEN, "update"], timeout=1200)
        if not ok:
            fehler = "Paketlisten konnten nicht geladen werden: " + ausgabe.strip()[-300:]
    # Zeitpunkt VOR der Simulation: Aendert sich waehrenddessen ein Paket, gilt
    # das Ergebnis gleich wieder als veraltet (siehe paketstand_veraltet()).
    beginn = time.time()
    ok, ausgabe = _apt(["apt-get", "-s", *APT_UPGRADE], timeout=300)
    stand = _lese_json_dict(SYSTEM_PAKETE_PATH)
    if ok:
        pakete, gehalten = parse_apt_simulation(ausgabe)
        stand.update(pakete=pakete, gehalten=gehalten)
    else:
        fehler = "Paketstand konnte nicht ermittelt werden: " + ausgabe.strip()[-300:]
        if paketstand_veraltet(stand):  # alte Listen waeren falsch, nicht nur alt
            stand.pop("pakete", None)
            stand.pop("gehalten", None)
    stand.update(geprueft=beginn, fehler=fehler)
    _schreibe_json_atomar(SYSTEM_PAKETE_PATH, stand)
    return stand


def paketstand_veraltet(stand):
    """True, wenn seit der letzten Pruefung Pakete geaendert wurden (install.sh,
    unattended-upgrades, apt per SSH) - die gemerkte Liste stimmt dann nicht
    mehr. Eine Aenderung "in der Zukunft" (Uhr war verstellt) zaehlt nicht,
    sonst bliebe die Karte dauerhaft auf "wird neu geprueft"."""
    geprueft = stand.get("geprueft")
    if not isinstance(geprueft, (int, float)):
        return False
    try:
        return geprueft < os.path.getmtime(DPKG_LOG) <= time.time()
    except OSError:
        return False


def run_system_check():
    """CLI --system-check (nachts, siehe starte_system_check())."""
    try:
        alter = time.time() - os.path.getmtime(APT_LISTEN_DIR)
    except OSError:
        alter = APT_LISTEN_MAX_ALTER_S + 1
    stand = pruefe_systempakete(listen_holen=alter > APT_LISTEN_MAX_ALTER_S)
    print(f"Systemupdates: {len(stand.get('pakete') or [])} wartend, "
          f"{len(stand.get('gehalten') or [])} zurueckgehalten. {stand.get('fehler') or ''}", file=sys.stderr)


def _systemd_run(unit, option):
    """Startet dieses Skript als eigene transiente Einheit: ein Neustart des
    Portals (Selbst-Update, needrestart nach dem Upgrade) bricht sie nicht ab.
    Liefert None oder den Fehlertext."""
    try:
        erg = subprocess.run(["systemd-run", "--no-block", "--collect", f"--unit={unit}",
                              sys.executable, os.path.abspath(__file__), option],
                             capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.TimeoutExpired) as e:
        return str(e)
    return None if erg.returncode == 0 else (erg.stderr or erg.stdout or "unbekannter Fehler").strip()[-300:]


def starte_system_check(nur_wenn_unbekannt=False):
    """Paketstand im Hintergrund ermitteln: hoechstens etwa einmal am Tag oder
    wenn sich seitdem Pakete geaendert haben."""
    if not IS_PI:
        return
    stand = _lese_json_dict(SYSTEM_PAKETE_PATH)
    geprueft = stand.get("geprueft")
    if (geprueft and not paketstand_veraltet(stand)
            and (nur_wenn_unbekannt or time.time() - geprueft < SYSTEM_PRUEFUNG_ALLE_S)):
        return
    fehler = _systemd_run("setup-portal-paketcheck", "--system-check")
    if fehler:
        print(f"Paketcheck konnte nicht gestartet werden: {fehler}", file=sys.stderr)


_paketcheck_versucht = float("-inf")


def _paketcheck_vom_seitenaufruf():
    """Startet die Pruefung hoechstens einmal pro SYSTEM_PRUEFUNG_ABSTAND_S und
    nie waehrend eines Updates (dessen Pakete aendern sich ja gerade noch)."""
    global _paketcheck_versucht
    with _SYSTEM_START_LOCK:
        if (update_lock_info() is not None
                or time.monotonic() - _paketcheck_versucht < SYSTEM_PRUEFUNG_ABSTAND_S):
            return
        _paketcheck_versucht = time.monotonic()
    starte_system_check()


def system_lauf_status():
    """Stand des letzten/laufenden Upgrades im Format von UPDATE_STATE. Steht
    es auf "laeuft", obwohl niemand mehr die Sperre haelt, wurde es
    abgebrochen (Stromausfall, Neustart)."""
    lauf = _lese_json_dict(SYSTEM_LAUF_PATH)
    if not lauf:
        return {"done": True, "ok": None, "detail": None}
    if lauf.get("done") is False:
        info = update_lock_info()
        gestartet = lauf.get("started_at") or 0
        if (info is None or info.get("state_key") != SYSTEM_KEY) and time.time() - gestartet > SYSTEM_START_FRIST_S:
            # Der Lauf kann zwischen den beiden Abfragen fertig geworden sein.
            lauf = _lese_json_dict(SYSTEM_LAUF_PATH)
            if lauf.get("done") is False:
                lauf.update(done=True, ok=False, finished_at=gestartet, progress=None,
                            detail="Der Vorgang wurde unterbrochen (Neustart oder Stromausfall?). Bitte noch "
                                   "einmal starten, Angefangenes wird dabei zuerst abgeschlossen.")
    return lauf


def _set_system_lauf(**felder):
    lauf = _lese_json_dict(SYSTEM_LAUF_PATH)
    lauf.update(felder)
    _schreibe_json_atomar(SYSTEM_LAUF_PATH, lauf)


def _system_platz_fehler():
    for pfad, minimum in (("/", SYSTEM_MIN_FREI), (BOOT_DIR, SYSTEM_MIN_FREI_BOOT)):
        try:
            frei = shutil.disk_usage(pfad).free
        except OSError:
            continue
        if frei < minimum:
            return (f"Zu wenig freier Speicherplatz auf {pfad}: {frei // 1048576} MB frei, "
                    f"mindestens {minimum // 1048576} MB nötig.")
    return None


def start_system_upgrade():
    """Knopf "Alle Pakete aktualisieren". Liefert (True, None) oder
    (False, Fehlertext)."""
    with _SYSTEM_START_LOCK:  # Doppeltippen
        if update_lock_holder():
            return False, busy_message()
        if system_lauf_status().get("done") is False:
            return False, "Die Systemupdates werden gerade schon gestartet."
        for app in load_apps():
            if app_is_busy(app):
                return False, f"{app['label']} arbeitet gerade (z. B. Tür offen). Bitte danach erneut versuchen."
        fehler = _system_platz_fehler()
        if fehler:
            return False, fehler
        _schreibe_json_atomar(SYSTEM_LAUF_PATH, {
            "done": False, "ok": None, "detail": None, "progress": "Wird gestartet …",
            "what": SYSTEM_WHAT, "started_at": time.time(), "finished_at": None})
        # Der Unit-Name passt absichtlich auf "setup-portal-install-*": darauf
        # achten die systemneustart.py der Apps schon heute.
        fehler = _systemd_run("setup-portal-install-systemupdates", "--system-upgrade")
        if fehler:
            fehler = f"Konnte nicht gestartet werden: {fehler}"
            _set_system_lauf(done=True, ok=False, detail=fehler, finished_at=time.time())
            return False, fehler
        return True, None


def run_system_upgrade():
    """CLI --system-upgrade, gestartet von start_system_upgrade()."""
    lock = acquire_update_lock_waiting(SYSTEM_WHAT, 30, SYSTEM_KEY)
    if not lock:
        _set_system_lauf(done=True, ok=False, detail=busy_message(), finished_at=time.time())
        return False
    with lock:
        try:
            ok, detail = _system_upgrade_locked()
        except Exception as e:
            ok, detail = False, f"Unerwarteter Fehler: {e}"
        _set_system_lauf(done=True, ok=ok, detail=detail, progress=None, finished_at=time.time())
    print(f"{SYSTEM_WHAT}: {'ok' if ok else 'FEHLER'}: {detail}", file=sys.stderr)
    return ok


def _system_upgrade_locked():
    def fehlschlag(was, ausgabe):
        return False, f"{was} fehlgeschlagen:\n{ausgabe.strip()[-800:]}"

    # Rest eines abgebrochenen Laufs zuerst abschliessen, sonst verweigert apt alles.
    _set_system_lauf(progress="Paketverwaltung wird geprüft …")
    # Nur bei Bedarf: "dpkg --configure" wartet nicht auf einen anderen apt-Lauf.
    ok, ausgabe = _apt(["dpkg", "--audit"], timeout=120)
    if not ok or ausgabe.strip():
        ok, ausgabe = _apt(["dpkg", "--force-confdef", "--force-confold", "--configure", "-a"])
    if not ok:
        return fehlschlag("Prüfen der Paketverwaltung (dpkg --configure -a)", ausgabe)
    _set_system_lauf(progress="Paketlisten werden geladen …")
    ok, ausgabe = _apt(["apt-get", *APT_OPTIONEN, "update"], timeout=1200)
    if not ok:
        return fehlschlag("Laden der Paketlisten", ausgabe)
    stand = pruefe_systempakete()
    if stand.get("fehler"):
        return False, stand["fehler"]
    anzahl = len(stand["pakete"])
    if not anzahl:
        return True, "Keine Updates zu installieren." + _gehalten_satz(stand)
    # Getrennt herunterladen: das darf per Timeout abbrechen, das Installieren
    # danach nie - ein mittendrin beendetes dpkg hinterlaesst halbe Pakete.
    _set_system_lauf(progress=f"{anzahl} Pakete werden heruntergeladen …")
    ok, ausgabe = _apt(["apt-get", *APT_OPTIONEN, "-y", "--download-only", *APT_UPGRADE], timeout=2400)
    if not ok:
        return fehlschlag("Herunterladen", ausgabe)
    _set_system_lauf(progress=f"{anzahl} Pakete werden installiert … Bitte nicht den Strom trennen.")
    # Startet das Upgrade App-Dienste neu, darf sich kein Passwort-Reset-Fenster oeffnen.
    markiere_auto_neustart(["alle"])
    ok, ausgabe = _apt(["apt-get", *APT_OPTIONEN, "-y", *APT_UPGRADE])
    markiere_auto_neustart(["alle"])
    _set_system_lauf(progress="Ergebnis wird geprüft …")
    stand = pruefe_systempakete()
    if not ok:
        return fehlschlag("Installieren", ausgabe)
    grund = system_neustart_grund()
    return True, (f"{anzahl} {'Paket' if anzahl == 1 else 'Pakete'} aktualisiert."
                  + (f" Neustart nötig: {grund}." if grund else "") + _gehalten_satz(stand))


def _gehalten_satz(stand):
    n = len(stand.get("gehalten") or [])
    return f" {n} {'Paket' if n == 1 else 'Pakete'} zurückgehalten, siehe Karte „Systemupdates“." if n else ""


def _kernel_veraltet():
    """Wie kernel_veraltet() in systemneustart.py der Apps: gibt es zur
    laufenden Kernel-Variante einen neueren installierten Kernel?"""
    zerlegen = lambda name: re.match(r"^(\d+(?:\.\d+)*)(.*)$", name)
    zahlen = lambda version: [int(t) for t in version.split(".")]
    laufend = zerlegen(os.uname().release)
    if not laufend:
        return False
    for pfad in glob.glob(os.path.join(MODULES_DIR, "*")):
        t = zerlegen(os.path.basename(pfad))
        if t and t.group(2) == laufend.group(2) and zahlen(t.group(1)) > zahlen(laufend.group(1)):
            return True
    return False


def system_neustart_grund():
    if _kernel_veraltet():
        return "neuer Kernel"
    if os.path.exists(REBOOT_REQUIRED_PATH):
        return "Systemupdate"
    return None


def _paket_liste_html(eintraege):
    """eintraege: [(name, Zusatztext)] - Kernel und Kamera zuerst und markiert."""
    def rang(name):
        return 0 if KAMERA_PAKET_RE.match(name) else 1 if KERNEL_PAKET_RE.match(name) else 2
    marken = {0: " " + _version_pill("Kamera", "warn"), 1: " " + _version_pill("Kernel/Firmware", "warn"), 2: ""}
    return '<ul class="small" style="padding-left:1.2rem; overflow-wrap:anywhere;">' + "".join(
        f'<li>{html.escape(name)}{marken[rang(name)]}'
        + (f'<br><span class="muted">{html.escape(zusatz)}</span>' if zusatz else "") + "</li>"
        for name, zusatz in sorted(eintraege, key=lambda e: (rang(e[0]), e[0]))) + "</ul>"


def render_system_card(apps):
    """Karte "Systemupdates". Bewusst unauffaellig (seit v1.8.31): Wartende oder
    zurueckgehaltene Pakete sind kein Problem, um das sich ein Kunde kuemmern
    muss. Knopf und Listen stecken deshalb hinter "Fuer Fortgeschrittene"."""
    if not IS_PI:
        return ""
    stand = _lese_json_dict(SYSTEM_PAKETE_PATH)
    veraltet = paketstand_veraltet(stand)
    wartet = veraltet or not stand.get("geprueft")
    if wartet:
        _paketcheck_vom_seitenaufruf()
    # Veraltete Listen gar nicht erst zeigen: Direkt nach einem Update standen
    # hier sonst noch die gerade installierten Pakete (2026-12-30).
    pakete, gehalten = ([], []) if veraltet else (stand.get("pakete") or [], stand.get("gehalten") or [])
    zeit = lambda ts: time.strftime("%d.%m.%Y %H:%M", time.localtime(ts))
    if wartet:
        pill = _version_pill("wird geprüft …", "stale")
    elif "pakete" not in stand:
        pill = _version_pill("noch nicht geprüft", "stale")
    elif pakete:
        pill = _version_pill(f"{len(pakete)} optionale Updates" if len(pakete) > 1 else "1 optionales Update", "stale")
    else:
        pill = _version_pill("aktuell", "ok")
    teile = []
    if wartet:
        teile.append('<span id="system-wartet">Der Paketstand wird gerade neu ermittelt …</span>')
    elif stand.get("geprueft"):
        teile.append(f"Zuletzt geprüft: {zeit(stand['geprueft'])}")
    try:
        teile.append(f"Letzte Paketänderung: {zeit(os.path.getmtime(DPKG_LOG))}")
    except OSError:
        pass
    grund = system_neustart_grund()
    teile.append(f"Neustart nötig: <strong>{'ja, ' + grund if grund else 'nein'}</strong>")
    fehler = (f'<div class="msg warn small">ℹ️ {html.escape(stand["fehler"])}</div>' if stand.get("fehler") else "")
    listen = ""
    if pakete:
        listen += (f'<details class="more"><summary>Wartende Pakete ({len(pakete)})</summary>'
                   + _paket_liste_html([(p["name"], f'{p["alt"]} → {p["neu"]}' if p["alt"] else f'neu: {p["neu"]}')
                                        for p in pakete]) + "</details>")
    if gehalten:
        listen += (f'<details class="more"><summary>Zurückgehalten ({len(gehalten)})</summary>'
                   '<p class="muted small">Kein Fehler: Diese Updates würden ein anderes Paket entfernen oder '
                   'ersetzen. Das macht der Knopf absichtlich nicht.</p>'
                   + _paket_liste_html([(n, "") for n in gehalten]) + "</details>")
    # Mit HonigBox auf dem Pi steuert sie den Neustart, BeeTown zeigt dann nur einen Hinweis.
    ids = {a["id"]: a for a in apps}
    app = ids.get("honigbox") or ids.get("imkerei")
    wo = (f'<p class="muted small">Automatischer Neustart: einstellbar in {html.escape(app["label"])} '
          'unter Einstellungen → Systemupdates.</p>' if app else "")
    return f"""
<div class="msg app-section" id="system-karte">
<h2>🛡️ Systemupdates</h2>
<div class="ver-line">Raspberry Pi {pill}</div>
<p class="small">{"<br>".join(teile)}</p>
<p class="muted small">Sicherheitsupdates kommen automatisch einmal pro Woche.{'' if grund else ' Hier ist nichts zu tun.'}</p>
{wo}
<details class="more">
<summary>Für Fortgeschrittene</summary>
<p class="muted small">Normalerweise nicht nötig. Der Knopf aktualisiert auch Kernel, Firmware und
Kamera-Software. Das lässt sich nicht rückgängig machen, deshalb vorher am besten ein Abbild der SD-Karte anlegen.</p>
{fehler}
{listen}
<button type="button" class="btn-small btn-quiet" style="margin-top:.9rem;" onclick="return startSystemUpgrade()">⬇ Alle Pakete aktualisieren</button>
</details>
</div>"""


def _version_pill(text, kind):
    """Kleine Status-Marke neben der installierten Version (kind: ok/warn/err)."""
    return f'<span class="pill pill-{kind}">{html.escape(text)}</span>'


def render_update_card(app):
    """Eine Karte pro App. Aufbau seit v1.8.17 (vorher: viele rote Buttons
    und Hinweise gleichzeitig, schwer zu ueberblicken): oben Version +
    Status, darunter genau die EINE Aktion, die gerade sinnvoll ist (Update
    bzw. Setup nachholen). Rot nur noch fuer echte Fehler. Alles Seltene
    (Automatik, Versionswechsel, Komplett-Lauf, Verlauf) steckt eingeklappt
    unter "Weitere Optionen". Gibt (html, neue Version oder None) zurueck -
    render_update_overview() baut daraus die Zusammenfassung oben."""
    app_id = app["id"]
    current = app_version(app)
    all_releases = fetch_all_releases(app)
    release = neuestes_release(all_releases)
    stand = _github_alter_stand(_releases_url(app))
    auto_update_on = get_auto_update(app_id)
    auto_install_sh_on = get_auto_install_sh(app_id)
    update_tag = None
    blocks = []

    if release is None and github_limit_bis():
        pill = _version_pill("GitHub-Limit erreicht", "warn")
        blocks.append(f'<p class="muted small">{html.escape(github_limit_kurz())}</p>')
    elif release is None:
        pill = _version_pill("GitHub nicht erreichbar", "err")
        blocks.append('<p class="muted small">Neueste Version konnte nicht abgerufen werden - '
                      'hat das Gerät Internet? Seite später neu laden.</p>')
    else:
        latest = release["tag"]
        if parse_version(latest) > parse_version(current):
            update_tag = latest
            pill = _version_pill(f"{latest} verfügbar", "warn")
            if release["notes"]:
                blocks.append(f'<details class="notes"><summary>Was ist neu in {html.escape(latest)}?</summary>'
                              f'<div class="notes-text">{html.escape(release["notes"])}</div></details>')
            blocks.append(f'<form onsubmit="return startUpdate(\'{app_id}\', \'{latest}\')">'
                          f'<button type="submit">⬇ Auf {html.escape(latest)} aktualisieren</button></form>')
            hints = []
            if auto_update_on:
                due_at, urgent = auto_update_due(app, current, all_releases or [release])
                if urgent:
                    hints.append("Dringendes Update - kommt beim nächsten nächtlichen Check automatisch.")
                elif due_at is not None:
                    hints.append("Kommt sonst automatisch, frühestens in der Nacht nach dem "
                                 + time.strftime("%d.%m.", time.localtime(max(due_at, time.time())))
                                 + " (Updates werden gestaffelt verteilt).")
            # install.sh aendert sich mit: ein normales Update kopiert es nicht
            # mit (siehe perform_update()). Kein gespeicherter Vergleichswert
            # zaehlt bewusst als "geaendert", siehe install_sh_changed().
            if install_sh_changed(app, latest):
                hints.append("Diese Version ändert auch das Setup (install.sh). "
                             + ("Es läuft beim Update gleich mit (dauert 1–2 Minuten länger)."
                                if auto_install_sh_on else
                                "Nach dem Update unter „Weitere Optionen“ einmal komplett aktualisieren."))
            if hints:
                blocks.append(f'<p class="muted small">{"<br>".join(html.escape(h) for h in hints)}</p>')
        else:
            if install_sh_out_of_sync(app):
                pill = _version_pill("Setup unvollständig", "warn")
                blocks.append(
                    '<div class="msg warn small">Die Version ist aktuell, aber das zugehörige Setup '
                    '(install.sh: Pakete, Zeitpläne, Dienste) lief danach noch nicht. '
                    + ("Das passiert heute Nacht automatisch - oder jetzt sofort:"
                       if auto_install_sh_on else "Bitte jetzt nachholen:")
                    + '</div>'
                    f'<button type="button" onclick="return startInstallRun(\'{app_id}\')">🔄 Setup jetzt nachholen</button>')
            else:
                pill = _stand_pill("aktuell", stand)

    hinweis = auto_update_hinweis(app)
    if hinweis:
        blocks.insert(0, f'<div class="msg ok small">{html.escape(hinweis)}</div>')

    last_auto_install = read_update_check_state(app).get("auto_install") or {}
    if last_auto_install.get("detail") and not last_auto_install.get("ok"):
        blocks.append(
            f'<div class="msg err small">❌ Automatischer Komplett-Lauf '
            f'({html.escape(last_auto_install.get("at") or "")}) fehlgeschlagen: '
            f'{html.escape(last_auto_install["detail"])}<br>Die Automatik dafür ist deshalb aus - '
            'nach Klärung unter „Weitere Optionen“ wieder einschalten.</div>')

    # --- Weitere Optionen (eingeklappt) ---
    if all_releases:
        version_options = "".join(
            f'<option value="{html.escape(r["tag"])}"'
            f'{" selected" if r["tag"] == current else ""}'
            f'{" data-older=1" if parse_version(r["tag"]) < parse_version(current) else ""}>'
            f'{html.escape(r["tag"])}{" (installiert)" if r["tag"] == current else ""}</option>'
            for r in all_releases
        )
    else:
        version_options = '<option value="">– keine Versionen abrufbar –</option>'
    changelog_items = "".join(
        f'<div class="changelog-item"><strong>{html.escape(r["tag"])}</strong>'
        + (f' <span class="muted">· {html.escape(r["published_at"][:10])}</span>' if r.get("published_at") else "")
        + f'<div class="notes-text muted">{html.escape(r["notes"])}</div></div>'
        for r in all_releases if r.get("notes")
    )
    auto_install_ok_line = ""
    if last_auto_install.get("detail") and last_auto_install.get("ok"):
        auto_install_ok_line = (f'<p class="muted small">Letzter automatischer Komplett-Lauf: '
                                f'{html.escape(last_auto_install.get("at") or "")} ✅</p>')

    more = f"""
<details class="more">
<summary>Weitere Optionen</summary>

<h3>Automatik</h3>
<form method="post" action="/update/settings/{app_id}">
  <label class="check"><input type="checkbox" name="auto_update" value="1" {"checked" if auto_update_on else ""}>
    Neue Versionen automatisch installieren (nachts)</label>
  <label class="check"><input type="checkbox" name="auto_install_sh" value="1" {"checked" if auto_install_sh_on else ""}>
    Geändertes Setup (install.sh) automatisch nachholen</label>
  <button type="submit" class="btn-small btn-quiet">Einstellung speichern</button>
</form>
{auto_install_ok_line}

<h3>Andere Version installieren</h3>
<p class="muted small">Bei einem Rückschritt werden automatische Updates ausgeschaltet.</p>
<form onsubmit="return startVersionSwitch(this, '{app_id}')">
  <select name="tag" data-app-id="{app_id}" data-current="{html.escape(current)}" onchange="updateVersionSwitchButton(this, '{app_id}')">
    {version_options}
  </select>
  <button type="submit" class="btn-small btn-quiet" id="version-switch-btn-{app_id}">Version installieren</button>
</form>

<h3>Komplett neu einrichten</h3>
<p class="muted small">Ein normales Update kopiert nur die App-Dateien. Das hier lädt die neueste Version
von GitHub und führt ihr <code>install.sh</code> aus (Pakete, Dienste, Zeitpläne) - ohne SSH.</p>
<button type="button" class="btn-small btn-quiet" onclick="return startInstallRun('{app_id}')">🔄 Komplett von GitHub aktualisieren</button>
{f'<h3>Änderungsverlauf</h3>{changelog_items}' if changelog_items else ''}
</details>"""

    card = f"""
<div class="msg app-section">
<h2>{app['emoji']} {html.escape(app['label'])}</h2>
<div class="ver-line">Installiert: <strong>{html.escape(current)}</strong> {pill}</div>
{''.join(blocks)}
{more}
</div>"""
    return card, update_tag


def render_self_update_card():
    """Karte fuer das Portal selbst. Vergleicht seit v1.8.17 live mit GitHub
    wie die App-Karten - vorher stand hier nur das gespeicherte Ergebnis des
    letzten Checks, und das sagte z. B. "bereits die neueste Version
    (v1.8.14)", obwohl inzwischen v1.8.16 erschienen war. Das gespeicherte
    Ergebnis erscheint nur noch, wenn es etwas Eigenes sagt (Fehler,
    aufgeschoben)."""
    release = _fetch_latest_release_for_repo(SELF_UPDATE_GITHUB_REPO)
    action = ""
    if release is None and github_limit_bis():
        pill_kind = "warn"
        pill = _version_pill("GitHub-Limit erreicht", "warn")
        action = f'<p class="muted small">{html.escape(github_limit_kurz())}</p>'
    elif release is None:
        pill_kind = "err"
        pill = _version_pill("GitHub nicht erreichbar", "err")
    elif parse_version(release["tag"]) > parse_version(PORTAL_VERSION):
        pill_kind = "warn"
        pill = _version_pill(f'{release["tag"]} verfügbar', "warn")
        action = ('<p class="muted small">Kommt heute Nacht um 02:30 automatisch.</p>'
                  f'<button type="button" onclick="return startSelfUpdateCheck()">⬇ Jetzt auf '
                  f'{html.escape(release["tag"])} aktualisieren</button>')
    else:
        pill_kind = "ok"
        pill = _stand_pill("aktuell", _github_alter_stand(
            f"https://api.github.com/repos/{SELF_UPDATE_GITHUB_REPO}/releases/latest"))
    state = read_self_update_check_state()
    status_line = ""
    # Nur solange noch etwas aussteht - ist das Portal aktuell, ist ein alter
    # Fehlschlag/Aufschub erledigt. Gelb statt rot: meist nur "aufgeschoben".
    # Bei angezeigter Sperre nicht noch einmal dasselbe als "Letzte Pruefung"
    # (stand doppelt da, wenn "Jetzt pruefen" in die Sperre lief).
    limit_angezeigt = release is None and github_limit_bis()
    if (pill_kind != "ok" and not limit_angezeigt and state.get("done") and state.get("detail")
            and not state.get("ok")):
        when = f' ({html.escape(state["at"])})' if state.get("at") else ""
        status_line = f'<div class="msg warn small">ℹ️ Letzte Prüfung{when}: {html.escape(state["detail"])}</div>'
    return f"""
<div class="msg app-section">
<h2>🔧 BeeTown Setup-Portal</h2>
<div class="ver-line">Installiert: <strong>v{PORTAL_VERSION}</strong> {pill}</div>
{action}
{status_line}
<details class="more">
<summary>Weitere Optionen</summary>
<p class="muted small">Das Portal aktualisiert sich jede Nacht um 02:30 selbst aus den GitHub-Releases von
<code>{html.escape(SELF_UPDATE_GITHUB_REPO)}</code> - unabhängig von den Apps.</p>
<button type="button" class="btn-small btn-quiet" onclick="return startSelfUpdateCheck()">🔄 Jetzt auf neue Version prüfen</button>
</details>
</div>"""


# Wie lange das Ergebnis des letzten Web-Vorgangs oben auf /update stehen bleibt.
LAST_RESULT_SHOW_S = 24 * 3600

LONG_RUNNING_HINT = ("Das dauert ungewöhnlich lange. Falls sich nichts mehr tut, hängt vermutlich "
                     "etwas - ein Neustart des Geräts beendet den Vorgang und gibt alles wieder frei.")

REBOOT_BUTTON = """<form method="post" action="/system/reboot?force=1" onsubmit="return confirm('Pi jetzt neu starten? Der laufende Vorgang wird dabei abgebrochen.');">
  <button type="submit" class="btn-danger btn-small">🔄 Pi neu starten</button>
</form>"""


def _js_literal(value):
    """Wert sicher in ein <script> einbetten."""
    return json.dumps(value).replace("</", "<\\/")


def render_run_status():
    """Kopf der Update-Seite: Laeuft gerade ein Web-Vorgang, oeffnet die Seite
    dessen Fortschrittsdialog wieder (Browser war zu, anderes Geraet, Seite
    neu geladen). Laeuft etwas anderes (naechtlicher Lauf, Selbst-Update),
    steht ein Hinweis da und die Seite laedt neu, sobald es fertig ist. Sonst
    das Ergebnis des letzten Vorgangs (bis LAST_RESULT_SHOW_S). Gibt
    (html, js) zurueck - js laeuft am Ende der Seite."""
    info = update_lock_info()
    if info is not None:
        key = info.get("state_key")
        zustand = system_lauf_status() if key == SYSTEM_KEY else _update_state(key) if key else {}
        if zustand.get("done") is False:
            what = info.get("what") or "Vorgang"
            return "", f"resumeJob({_js_literal(key)}, {_js_literal(what)});"
        elapsed = update_lock_elapsed_s(info)
        long_hint = (f'<p>⚠️ {LONG_RUNNING_HINT}</p>' + (REBOOT_BUTTON if IS_PI else "")
                     if elapsed is not None and elapsed >= LONG_RUNNING_S else "")
        html_block = (
            '<div class="msg" id="lock-banner">'
            f'<p>⏳ Gerade läuft: <strong>{html.escape(update_lock_holder() or "ein anderer Vorgang")}</strong>. '
            'Updates sind solange gesperrt - diese Seite lädt sich neu, sobald es fertig ist.</p>'
            f'<div id="lock-long">{long_hint}</div></div>')
        return html_block, "watchLock();"
    latest = None
    for state in [*UPDATE_STATE.values(), system_lauf_status()]:
        if state.get("done") and state.get("what") and isinstance(state.get("finished_at"), (int, float)):
            if latest is None or state["finished_at"] > latest["finished_at"]:
                latest = state
    if not latest or time.time() - latest["finished_at"] > LAST_RESULT_SHOW_S:
        return "", ""
    ok = latest.get("ok")
    cls, icon = ("ok", "✅") if ok else ("err", "❌")
    when = time.strftime("%d.%m. %H:%M", time.localtime(latest["finished_at"]))
    return (f'<div class="msg {cls}"><strong>{icon} Letzter Vorgang: {html.escape(latest["what"])}</strong> '
            f'<span class="muted">(beendet {when})</span>'
            f'<div style="white-space:pre-line; margin-top:.3rem;">{html.escape(latest.get("detail") or "")}</div>'
            '</div>'), ""


def render_update_overview(message=""):
    apps = load_apps()
    summary = ""
    if not apps:
        app_sections = ('<p class="muted">Noch keine Anwendung installiert – '
                        '<a href="/">auf der Startseite installieren</a>.</p>')
    else:
        cards = [(app, *render_update_card(app)) for app in apps]
        app_sections = "".join(card for _app, card, _tag in cards)
        pending = [(app, tag) for app, _card, tag in cards if tag]
        if len(pending) > 1:
            # Nur wenn es wirklich mehr als ein Update gibt - bei einem reicht
            # der Button in dessen Karte.
            names = "<br>".join(f'{a["emoji"]} {html.escape(a["label"])}: {html.escape(t)}' for a, t in pending)
            emojis = "".join(a["emoji"] for a, _t in pending)
            summary = (f'<div class="msg app-section"><strong>⬆ {len(pending)} Updates verfügbar</strong>'
                       f'<p class="small" style="margin:.4rem 0 0;">{names}</p>'
                       f'<form onsubmit="return startUpdateAll()"><button type="submit">{emojis} Alle aktualisieren</button></form>'
                       '</div>')
    self_update_card = render_self_update_card()
    if github_limit_text():
        summary = f'<div class="msg warn small">ℹ️ {html.escape(github_limit_text())}</div>' + summary
    run_status, run_status_js = render_run_status()
    return PAGE_UPDATE.format(
        header=render_header(),
        message=message,
        run_status=run_status,
        summary=summary,
        run_status_js=run_status_js,
        can_reboot="true" if IS_PI else "false",
        long_running_hint=_js_literal(LONG_RUNNING_HINT),
        app_sections=app_sections,
        system_card=render_system_card(apps),
        self_update_card=self_update_card,
    )


# --------------------------------------------------------------------------
# Landing-Page
# --------------------------------------------------------------------------

def render_landing(request_host=None):
    apps = load_apps()

    if not apps:
        app_cards = ('<p class="muted" style="text-align:center;">Noch keine Anwendung installiert – '
                     'bitte unten auswählen.</p>')
        donate_section = ""
    else:
        parts = []
        donate_parts = []
        for app in apps:
            parts.append(f'<a class="btn btn-open" href="{app_url(app, request_host)}">{app["emoji"]} '
                         f'{html.escape(app["label"])} öffnen</a>')
            donate = app.get("donate")
            if donate:
                # Bewusst NICHT direkt hier bei den Oeffnen-Buttons, sondern
                # gesammelt ganz unten auf der Seite (siehe donate_section in
                # PAGE_LANDING) - sonst haette die Position/Reihenfolge der
                # Seite je nachdem, welche App gerade registriert ist bzw.
                # ob sie ueberhaupt ein "donate"-Feld deklariert, unterschied-
                # lich ausgesehen (Nutzer-Verwirrung 2026-08-10: "wieso
                # unterscheiden sich die Portale").
                donate_parts.append(
                    '<div class="donate-box">'
                    f'<p>{html.escape(donate["text"])}</p>'
                    f'<a class="btn" href="{donate["url"]}" target="_blank" rel="noopener">'
                    f'{html.escape(donate["button_label"])}</a>'
                    '</div>'
                )
        app_cards = "".join(parts)
        donate_section = "".join(donate_parts)

    # Fuer jede noch NICHT registrierte App (BEKANNTE_APPS + companion-Felder
    # der registrierten Apps, siehe installierbare_apps()) - Button startet
    # den Download+install.sh-Lauf, siehe _run_companion_install_in_
    # background(). Sind beide Apps schon installiert, verschwinden hier
    # automatisch beide Karten.
    companion_parts = []
    for comp in installierbare_apps(apps):
        beschreibung_block = (
            f'<p class="muted" style="font-size:.85rem; margin:.4rem 0 0;">{html.escape(comp["beschreibung"])}</p>'
            if comp.get("beschreibung") else ""
        )
        # Nur auf Nicht-Pi-Systemen warnen; als JS-String-Literal im onclick-
        # Attribut (json.dumps + html.escape), sonst 'null' = keine Warnung.
        warnung = comp.get("warnung_ohne_pi") if not IS_PI else None
        warnung_js = html.escape(json.dumps(warnung), quote=True) if warnung else "null"
        companion_parts.append(
            '<div class="msg" style="text-align:center;">'
            f'<p>{comp.get("emoji", "⬇️")} <strong>{html.escape(comp["label"])}</strong> '
            f'ist auf diesem {"Pi" if IS_PI else "Gerät"} noch nicht installiert.</p>'
            f'{beschreibung_block}'
            f'<button class="btn btn-small" style="margin-top:.6rem;" onclick="return startCompanionInstall('
            f'{html.escape(json.dumps(comp["app_id"]), quote=True)}, '
            f'{html.escape(json.dumps(comp["label"]), quote=True)}, {warnung_js})">'
            f'⚙️ {html.escape(comp["label"])} installieren</button>'
            '</div>'
        )
    companion_section = "".join(companion_parts)

    update_banner_parts = []
    for app in apps:
        state = read_update_check_state(app)
        if state.get("update_available"):
            update_banner_parts.append(
                f'<div class="msg ok">🔄 Update verfügbar für {html.escape(app["label"])}: '
                f'Version {state["latest"]}</div>'
            )
        hinweis = auto_update_hinweis(app, state)
        if hinweis:
            update_banner_parts.append(f'<div class="msg ok">{html.escape(hinweis)}</div>')
    update_banner = "".join(update_banner_parts)

    if IS_PI:
        ip_lines = (f'Kabel (eth0): {get_ip("eth0") or "nicht verbunden"}<br>'
                    f'WLAN (wlan0): {get_ip("wlan0") or "nicht verbunden"}')
        adressen = [a for a in (get_ip("eth0"), get_ip("wlan0")) if a]
    else:
        ips = all_ips()
        ip_lines = "<br>".join(f"{iface}: {addr}" for iface, addr in ips) if ips else "nicht verbunden"
        adressen = [addr for _, addr in ips]
    # Fuer den Hinweis im Installations-Fenster: install.sh benennt einen
    # frischen Pi ("raspberrypi") um und startet ihn neu - wer das Portal
    # ueber raspberrypi.local aufgerufen hat, kommt danach nur noch per IP an.
    port = "" if PORT_LANDING == 80 else f":{PORT_LANDING}"
    portal_adressen = html.escape(json.dumps([f"http://{a}{port}/" for a in adressen]), quote=True)

    title = _landing_title()
    return PAGE_LANDING.format(
        title=title,
        header=render_header(),
        status=status_banner() if IS_PI else "",
        update_banner=update_banner,
        app_cards=app_cards,
        companion_section=companion_section,
        wifi_link='<a class="btn" href="/wifi">📶 WLAN-Einstellungen</a>\n' if IS_PI else "",
        ip_lines=ip_lines,
        system_buttons=render_system_buttons() if IS_PI else "",
        donate_section=donate_section,
        stats_line=render_stats_line(apps),
        portal_adressen=portal_adressen,
    )


def _delayed_system_call(cmd):
    time.sleep(1.5)
    subprocess.run(cmd)


# --------------------------------------------------------------------------
# HTTP-Handler
# --------------------------------------------------------------------------

class BaseHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _send_html(self, body, status=200):
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _send_json(self, obj):
        data = json.dumps(obj).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _start_update_job(self, state_key, what, target, *args):
        """Gemeinsamer Start fuer Update/Versionswechsel/install.sh-Lauf/"Alle
        aktualisieren": nur mit freier Update-Sperre - die schliesst auch
        parallele Web-Vorgaenge untereinander aus (vorher konnte ein
        Einzel-Update neben dem noch laufenden Sammel-Update dieselbe App
        ein zweites Mal aktualisieren)."""
        lock = try_acquire_update_lock(what, state_key)
        if not lock:
            self._send_json({"started": False, "error": busy_message()})
            return
        _set_update_state(state_key, done=False, ok=None, detail=None, progress=None,
                          what=what, started_at=time.time(), finished_at=None)
        _start_locked_job(lock, what, lambda: _update_state(state_key), target, *args)
        self._send_json({"started": True})

    def _restore_locked(self, app, restore_fn, *args):
        """Restore stoppt Dienste und ersetzt Daten - darf weder neben einem
        Update laufen noch von einem Portal-Neustart (Selbst-Update)
        unterbrochen werden. Laeuft synchron in dieser Anfrage."""
        what = f"Wiederherstellung {app['label']}"
        lock = try_acquire_update_lock(what)
        if not lock:
            return False, busy_message()
        with lock:
            print(f"Gestartet: {what}", file=sys.stderr)
            ok, detail = restore_fn(*args)
            print(f"Beendet: {what} - {'ok' if ok else 'FEHLER'}: {detail}", file=sys.stderr)
            return ok, detail

    def _not_found(self):
        self.send_response(404)
        self.end_headers()

    def serve_hilfe_image(self, app_id, filename):
        """Screenshots fuer die VPN-Hilfeseite (von der jeweiligen App selbst
        oder als Fritzbox-Anleitung unter '_shared' abgelegt) - optional,
        fehlende Dateien werden im <img onerror> auf der Seite ausgeblendet."""
        if not re.match(r"^[A-Za-z0-9_-]+$", app_id or "") or not HILFE_IMAGE_NAME_RE.match(filename):
            self.send_response(400)
            self.end_headers()
            return
        try:
            with open(os.path.join(HILFE_IMAGES_DIR, app_id, filename), "rb") as f:
                data = f.read()
        except OSError:
            self._not_found()
            return
        ext = filename.rsplit(".", 1)[-1].lower()
        content_type = "image/png" if ext == "png" else "image/jpeg"
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "max-age=3600")
        self.end_headers()
        self.wfile.write(data)

    def _serve_backup_download(self, app, location, filename):
        if location not in ("local", "usb") or not backup_name_re(app["backup"]["prefix"]).match(filename):
            self.send_response(400)
            self.end_headers()
            return
        directory = USB_MOUNT if location == "usb" else BACKUP_DIR
        path = os.path.join(directory, filename)
        if not os.path.isfile(path):
            self._not_found()
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/gzip")
        self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.send_header("Content-Length", str(os.path.getsize(path)))
        self.end_headers()
        with open(path, "rb") as f:
            shutil.copyfileobj(f, self.wfile)

    def handle_system_action(self):
        """True, wenn der Pfad eine System-Aktion war (Reboot/Shutdown).
        Nur auf einem echten Pi erreichbar."""
        pfad, _, query = self.path.partition("?")
        if pfad not in ("/system/reboot", "/system/shutdown"):
            return False
        if not IS_PI:
            self._not_found()
            return True
        # Laeuft gerade ein Update/install.sh (z. B. von einem anderen Geraet
        # oder dem Nacht-Timer gestartet), nicht ohne ausdrueckliche
        # Bestaetigung neu starten - ein Abbruch mitten im Kopieren hinterlaesst
        # eine halb aktualisierte App. Der Haenger-Knopf auf /update sendet force=1.
        laeuft = update_lock_holder()
        if laeuft and "force=1" not in query.split("&"):
            aktion = "neu starten" if pfad == "/system/reboot" else "herunterfahren"
            self._send_html(PAGE_SYSTEM_ACTION_BESTAETIGEN.format(
                header=render_header(), laeuft=html.escape(laeuft), aktion=aktion, pfad=pfad))
            return True
        if pfad == "/system/reboot":
            self._send_html(PAGE_SYSTEM_ACTION.format(
                action="Neustart", verb="startet neu",
                hint="Diese Seite versucht in Kürze automatisch, sich neu zu verbinden, "
                     "und lädt sich dann selbst neu.",
                retry_script=RETRY_SCRIPT,
            ))
            markiere_auto_neustart(["reboot"])
            threading.Thread(target=_delayed_system_call, args=(["systemctl", "reboot"],), daemon=True).start()
            return True
        if pfad == "/system/shutdown":
            self._send_html(PAGE_SYSTEM_ACTION.format(
                action="Herunterfahren", verb="fährt herunter",
                hint="Der Pi muss danach manuell wieder eingeschaltet werden "
                     "(Strom trennen/verbinden).",
                retry_script=STOP_SPINNER_SCRIPT,
            ))
            threading.Thread(target=_delayed_system_call, args=(["systemctl", "poweroff"],), daemon=True).start()
            return True
        return False

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        # Backups enthalten Zugangsdaten (Tokens) - nicht ueber fremde Hostnamen
        # (DNS-Rebinding) ausliefern.
        if path.startswith("/backup/download") and self._anfrage_abgelehnt(schreibend=False):
            return
        if path == "/tipps":
            self._send_html(PAGE_TIPPS.format(header=render_header()))
            return
        if path == "/hilfe":
            self._send_html(render_hilfe())
            return
        if path == "/hilfe/vpn":
            self._send_html(PAGE_VPN.format(
                header=render_header(),
                vpn_img_prefix=f"/hilfe/bilder/{_vpn_image_app_id()}",
            ))
            return
        m = re.match(r"^/hilfe/bilder/([^/]+)/([^/]+)$", path)
        if m:
            self.serve_hilfe_image(unquote(m.group(1)), unquote(m.group(2)))
            return
        if path == "/backup":
            self._send_html(render_backup_overview())
            return
        # /backup/restore/<id> und /backup/downloads/<id>: alte Adressen (bis
        # v1.8.24 zwei getrennte Seiten), zeigen jetzt dieselbe Seite.
        m = re.match(r"^/backup/(app|restore|downloads)/([^/]+)$", path)
        if m:
            app = get_app(unquote(m.group(2)))
            if not app:
                self._not_found()
                return
            self._send_html(render_app_backups_page(app))
            return
        if path == "/backup/usb/format-status":
            self._send_json(FORMAT_STATE)
            return
        if path == "/update":
            self._send_html(render_update_overview())
            return
        if path == "/update/system-karte":
            # Nur diese Karte, ohne GitHub-Abfrage - die Seite fragt hier nach,
            # solange der Paketstand noch ermittelt wird.
            self._send_html(render_system_card(load_apps()))
            return
        if path == "/update/self-update-check/status":
            self._send_json(read_self_update_check_state())
            return
        m = re.match(r"^/update/status/([^/]+)$", path)
        if m:
            app_id = unquote(m.group(1))
            # _update_state() legt bei unbekannten IDs per setdefault() einen
            # neuen Eintrag an - ohne diese Pruefung koennte ein Scan ueber
            # beliebige Pfade UPDATE_STATE unbegrenzt wachsen lassen (Prozess-
            # Lebensdauer, kein Neustart). "_all" und SYSTEM_KEY sind die
            # einzigen Pseudo-Schluessel neben echten App-IDs.
            if app_id not in ("_all", SYSTEM_KEY) and not get_app(app_id):
                self._send_json({"done": True, "ok": None, "detail": None})
                return
            state = system_lauf_status() if app_id == SYSTEM_KEY else dict(_update_state(app_id))
            if state.get("done") is False and isinstance(state.get("started_at"), (int, float)):
                state["elapsed_s"] = int(time.time() - state["started_at"])
                state["long_running_s"] = LONG_RUNNING_S
            self._send_json(state)
            return
        if path == "/update/lock-status":
            info = update_lock_info()
            self._send_json({"busy": info is not None, "holder": update_lock_holder(),
                             "elapsed_s": update_lock_elapsed_s(info), "long_running_s": LONG_RUNNING_S})
            return
        m = re.match(r"^/companion/install/status/([^/]+)$", path)
        if m:
            comp_id = unquote(m.group(1))
            if comp_id not in _known_companion_ids():
                self._send_json({"done": True, "ok": None, "detail": None})
                return
            # 'installed': nach einem Neustart durch install.sh ist der
            # (fluechtige) Status leer - dann entscheidet das, ob es geklappt hat.
            self._send_json({**_companion_install_state(comp_id), "installed": bool(get_app(comp_id))})
            return
        if path in ("/wifi", "/wifi/status", "/wifi/networks") and not IS_PI:
            self._not_found()
            return
        if path == "/wifi":
            self._send_html(render_form(self.headers.get("Host")))
            return
        if path == "/wifi/status":
            self._send_json(CONN_STATE)
            return
        if path == "/wifi/networks":
            self._send_json([{"ssid": s, "signal": signal} for s, signal in scan_networks()])
            return
        m = re.match(r"^/backup/download/([^/]+)/(local|usb)/([^/]+)$", path)
        if m:
            app = get_app(unquote(m.group(1)))
            if not app:
                self._not_found()
                return
            self._serve_backup_download(app, m.group(2), unquote(m.group(3)))
            return
        self._send_html(render_landing(self.headers.get("Host")))

    def _anfrage_abgelehnt(self, schreibend):
        """403 statt Ausfuehrung bei fremdem Host (DNS-Rebinding) bzw. bei
        einem POST von einer fremden Seite (CSRF). True = abgelehnt."""
        host = self.headers.get("Host")
        if not _host_erlaubt(host):
            grund = (f"Unbekannter Hostname „{html.escape(host or '')}“. Bitte das Portal über die IP-Adresse "
                     f"oder den .local-Namen öffnen (weitere Namen: SETUP_PORTAL_ERLAUBTE_HOSTS in "
                     f"/etc/default/setup-portal).")
        elif schreibend and not _herkunft_passt(self.headers.get("Origin"), self.headers.get("Referer"), host):
            grund = "Diese Aktion wurde von einer fremden Seite ausgelöst und deshalb nicht ausgeführt."
        else:
            return False
        self._send_html(f'<!DOCTYPE html><meta charset="utf-8"><p>{grund}</p>', status=403)
        return True

    def do_POST(self):
        if self._anfrage_abgelehnt(schreibend=True):
            return
        if self.handle_system_action():
            return
        path = self.path.split("?", 1)[0]
        # Vor einer Update-Aktion frisch von GitHub holen statt aus dem
        # Zwischenspeicher - sonst liefe z. B. "Setup nachholen" kurz nach
        # einem neuen Release noch mit dem alten install.sh.
        if re.match(r"^/(update/(run|run-install|switch)/[^/]+|update/run-all|(app|companion)/install/[^/]+)$", path):
            _github_cache_leeren()

        m = re.match(r"^/backup/create/([^/]+)$", path)
        if m:
            app = get_app(unquote(m.group(1)))
            if not app:
                self._not_found()
                return
            length = int(self.headers.get("Content-Length", 0))
            fields = parse_qs(self.rfile.read(length).decode("utf-8")) if length else {}
            ok, detail = create_backup_now(app)
            msg = ('<div class="msg ok">✅ Backup erstellt.</div>' if ok
                   else f'<div class="msg err">Fehler: {html.escape(detail)}</div>')
            # Von der App-Seite aus gesichert -> dort bleiben
            if fields.get("zurueck", [""])[0] == "app":
                self._send_html(render_app_backups_page(app, msg))
            else:
                self._send_html(render_backup_overview(msg))
            return
        if path == "/backup/create-all":
            apps = load_apps()
            if not apps:
                self._send_html(render_backup_overview('<div class="msg err">Keine Anwendung registriert.</div>'))
                return
            results = []
            overall_ok = True
            for app in apps:
                ok, detail = create_backup_now(app)
                overall_ok = overall_ok and ok
                results.append(f"{app['label']}: {'✅' if ok else '❌'} {detail}")
            msg_class = "ok" if overall_ok else "err"
            self._send_html(render_backup_overview(f'<div class="msg {msg_class}">' + "<br>".join(results) + '</div>'))
            return
        m = re.match(r"^/backup/restore/([^/]+)$", path)
        if m:
            app = get_app(unquote(m.group(1)))
            if not app:
                self._not_found()
                return
            length = int(self.headers.get("Content-Length", 0))
            fields = parse_qs(self.rfile.read(length).decode("utf-8"))
            backup_key = fields.get("backup_key", [""])[0]
            location, _, filename = backup_key.partition("|")
            if not filename:
                self._send_html(render_app_backups_page(app, '<div class="msg err">Bitte ein Backup auswählen.</div>'))
                return
            ok, detail = self._restore_locked(app, restore_backup, app, location, filename)
            msg = (f'<div class="msg ok">✅ {detail}</div>' if ok else f'<div class="msg err">{detail}</div>')
            self._send_html(render_app_backups_page(app, msg))
            return
        m = re.match(r"^/backup/restore-upload/([^/]+)$", path)
        if m:
            app = get_app(unquote(m.group(1)))
            if not app:
                self._not_found()
                return
            content_type = self.headers.get("Content-Type", "")
            length = int(self.headers.get("Content-Length", 0))
            with tempfile.TemporaryDirectory(dir=UPLOAD_TMP_DIR, prefix="setup-portal-upload-") as tmpdir:
                roh, archiv = os.path.join(tmpdir, "upload"), os.path.join(tmpdir, "backup.tar.gz")
                try:
                    with open(roh, "wb") as f:
                        upload_in_datei_lesen(self.rfile, length, f)
                    filename = parse_multipart_datei(roh, content_type, archiv)
                    os.remove(roh)
                except OSError as e:
                    self._send_html(render_app_backups_page(
                        app, f'<div class="msg err">Upload konnte nicht gespeichert werden: {html.escape(str(e))}</div>'))
                    return
                if not filename:
                    self._send_html(render_app_backups_page(
                        app, '<div class="msg err">Keine Datei hochgeladen oder Datei nicht lesbar.</div>'))
                    return
                ok, detail = self._restore_locked(app, restore_backup_from_file, app, archiv, filename)
            msg = (f'<div class="msg ok">✅ {detail}</div>' if ok else f'<div class="msg err">{detail}</div>')
            self._send_html(render_app_backups_page(app, msg))
            return
        if path == "/backup/settings":
            length = int(self.headers.get("Content-Length", 0))
            fields = parse_qs(self.rfile.read(length).decode("utf-8"))
            max_backups = fields.get("max_backups", [""])[0]
            ok, detail = set_backup_settings(max_backups)
            msg = (f'<div class="msg ok">✅ {detail}</div>' if ok else f'<div class="msg err">{detail}</div>')
            self._send_html(render_backup_overview(msg))
            return
        if path == "/backup/usb/format":
            if FORMAT_STATE.get("done") is False:
                self._send_json({"started": False, "error": "Es laeuft bereits ein Formatier-Vorgang."})
                return
            length = int(self.headers.get("Content-Length", 0))
            fields = parse_qs(self.rfile.read(length).decode("utf-8"))
            device = fields.get("device", [""])[0]
            FORMAT_STATE.update(done=False, ok=None, detail=None)
            threading.Thread(target=_run_format_in_background, args=(device,), daemon=True).start()
            self._send_json({"started": True})
            return
        if path == "/backup/usb/mount":
            length = int(self.headers.get("Content-Length", 0))
            fields = parse_qs(self.rfile.read(length).decode("utf-8"))
            device = fields.get("device", [""])[0]
            ok, detail = mount_existing_usb(device)
            msg = (f'<div class="msg ok">✅ {detail}</div>' if ok else f'<div class="msg err">{detail}</div>')
            self._send_html(render_backup_overview(msg))
            return
        if path == "/backup/usb/eject":
            ok, detail = eject_usb()
            msg = ('<div class="msg ok">✅ USB-Stick sicher entfernt.</div>' if ok
                   else f'<div class="msg err">Aushängen fehlgeschlagen: {detail}</div>')
            self._send_html(render_backup_overview(msg, skip_remount=ok))
            return

        m = re.match(r"^/update/run/([^/]+)$", path)
        if m:
            app = get_app(unquote(m.group(1)))
            if not app:
                self._not_found()
                return
            self._start_update_job(app["id"], f"Update {app['label']}", _run_update_in_background, app)
            return
        m = re.match(r"^/update/run-install/([^/]+)$", path)
        if m:
            app = get_app(unquote(m.group(1)))
            if not app:
                self._not_found()
                return
            self._start_update_job(app["id"], f"Komplett-Lauf (install.sh) {app['label']}",
                                   _run_install_script_in_background, app)
            return
        # /app/install/<app-id>: Ziel-App direkt (BEKANNTE_APPS/companion,
        # funktioniert auch ohne jede registrierte App). /companion/install/
        # <host-id> ist die alte Form (companion der registrierten App
        # <host-id>) - bleibt fuer noch offene Seiten von vor dem
        # Self-Update erhalten.
        m = re.match(r"^/(app|companion)/install/([^/]+)$", path)
        if m:
            if m.group(1) == "app":
                comp_id = unquote(m.group(2))
                installiert = get_app(comp_id)
                if installiert:
                    self._send_json({"started": False,
                                     "error": f"{installiert['label']} ist bereits installiert."})
                    return
                companion = installierbare_app(comp_id)
            else:
                host_app = get_app(unquote(m.group(2)))
                companion = host_app.get("companion") if host_app else None
            if not companion:
                self._not_found()
                return
            comp_id = companion["app_id"]
            if get_app(comp_id):
                self._send_json({"started": False, "error": f"{companion['label']} ist bereits installiert."})
                return
            what = f"Installation {companion['label']}"
            lock = try_acquire_update_lock(what)
            if not lock:
                self._send_json({"started": False, "error": busy_message()})
                return
            _companion_install_state(comp_id).update(done=False, ok=None, detail=None)
            _start_locked_job(lock, what, lambda: _companion_install_state(comp_id),
                              _run_companion_install_in_background, companion)
            self._send_json({"started": True})
            return
        if path == "/update/system":
            if not IS_PI:
                self._not_found()
                return
            started, error = start_system_upgrade()
            self._send_json({"started": True} if started else {"started": False, "error": error})
            return
        if path == "/update/run-all":
            self._start_update_job("_all", "Alle aktualisieren", _run_update_all_in_background)
            return
        m = re.match(r"^/update/switch/([^/]+)$", path)
        if m:
            app = get_app(unquote(m.group(1)))
            if not app:
                self._not_found()
                return
            length = int(self.headers.get("Content-Length", 0))
            fields = parse_qs(self.rfile.read(length).decode("utf-8"))
            tag = fields.get("tag", [""])[0]
            if not tag:
                self._send_json({"started": False, "error": "Keine Version ausgewählt."})
                return
            self._start_update_job(app["id"], f"Versionswechsel {app['label']} auf {tag}",
                                   _run_version_switch_in_background, app, tag)
            return
        m = re.match(r"^/update/settings/([^/]+)$", path)
        if m:
            app = get_app(unquote(m.group(1)))
            if not app:
                self._not_found()
                return
            length = int(self.headers.get("Content-Length", 0))
            fields = parse_qs(self.rfile.read(length).decode("utf-8"))
            enabled = fields.get("auto_update", [""])[0] == "1"
            ok, detail = set_auto_update(app["id"], enabled)
            if ok:
                ok, detail = set_auto_install_sh(app["id"], fields.get("auto_install_sh", [""])[0] == "1")
            msg = (f'<div class="msg ok">✅ {detail}</div>' if ok else f'<div class="msg err">{detail}</div>')
            self._send_html(render_update_overview(msg))
            return
        if path == "/update/self-update-check":
            # Ausdruecklich "jetzt pruefen": danach die Seite nicht mit
            # zwischengespeicherten Release-Daten anzeigen.
            _github_cache_leeren()
            started, error = trigger_self_update_check()
            if not started:
                self._send_json({"started": False, "error": error})
                return
            self._send_json({"started": True})
            return

        if path in ("/wifi/connect", "/wifi/disconnect", "/wifi/delete") and not IS_PI:
            self._not_found()
            return
        if path == "/wifi/disconnect":
            ok, detail = disconnect_wifi()
            if ok:
                self._send_html(render_form(self.headers.get("Host"), '<div class="msg ok">🔌 WLAN getrennt.</div>'))
            else:
                self._send_html(render_form(
                    self.headers.get("Host"), f'<div class="msg err">Trennen fehlgeschlagen: {detail}</div>'))
            return
        if path == "/wifi/connect":
            length = int(self.headers.get("Content-Length", 0))
            fields = parse_qs(self.rfile.read(length).decode("utf-8"))
            ssid = (fields.get("ssid_manual", [""])[0] or fields.get("ssid", [""])[0]).strip()
            password = fields.get("password", [""])[0]
            if not ssid:
                self._send_html(render_form(
                    self.headers.get("Host"), '<div class="msg err">Bitte eine SSID auswaehlen oder eingeben.</div>'))
                return
            CONN_STATE.update(done=False, ok=None, detail=None, saved=False, ssid=ssid)
            self._send_html(PAGE_CONNECTING.format(ssid=html.escape(ssid)))
            ok, detail = connect_wifi(ssid, password)
            saved = False
            if ok:
                print(f"WLAN-Verbindung zu '{ssid}' erfolgreich.", file=sys.stderr)
            else:
                print(f"WLAN-Verbindung zu '{ssid}' fehlgeschlagen: {detail}", file=sys.stderr)
                # Zugangsdaten trotzdem behalten (Box fuer ein anderes WLAN
                # vorbereiten, das gerade nicht in Reichweite ist).
                saved, save_detail = save_wifi_profile(ssid, password)
                if saved:
                    print(f"WLAN-Profil '{ssid}' fuer spaeter gespeichert.", file=sys.stderr)
                else:
                    detail += f" – Speichern ebenfalls fehlgeschlagen: {save_detail}"
                    print(f"WLAN-Profil '{ssid}' nicht gespeichert: {save_detail}", file=sys.stderr)
            CONN_STATE.update(done=True, ok=ok, detail=None if ok else detail, saved=saved)
            return
        if path == "/wifi/delete":
            length = int(self.headers.get("Content-Length", 0))
            fields = parse_qs(self.rfile.read(length).decode("utf-8"))
            ok, detail = delete_wifi_profile(fields.get("uuid", [""])[0])
            msg = (f'<div class="msg ok">🗑 „{html.escape(detail)}“ gelöscht.</div>' if ok
                   else f'<div class="msg err">Löschen fehlgeschlagen: {html.escape(detail)}</div>')
            self._send_html(render_form(self.headers.get("Host"), msg))
            return
        self._not_found()


def main():
    _load_update_state_at_start()
    starte_system_check(nur_wenn_unbekannt=True)
    server = ThreadingHTTPServer((HOST, PORT_LANDING), BaseHandler)
    print(f"Pi-Setup-Seite (v{PORTAL_VERSION}) laeuft dauerhaft auf {HOST}:{PORT_LANDING}", file=sys.stderr)
    server.serve_forever()


if __name__ == "__main__":
    if "--check-update" in sys.argv:
        idx = sys.argv.index("--check-update")
        app_id = sys.argv[idx + 1] if len(sys.argv) > idx + 1 else None
        if not app_id:
            print("Nutzung: setup_portal.py --check-update <app-id>", file=sys.stderr)
            sys.exit(1)
        app = get_app(app_id)
        if not app:
            print(f"Keine registrierte App mit ID '{app_id}' gefunden (apps.d/{app_id}.json fehlt?).", file=sys.stderr)
            sys.exit(1)
        send_stats_ping(app)
        record_stats_snapshot()
        run_update_check_once(app)
    elif "--auto-install-sh" in sys.argv:
        idx = sys.argv.index("--auto-install-sh")
        app = get_app(sys.argv[idx + 1]) if len(sys.argv) > idx + 1 else None
        if not app:
            print("Nutzung: setup_portal.py --auto-install-sh <registrierte app-id>", file=sys.stderr)
            sys.exit(1)
        run_auto_install_sh(app)
    elif "--system-check" in sys.argv:
        run_system_check()
    elif "--system-upgrade" in sys.argv:
        sys.exit(0 if run_system_upgrade() else 1)
    elif "--self-update" in sys.argv:
        starte_system_check()
        _self_update()
    else:
        main()
