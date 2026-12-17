#!/usr/bin/env python3
"""tablet.py durum | ekran | goruntu DOSYA | ac PAKET | dokun METIN | yaz METIN | tus back|home | kaydir up|down
İşlem yalnız IZINLI paketlerde yapılır; sosyal medya, banka, mağaza eklenmez."""
import base64, json, pathlib, sys, requests
H = pathlib.Path(__file__).resolve().parent
IZINLI = {"com.android.settings", "com.hermesandroid.bridge"}
IZINLI_ON = ("com.applixus.",)
S = requests.Session(); S.headers["Authorization"] = "Bearer " + (H / "kod.txt").read_text().strip()
def cagir(m, yol, **b):
    x = S.request(m, "http://localhost:8766" + yol, json=b or None, timeout=40)
    try: return x.json()
    except ValueError: return {"http": x.status_code, "govde": x.text[:200]}
def izinli(p): return p in IZINLI or p.startswith(IZINLI_ON)
def paketler(n):
    if isinstance(n, list): return set().union(*map(paketler, n)) if n else set()
    return ({n["packageName"]} if n.get("packageName") else set()) | paketler(n.get("children") or [])
def kontrol():
    # /current_app bazı cihazlarda sistem çubuğunu döndürüyor; paket ekran ağacından okunur
    d = cagir("GET", "/screen"); p = paketler((d.get("data") or d).get("tree") or []) - {"com.android.systemui"}
    if not p or not all(map(izinli, p)): sys.exit(f"izinli değil: {sorted(p) or 'ekran okunamadı'}")
k, *a = sys.argv[1:] or ["durum"]
if k == "durum": s = cagir("GET", "/ping")
elif k == "ac":
    if not izinli(a[0]): sys.exit(f"izinli değil: {a[0]}")
    s = cagir("POST", "/open_app", package=a[0])
elif k == "tus" and a[0] in ("home", "back"): s = cagir("POST", "/press_key", key=a[0])
else:
    kontrol()
    if k == "ekran": s = cagir("GET", "/screen")
    elif k == "goruntu":
        s = cagir("GET", "/screenshot"); d = s.get("data") or s
        i = next((v for v in d.values() if isinstance(v, str) and len(v) > 1000), None)
        if i: pathlib.Path(a[0]).write_bytes(base64.b64decode(i)); s = {"kaydedildi": a[0]}
    elif k == "dokun": s = cagir("POST", "/tap_text", text=a[0])
    elif k == "yaz": s = cagir("POST", "/type", text=a[0])
    elif k == "kaydir": s = cagir("POST", "/scroll", direction=a[0])
    else: sys.exit(__doc__)
print(json.dumps(s, ensure_ascii=False)[:6000])
