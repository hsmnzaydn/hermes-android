#!/usr/bin/env python3
"""tablet.py durum | uyandir | ekran | goruntu DOSYA | ac PAKET | dokun METIN | nokta X Y | yaz METIN | tus back|home | kaydir up|down
YASAK listesindeki uygulamalarda işlem yapılmaz. Satın alma, silme ve mesaj için önce sahibe sorulur."""
import base64, json, pathlib, sys, requests
H = pathlib.Path(__file__).resolve().parent
ADRES = "http://" + (H / "adres.txt").read_text().strip() + ":8766"
# Sahip 17.12.2026: tablet bağımsız, bot her uygulamada çalışabilir. Hesap ve para riski olanlar kapalı kalır.
YASAK = ("musically", "ugc.trill", "tiktok", "instagram", "facebook", "twitter", "pinterest", "reddit",
         "bank", "banka", "akbank", "garanti", "ziraat", "isbank", "ykb", "papara", "paypal", "wallet", "walletnfcrel",
         "authenticator", "password", "bitwarden", "keepass")
S = requests.Session(); S.headers["Authorization"] = "Bearer " + (H / "kod.txt").read_text().strip()
def cagir(m, yol, **b):
    x = S.request(m, ADRES + yol, json=b or None, timeout=40)
    try: return x.json()
    except ValueError: return {"http": x.status_code, "govde": x.text[:200]}
def izinli(p): return not any(y in p.lower() for y in YASAK)
def paketler(n):
    if isinstance(n, list): return set().union(*map(paketler, n)) if n else set()
    return ({n["packageName"]} if n.get("packageName") else set()) | paketler(n.get("children") or [])
def kontrol():
    # /current_app bazı cihazlarda sistem çubuğunu döndürüyor; paket ekran ağacından okunur
    d = cagir("GET", "/screen"); p = paketler((d.get("data") or d).get("tree") or []) - {"com.android.systemui"}
    if not p or not all(map(izinli, p)): sys.exit(f"izinli değil: {sorted(p) or 'ekran okunamadı'}")
def medya_hazirla(paylasim=False):
    import runpy
    yol = pathlib.Path.home() / ".applixus/social-pilot/bin/tablet/medya.py"
    return runpy.run_path(str(yol))["hazirla"](cagir, paylasim)

def gez(n):
    for x in n if isinstance(n, list) else [n]:
        yield x; yield from gez(x.get("children") or [])
def dokun(metin):
    # /tap_text parça eşleşmesiyle sistem çubuğuna dokunabiliyor; yalnız tam ve tek eşleşmeye dokunulur
    d = cagir("GET", "/screen"); es = [x for x in gez((d.get("data") or d).get("tree") or [])
        if x.get("packageName") not in (None, "gesture", "com.android.systemui") and metin in (x.get("text"), x.get("contentDescription"))]
    if len(es) != 1: sys.exit(f"dokunulmadı: '{metin}' için {len(es)} tam eşleşme")
    l, t, r, b = map(int, es[0]["nodeId"].split("_")[-4:])
    return cagir("POST", "/tap", x=(l + r) // 2, y=(t + b) // 2)
# TikTok yalnız kendi hesabımızın onaylı setini paylaşmak için, komuta --tiktok-paylasim yazılınca açılır
if "--tiktok-paylasim" in sys.argv:
    sys.argv.remove("--tiktok-paylasim"); YASAK = tuple(y for y in YASAK if y != "musically")
k, *a = sys.argv[1:] or ["durum"]
if k == "durum": s = cagir("GET", "/ping")
elif k == "medya":
    s = {"medya_sifir": medya_hazirla("--paylasim" in a)}
elif k == "ac":
    if not izinli(a[0]): sys.exit(f"izinli değil: {a[0]}")
    if a[0] == "com.zhiliaoapp.musically":
        medya_hazirla(paylasim=True)
    s = cagir("POST", "/open_app", package=a[0])
elif k == "uyandir":
    import time
    cagir("POST", "/press_key", key="wake"); time.sleep(1)
    s = cagir("POST", "/swipe", direction="up", distance="long")
elif k == "uyut":
    s = cagir("POST", "/press_key", key="lock_screen")
elif k == "tus" and a[0] in ("home", "back"): s = cagir("POST", "/press_key", key=a[0])
else:
    kontrol()
    if k == "ekran": s = cagir("GET", "/screen")
    elif k == "goruntu":
        s = cagir("GET", "/screenshot"); d = s.get("data") or s
        i = next((v for v in d.values() if isinstance(v, str) and len(v) > 1000), None)
        if i: pathlib.Path(a[0]).write_bytes(base64.b64decode(i)); s = {"kaydedildi": a[0]}
    elif k == "dokun": s = dokun(a[0])
    elif k == "nokta": s = cagir("POST", "/tap", x=int(a[0]), y=int(a[1]))
    elif k == "yaz": s = cagir("POST", "/type", text=a[0])
    elif k == "kaydir": s = cagir("POST", "/scroll", direction=a[0])
    else: sys.exit(__doc__)
print(json.dumps(s, ensure_ascii=False)[:6000])
