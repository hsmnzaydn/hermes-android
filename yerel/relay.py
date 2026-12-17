"""Yalnız ekran okuma ve dokunma yollarını açan yerel relay. Kod kod.txt içinde."""
import os, pathlib, signal, sys, threading
H = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(H.parent))
os.environ["HERMES_HOME"] = str(H)  # ~/.hermes okunmasın
from tools import android_relay as r
IZIN = {"/ping", "/screen", "/screenshot", "/apps", "/current_app", "/battery", "/tap", "/tap_text",
        "/type", "/swipe", "/open_app", "/press_key", "/scroll", "/wait", "/find_nodes"}
for p in list(r._ROUTES):
    if p not in IZIN:
        del r._ROUTES[p]
r.start_relay(pairing_code=(H / "kod.txt").read_text().strip(), port=int(os.environ.get("ANDROID_RELAY_PORT", "8766")))
dur = threading.Event()
for s in (signal.SIGTERM, signal.SIGINT):
    signal.signal(s, lambda *_: dur.set())
dur.wait()
r.stop_relay()
