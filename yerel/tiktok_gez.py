#!/usr/bin/env python3
"""TikTok'ta insan ritminde dolaşma (Hermes Bridge / yerel relay üstünden).

Kullanım: tiktok_gez.py [--dakika 10] [--gunluk DOSYA]
        [--arama 'linux,kali linux,ubuntu'] [--arama-oran 0.5]

İzler ve kaydırır; varsayılanı pasiftir: beğeni ve yorum kapalıdır (oran 0),
hazır yorum metinleri varsayılan akışta kullanılmaz. Beğeni/yorum ancak
--begeni-oran / --yorum-oran açıkça verilirse yapılır. Takip, paylaşım, mesaj yok.
--arama verilirse koşunun başında (sürenin --arama-oran kadarı, varsayılan 0.5)
listeden rastgele 1-2 terimle TikTok aramasına girilir, sonuçlarda Videos
sekmesindeki ilk video açılır ve dikey akışta aynı kurallarla gezilir; kalan
sürede For You'ya dönülür. Günlükte kaynak alanı "arama:<terim>" ya da "foryou".
Kaydırma mesafesi (short/medium/long) ve bekleme süresi her videoda değişir.
Ön plandaki paket TikTok değilse veya akış ekranından çıkılmışsa durur.
Uyarı/doğrulama/giriş ekranı görülürse durur. Görülen kullanıcı adı ve
açıklamalar günlüğe yazılır (rakip araştırması için).
"""
import json, pathlib, random, re, signal, sys, time, requests

H = pathlib.Path(__file__).resolve().parent
def _yerel_deger(ad, varsayilan=""):
    dosya = H / ad
    return dosya.read_text().strip() if dosya.exists() else varsayilan
ADRES = "http://" + _yerel_deger("adres.txt", "127.0.0.1") + ":8766"
PAKET = "com.zhiliaoapp.musically"
S = requests.Session()
_yerel_kod = _yerel_deger("kod.txt")
if _yerel_kod: S.headers["Authorization"] = "Bearer " + _yerel_kod

UYARI = ("verify", "verification", "captcha", "log in", "login", "sign in", "suspended",
         "too many", "try again later", "community guidelines", "restricted", "account is",
         "unusual activity", "suspicious", "couldn't load", "something went wrong", "banned")
ILGI = ("linux", "ubuntu", "kali", "terminal", "bash", "shell", "server", "homelab", "docker",
        "python", "coding", "programming", "ssh", "command", "sysadmin", "network", "cybersecurity",
        "hacking", "open source", "debian", "fedora", "arch", "raspberry", "windows", "computer",
        "tech", "laptop", "distro", "kernel", "git", "cloud", "devops")
TR = str.maketrans("ıİşŞğĞüÜöÖçÇ", "iIsSgGuUoOcC")
# Türkçe arayüz (harfler TR ile sadeleştirilmiş). Açıklamadaki tek kelime durdurmasın diye öbek.
UYARI_TR = ("giris yap", "oturum ac", "hesabini dogrula", "hesabinizi dogrula", "kimligini dogrula",
            "kimliginizi dogrula", "dogrulama kodu", "oldugunu dogrula", "oldugunuzu dogrula",
            "guvenlik dogrulamasi", "dogrulamak icin", "yapbozu", "askiya alin", "cok fazla deneme",
            "cok fazla istek", "cok sik", "daha sonra tekrar dene", "topluluk kurallari",
            "topluluk ilkeleri", "kisitlandi", "olagan disi", "olagandisi", "supheli",
            "bir seyler ters gitti", "bir sorun olustu", "yuklenemedi", "yasaklandi")
KONTROL = re.compile(r"\x1b\[[0-9;?]*[A-Za-z~]|[\x00-\x1f\x7f]")

def temiz(s):
    return KONTROL.sub("", s or "").strip()

def cagir(m, yol, **b):
    x = S.request(m, ADRES + yol, json=b or None, timeout=40)
    try: return x.json()
    except ValueError: return {"http": x.status_code}

def uyari_var(metinler):
    alt = " | ".join(metinler)
    return (any(u in alt.lower() for u in UYARI)
            or any(u in alt.translate(TR).lower() for u in UYARI_TR))

def _uygulama_dugumu(x):
    return x.get("packageName") not in (None, "gesture", "com.android.systemui")

def sinir(x):
    b = x.get("bounds") or {}
    if b:
        return (b.get("left", 0), b.get("top", 0), b.get("right", 0), b.get("bottom", 0))
    try:
        return tuple(map(int, str(x.get("nodeId", "")).split("_")[-4:]))
    except ValueError:
        return None

def _tekil_sec(adaylar):
    """Aynı merkezdeki görünüm/metin kopyalarını tekilleştirir."""
    tekil, gorulen = [], set()
    for x in adaylar:
        m = merkez(x)
        if m is None or m in gorulen:
            continue
        gorulen.add(m); tekil.append(x)
    return tekil

def _dokun_tekil(adaylar):
    tekil = _tekil_sec(adaylar)
    if len(tekil) != 1:
        return False
    return dokun_xy(tekil[0])

def kamera_ekrani(metinler):
    """TikTok CREATE/kamera ekranı (kanıt: exact 'Flip' + 'CAMERA' ya da Create+Camera)."""
    kucuk = {m.strip().lower() for m in metinler}
    return (("flip" in kucuk and "camera" in kucuk)
            or ("create" in kucuk and "camera" in kucuk)
            or ("camera" in kucuk and "recents" in kucuk))

def kameradan_cik():
    """Kamera/create ekranını kapat ve sonucu doğrula. Dönüş: (durum, paketler, metinler)."""
    paketler, metinler = ekran_oku()
    for i in range(3):
        # Yalnız doğrulanmış kamera ekranında dokun/geri bas.
        if PAKET not in paketler:
            return "paket", paketler, metinler
        if not kamera_ekrani(metinler):
            return durum_arama(metinler), paketler, metinler
        ds = [x for x in dugumler() if _uygulama_dugumu(x) and gorunur(x)
              and etiket(x).strip().lower() in ("close", "kapat") and x.get("clickable")]
        tekil = _tekil_sec(ds)
        if len(tekil) == 1:
            dokun_xy(tekil[0])
        elif i == 0:
            # 17.12 notu: CREATE/kamera ekranındaki X (68,140)
            cagir("POST", "/tap", x=68, y=140)
        else:
            cagir("POST", "/press_key", key="back")
        time.sleep(random.uniform(0.9, 1.4))
        paketler, metinler = ekran_oku()
        if PAKET not in paketler:
            paketler, metinler = _tiktok_uyandir()
        if PAKET not in paketler:
            return "paket", paketler, metinler
        d = durum_arama(metinler)
        if d != "kamera":
            return d, paketler, metinler
    return "kamera", paketler, metinler

def medya_hazirla(paylasim=False):
    import runpy
    yol = pathlib.Path.home() / ".applixus/social-pilot/bin/tablet/medya.py"
    return runpy.run_path(str(yol))["hazirla"](cagir, paylasim)

def gez(n):
    for x in n if isinstance(n, list) else [n]:
        yield x; yield from gez(x.get("children") or [])

def ekran():
    d = cagir("GET", "/screen"); d = d.get("data") or d
    dugumler = list(gez(d.get("tree") or []))
    paketler = {x["packageName"] for x in dugumler if x.get("packageName")}
    metinler = [x.get("text") or x.get("contentDescription") or "" for x in dugumler
                if x.get("packageName") not in ("gesture", "com.android.systemui")]
    return paketler, [m for m in (temiz(x) for x in metinler) if m]

def yorum_paneli(metinler):
    kucuk = [m.lower() for m in metinler]
    kat = " | ".join(kucuk)
    # Feed'deki "Read or add comments. N comments" yorum paneli değildir.
    giris = any(re.search(r"\badd (a )?comment\b(?!s)", m) for m in kucuk)
    return (giris or "view all comments" in kat
            or any(m.strip() == "comments" for m in kucuk))

def profil_sayfasi(metinler):
    kat = " | ".join(m.lower() for m in metinler)
    return any(k in kat for k in ("edit profile", "share profile", "follow back", "profile views", "reposts"))

def durum(metinler):
    """feed: akışta; uyari: durulacak ekran; yorum/profil: akış dışı zararsız; diger: akış değil."""
    alt = " | ".join(metinler).lower()
    if uyari_var(metinler):
        return "uyari"
    if yorum_paneli(metinler):
        return "yorum"
    # Sekme etiketi tam eşleşmeli: açıklamadaki "for you" akış sayılmaz.
    sekme = any(m.strip().lower() in ("for you", "sana özel") for m in metinler)
    if sekme and ("video" in alt or "like video" in alt or "add or remove" in alt):
        return "feed"
    if kamera_ekrani(metinler):
        return "kamera"
    if profil_sayfasi(metinler):
        return "profil"
    return "diger"

def video_icerigi(metinler):
    """Açık video görünümü: beğeni düğmesi, yorum denetimi ve hesap etiketi birlikte.
    Açıklama içindeki kelimeler sayılmaz; arama sonucu izi varsa video görünümü değildir."""
    kucuk = [m.strip().lower() for m in metinler]
    if "clear search field" in kucuk or arama_sonuc_mu(metinler) or arama_giris_mi(metinler):
        return False
    return (any(re.match(r"(like|unlike) video\b", m) for m in kucuk)
            and any(m.startswith(("read or add comments", "add comment", "comment ")) for m in kucuk)
            and any(m.endswith(" profile") for m in kucuk))

def arama_sonuc_mu(metinler):
    """Arama sonuçları ekranı: en az iki sekme etiketi (Top/Videos/Users...)."""
    kucuk = {m.strip().lower() for m in metinler}
    sekmeler = ("top", "videos", "videolar", "users", "kullanıcılar", "sounds", "sesler",
                "hashtags", "etiketler", "places", "konumlar", "latest", "all", "accounts")
    return sum(1 for s in sekmeler if s in kucuk) >= 2

def arama_giris_mi(metinler):
    kucuk = [m.strip().translate(TR).lower() for m in metinler]
    return any(m in ("search", "cancel", "clear all", "ara", "iptal", "son aramalar")
               or m.startswith(("recent search", "search tiktok", "search for"))
               for m in kucuk)

def yorum_cubugu_mu(metinler):
    """Aramadan açılan videonun altındaki 'Add comment...' çubuğu (açık panel değil):
    video kontrolleri var, panel başlığı ve yanıt düğmesi yok."""
    kucuk = [m.strip().lower() for m in metinler]
    panel = any(m in ("comments", "reply") or m.startswith("view ")
                or re.fullmatch(r"[\d.,]+[km]? comments", m) for m in kucuk)
    return video_icerigi(metinler) and not panel

def durum_arama(metinler):
    """Arama akışı sınıflandırması: uyari, kamera, feed, arama_akis, arama_sonuc,
    arama_giris, yorum, profil, diger."""
    if uyari_var(metinler):
        return "uyari"
    if kamera_ekrani(metinler):
        return "kamera"
    d = durum(metinler)
    if d == "feed":
        return "feed"
    if d == "yorum":
        return "arama_akis" if yorum_cubugu_mu(metinler) else "yorum"
    if video_icerigi(metinler):
        return "arama_akis"
    if d == "profil":
        return "profil"
    if arama_sonuc_mu(metinler):
        return "arama_sonuc"
    if arama_giris_mi(metinler):
        return "arama_giris"
    return "diger"

def ekran_oku(deneme=3):
    """Ekranı oku; geçici boş ağaçta kısa bekleyip birkaç kez dene."""
    paketler, metinler = set(), []
    for i in range(max(1, deneme)):
        paketler, metinler = ekran()
        if metinler and PAKET in paketler:
            return paketler, metinler
        if i + 1 < deneme:
            time.sleep(0.7)
    return paketler, metinler

def video_imzasi(metinler):
    """Aynı videoyu başka videodan ayıran kısa imza (kaydırma ilerledi mi?)."""
    kullanici = next((m for m in metinler if m.startswith("@")), "")
    hesap = next((m[:-len(" profile")].strip() for m in metinler if m.endswith(" profile")), "")
    begeni = next((m for m in metinler if m.startswith("Like video ")), "")
    aciklama = max((m for m in metinler if len(m) > 25), key=len, default="")
    return (kullanici, hesap, begeni, aciklama[:200])

def sekmeye_dokun():
    """Akıştaki 'For You' / 'Sana Özel' sekmesine dokunmayı dener."""
    ds = dugumler()
    adaylar = [x for x in ds
               if x.get("packageName") not in (None, "gesture", "com.android.systemui")
               and gorunur(x) and etiket(x).lower() in ("for you", "sana özel")]
    tik = [x for x in adaylar if x.get("clickable")]
    secim = tik or adaylar
    # Aynı sekme iki düğüm olarak gelebilir (metin + görünüm); merkezleri aynıysa tek say.
    merkezler = []
    for x in secim:
        m = merkez(x)
        if m is not None and m not in merkezler:
            merkezler.append(m)
    if len(merkezler) != 1:
        return False
    return dokun_xy(secim[0]) or dokun_dugum(secim[0])

def kapat_dogrudan(metinler):
    """Zararsız alt sayfa (ör. telefon ekleme isteği) açıksa Close düğmesine bas."""
    kat = " | ".join(m.lower() for m in metinler)
    if not any(k in kat for k in ("add your phone number", "add phone", "extra security")):
        return False
    ds = dugumler()
    kapat = [x for x in ds
             if x.get("packageName") not in (None, "gesture", "com.android.systemui")
             and gorunur(x) and etiket(x).lower() == "close"]
    if len(kapat) != 1:
        return False
    return dokun_xy(kapat[0]) or dokun_dugum(kapat[0])

def _baska_uygulama(paketler):
    return bool(set(paketler) - {"gesture", "com.android.systemui", PAKET})

def _tiktok_uyandir():
    """Ekran uyumuş olabilir: uyandır; kilit ekranıysa yukarı kaydır ve TikTok'u aç.
    Başka bir uygulama öndeyse hiçbir şeye dokunmadan döner."""
    cagir("POST", "/press_key", key="wake"); time.sleep(1.0)
    paketler, metinler = ekran_oku(2)
    if PAKET in paketler:
        return paketler, metinler
    if durum(metinler) == "uyari" or _baska_uygulama(paketler):
        return paketler, metinler
    # Ekran ağacı boşsa uyku/kilit ekranı olabilir: tableti uyandır.
    cagir("POST", "/swipe", direction="up", distance="long"); time.sleep(1.2)
    paketler, metinler = ekran_oku(2)
    if PAKET in paketler:
        return paketler, metinler
    if durum(metinler) == "uyari" or _baska_uygulama(paketler):
        return paketler, metinler
    cagir("POST", "/open_app", package=PAKET); time.sleep(3.5)
    return ekran_oku()

def geri_guvenli(metinler):
    """Geri tuşu yalnız tanınan ekranda: profil, yorum, arama ekranları, video."""
    return durum_arama(metinler) in ("profil", "yorum", "arama_sonuc", "arama_giris", "arama_akis")

def akis_kurtar():
    """Akış dışı ama zararsız ekranda (yorum paneli, profil, alt sayfa) önce geri
    tuşu veya For You sekmesiyle akışa dönmeyi dene. Uyarı/doğrulama/giriş
    ekranında dur. Dönüş: (durum, paketler, metinler).
    """
    paketler, metinler = ekran_oku()
    if PAKET not in paketler:
        paketler, metinler = _tiktok_uyandir()
        if PAKET not in paketler:
            return ("uyari" if durum(metinler) == "uyari" else "paket"), paketler, metinler
    for i in range(6):
        d = durum(metinler)
        if d in ("feed", "uyari"):
            return d, paketler, metinler
        if d == "kamera":
            d, paketler, metinler = kameradan_cik()
            if d in ("feed", "uyari", "paket", "kamera"):
                return d, paketler, metinler
            continue
        if d == "yorum":
            # Yorum paneli açık: geri tuşu paneli kapatır, aynı videoya döner.
            cagir("POST", "/press_key", key="back"); time.sleep(0.8)
        elif kapat_dogrudan(metinler):
            time.sleep(0.9)
        elif sekmeye_dokun():
            time.sleep(0.9)
        elif geri_guvenli(metinler):
            cagir("POST", "/press_key", key="back"); time.sleep(0.8)
        else:
            return d, paketler, metinler
        paketler, metinler = ekran_oku()
        if PAKET not in paketler:
            if durum(metinler) == "uyari":
                return "uyari", paketler, metinler
            # Profil/yorum/alt sayfadan geri çıkılmış olabilir: TikTok'u yeniden öne getir.
            cagir("POST", "/open_app", package=PAKET); time.sleep(3.0)
            paketler, metinler = ekran_oku()
            if PAKET not in paketler:
                return "paket", paketler, metinler
    return durum(metinler), paketler, metinler

def kaydir_ve_dogrula(onceki_imza, ilk_mesafe=None, hedef="feed", kontrol=None, kurtar=None):
    """Kaydır ve ekranın gerçekten başka videoya geçtiğini doğrula.
    Aynı video kalırsa daha uzun mesafeyle tekrar dener; yorum paneli/profil gibi
    zararsız ekranda akışa dönmeyi dener; uyarı/giriş görürse durdurur.
    Arama akışında hedef="arama_akis" ve kurtarma yoktur (beklenmeyen ekranda durur).
    Dönüş: (durum, ilerledi, paketler, metinler, mesafe).
    """
    kontrol = kontrol or durum
    if kurtar is None and hedef == "feed":
        kurtar = akis_kurtar
    ilk = ilk_mesafe or mesafe()
    merdiven = {"short": ["medium", "long", "long"],
                "medium": ["medium", "long", "long"],
                "long": ["long", "long", "long"]}
    denemeler = [ilk] + merdiven.get(ilk, ["long", "long"])
    paketler, metinler, kullanilan = set(), [], ilk
    for i, m in enumerate(denemeler):
        kullanilan = m
        cagir("POST", "/swipe", direction="up", distance=m)
        time.sleep(random.uniform(0.9, 1.6) if i < 2 else random.uniform(1.0, 1.8))
        paketler, metinler = ekran_oku()
        if PAKET not in paketler:
            cagir("POST", "/press_key", key="wake"); time.sleep(1.2)
            paketler, metinler = ekran_oku()
            if PAKET not in paketler:
                return "paket", False, paketler, metinler, kullanilan
        d = kontrol(metinler)
        if d == "uyari":
            return d, False, paketler, metinler, kullanilan
        if d == hedef:
            if video_imzasi(metinler) != onceki_imza:
                return d, True, paketler, metinler, kullanilan
            continue
        if kurtar is None:
            return d, False, paketler, metinler, kullanilan
        # Feed değil ama zararsız olabilir: akışa dönmeyi dene.
        d, paketler, metinler = kurtar()
        if d != hedef:
            return d, False, paketler, metinler, kullanilan
        if video_imzasi(metinler) != onceki_imza:
            return d, True, paketler, metinler, kullanilan
    return "ilerlemedi", False, paketler, metinler, kullanilan

def bekleme():
    r = random.random()
    if r < 0.08: return random.uniform(2, 5)
    if r < 0.68: return random.uniform(6, 18)
    if r < 0.93: return random.uniform(18, 38)
    return random.uniform(38, 65)

def mesafe():
    r = random.random()
    return "short" if r < 0.25 else ("medium" if r < 0.55 else "long")

YORUMLAR = (
    (("kali", "cybersecurity", "hacking"), "Good breakdown, learned something new."),
    (("ubuntu", "debian", "fedora", "arch", "distro"), "Nice, Linux makes this so much easier."),
    (("docker", "devops", "cloud"), "This really simplifies the setup, thanks."),
    (("python", "coding", "programming", "git"), "Clean explanation, this helps a lot."),
    (("server", "homelab", "ssh", "network", "raspberry"), "Great tip, thanks for sharing."),
    (("terminal", "bash", "shell", "command", "linux"), "Useful tip, thanks for sharing."),
)

def kelime_var(metin, anahtarlar):
    """Anahtar kelimeyi kelime başından arar: 'arch' -> 'search' eşleşmez."""
    return any(re.search(r"(?<![a-z0-9])" + re.escape(k), metin) for k in anahtarlar)

def yorum_metni(aciklama):
    alt = aciklama.translate(TR).lower()
    for anahtarlar, metin in YORUMLAR:
        if kelime_var(alt, anahtarlar):
            return metin
    return "Great video, thanks for sharing."

def dugumler():
    d = cagir("GET", "/screen"); d = d.get("data") or d
    return list(gez(d.get("tree") or []))

def etiket(x):
    return temiz(x.get("text") or x.get("contentDescription") or "")

def bul(dugum_liste, icerir, haric=()):
    es = [x for x in dugum_liste
          if x.get("packageName") not in (None, "gesture", "com.android.systemui")
          and any(k in etiket(x).lower() for k in icerir)
          and not any(h in etiket(x).lower() for h in haric)]
    tik = [x for x in es if x.get("clickable")]
    return tik or es

def gorunur(x):
    # Akista sonraki videolar da yuklu olur; yalniz ekrandaki (2560x1600) dugum gecerli
    b = x.get("bounds") or {}
    if b:
        cx, cy = (b.get("left", 0) + b.get("right", 0)) // 2, (b.get("top", 0) + b.get("bottom", 0)) // 2
    else:
        try:
            l, tp, r, bt = map(int, str(x.get("nodeId", "")).split("_")[-4:])
            cx, cy = (l + r) // 2, (tp + bt) // 2
        except ValueError:
            return True
    return 0 <= cx <= 2560 and 0 <= cy <= 1600

def merkez(x):
    b = x.get("bounds") or {}
    if b:
        return (b.get("left", 0) + b.get("right", 0)) // 2, (b.get("top", 0) + b.get("bottom", 0)) // 2
    try:
        l, tp, r, bt = map(int, str(x.get("nodeId", "")).split("_")[-4:])
    except ValueError:
        return None
    return (l + r) // 2, (tp + bt) // 2

def dokun_xy(x):
    m = merkez(x)
    if m is None:
        return dokun_dugum(x)
    cx, cy = m
    r = cagir("POST", "/tap", x=cx, y=cy)
    d = r.get("data") or r
    return bool(d.get("success")) if isinstance(d, dict) else False

def dokun_dugum(x):
    """Dokunma başarılıysa True. Köprü hatası ({"error": ...}, HTTP 400/500)
    veya boş yanıt başarı sayılmaz: yoksa beğenilmeyen video "begendi" yazılırdı."""
    r = cagir("POST", "/tap", nodeId=x.get("nodeId"))
    d = r.get("data") or r
    return isinstance(d, dict) and d.get("success") is True

def begen(dugum_liste):
    es = [x for x in bul(dugum_liste, ("like video",), ("unlike",))
          if not x.get("checked") and gorunur(x)]
    if len(es) != 1:
        return False
    return dokun_dugum(es[0])

GONDER = ("post", "post comment", "send", "send comment", "send reply")

def gonder_dugmesi(ds):
    """Gönder düğmesini tam etiketle seçer: yorum metninde geçen 'post' kelimesi
    (ör. 'nice post') veya 'Posts' sekmesi gönder düğmesi sanılmaz."""
    return [x for x in ds
            if x.get("packageName") not in (None, "gesture", "com.android.systemui")
            and etiket(x).lower() in GONDER]

def _geri(ds):
    """Geri tuşu yalnız son okunan ekran TikTok'a aitse."""
    if any(x.get("packageName") == PAKET for x in ds):
        cagir("POST", "/press_key", key="back")

def yorum_yap(metin, dogrula=None):
    # Yorum dugmesi tek degilse dokunma; dogrula ayni ekran okumasinda video kimligini denetler
    ds = dugumler()
    if dogrula is not None and not dogrula(ds):
        return False
    es = [x for x in bul(ds, ("comment",), ("community",)) if gorunur(x)]
    if len(es) != 1:
        return False
    if not dokun_dugum(es[0]):
        return False
    time.sleep(random.uniform(1.5, 2.5))
    ds = dugumler()
    if uyari_var([etiket(x) for x in ds]):
        _geri(ds); return False
    # Giris kutusu tiklanabilir degil: koordinatla dokunulur (canli dogrulandi)
    giris = [x for x in ds if x.get("editable") and gorunur(x)] or \
            [x for x in bul(ds, ("add comment", "add a comment", "say something")) if gorunur(x)]
    if len(giris) != 1:
        _geri(ds); return False
    if not dokun_xy(giris[0]):
        _geri(ds); return False
    time.sleep(random.uniform(1.0, 1.6))
    # Odak gec oturabilir: yazma basarisizsa bir kez daha dene
    r = cagir("POST", "/type", text=metin)
    d = r.get("data") or r
    if not (isinstance(d, dict) and d.get("success")):
        time.sleep(1.2)
        r = cagir("POST", "/type", text=metin)
        d = r.get("data") or r
        if not (isinstance(d, dict) and d.get("success")):
            _geri(ds); time.sleep(0.8)
            _geri(ds); return False
    time.sleep(random.uniform(0.8, 1.5))
    # Gonder yalniz tam etiketle: koordinat yedegi paylas/mesaj/takip dugmesine basabilirdi.
    ds = dugumler()
    gonder = [x for x in gonder_dugmesi(ds) if gorunur(x)]
    gonder = [x for x in gonder if x.get("clickable")] or gonder
    if len({merkez(x) or x.get("nodeId") for x in gonder}) != 1:
        _geri(ds); time.sleep(0.8)
        _geri(ds); return False
    # Gonderim bir kez: TikTok listeyi gec gunceller, dogrulanamadi diye tekrar basilmaz
    if not dokun_xy(gonder[0]):
        return False
    time.sleep(random.uniform(1.5, 2.5))
    _geri(ds); time.sleep(0.8)
    return True

def _yaz_metin(metin):
    r = cagir("POST", "/type", text=metin, clearFirst=True)
    d = r.get("data") or r
    return isinstance(d, dict) and bool(d.get("success"))

def _arama_giris_dugumu(ds):
    giris = [x for x in ds if _uygulama_dugumu(x) and x.get("editable") and gorunur(x)]
    tekil = _tekil_sec(giris)
    if len(tekil) == 1:
        return tekil[0]
    aday = [x for x in ds if _uygulama_dugumu(x) and gorunur(x) and x.get("clickable")
            and (etiket(x).strip().lower().startswith("search") or etiket(x).strip().lower() == "ara")
            and (merkez(x) or (0, 9999))[1] < 500]
    tekil = _tekil_sec(aday)
    if len(tekil) == 1:
        return tekil[0]
    if tekil and all(sinir(x) for x in tekil):
        return max(tekil, key=lambda x: (sinir(x)[2] - sinir(x)[0]))
    return None

def _arama_gonder(terim):
    """Yazılan terimi gönder: klavye eylem tuşu, üstteki Search düğmesi ya da öneri satırı."""
    denenen = set()
    for asama in ("klavye", "ust", "oneri"):
        paketler, metinler = ekran_oku()
        if PAKET not in paketler:
            paketler, metinler = _tiktok_uyandir()
        if PAKET not in paketler:
            return "paket", paketler, metinler
        d = durum_arama(metinler)
        if d in ("arama_sonuc", "arama_akis", "uyari", "kamera", "feed"):
            return d, paketler, metinler
        ds = dugumler()
        adaylar = []
        if asama == "klavye":
            adaylar = [x for x in ds if _uygulama_dugumu(x) and gorunur(x) and x.get("clickable")
                       and etiket(x).strip().lower() in ("search", "go", "enter", "done", "send", "ara", "git")
                       and (merkez(x) or (0, 0))[1] >= 800]
            adaylar = sorted(_tekil_sec(adaylar), key=lambda x: merkez(x)[1], reverse=True)
        elif asama == "ust":
            adaylar = [x for x in ds if _uygulama_dugumu(x) and gorunur(x) and x.get("clickable")
                       and not x.get("editable")
                       and etiket(x).strip().lower() in ("search", "ara")
                       and (merkez(x) or (0, 9999))[1] < 500]
            adaylar = _tekil_sec(adaylar)
        else:
            adaylar = [x for x in ds if _uygulama_dugumu(x) and gorunur(x) and x.get("clickable")
                       and terim.lower() in etiket(x).lower()
                       and (merkez(x) or (0, 0))[1] > 100]
            adaylar = _tekil_sec(adaylar)
            adaylar.sort(key=lambda x: (0 if "search" in etiket(x).lower() else 1, merkez(x)[1]))
        x = next((y for y in adaylar if merkez(y) not in denenen), None)
        if x is None:
            continue
        denenen.add(merkez(x))
        if not dokun_xy(x):
            continue
        time.sleep(random.uniform(1.4, 2.2))
        paketler, metinler = ekran_oku(2)
        if PAKET not in paketler:
            paketler, metinler = _tiktok_uyandir()
        d = durum_arama(metinler) if PAKET in paketler else "paket"
        if d in ("arama_sonuc", "arama_akis", "uyari", "kamera", "paket", "feed"):
            return d, paketler, metinler
    paketler, metinler = ekran_oku()
    d = durum_arama(metinler) if PAKET in paketler else "paket"
    return d, paketler, metinler

def video_sekmesine_git():
    paketler, metinler = ekran_oku()
    if PAKET not in paketler:
        paketler, metinler = _tiktok_uyandir()
    if PAKET not in paketler:
        return "paket", paketler, metinler
    d = durum_arama(metinler)
    if d in ("uyari", "kamera", "arama_akis"):
        return d, paketler, metinler
    if d != "arama_sonuc":
        return d, paketler, metinler
    ds = dugumler()
    aday = [x for x in ds if _uygulama_dugumu(x) and gorunur(x) and not x.get("editable")
            and etiket(x).strip().lower() in ("videos", "videolar")]
    tik = [x for x in aday if x.get("clickable") and (merkez(x) or (0, 9999))[1] < 500]
    tekil = _tekil_sec(tik or aday)
    if len(tekil) != 1:
        return "videos_sekmesi_yok", paketler, metinler
    if not dokun_xy(tekil[0]):
        return "videos_dokunulmadi", paketler, metinler
    # 21.12 canlı: sekme geçişi ve erişilebilirlik ağacı geç güncelleniyor.
    time.sleep(random.uniform(3.0, 4.0))
    paketler, metinler = ekran_oku(2)
    if PAKET not in paketler:
        paketler, metinler = _tiktok_uyandir()
    if PAKET not in paketler:
        return "paket", paketler, metinler
    d = durum_arama(metinler)
    if d in ("uyari", "kamera"):
        return d, paketler, metinler
    if d == "arama_akis":
        return "arama_akis", paketler, metinler
    if d != "arama_sonuc":
        return d, paketler, metinler
    return "videos_sonuc", paketler, metinler

def _live_mi(kart, ds):
    """Kartın alt ağacında ya da alanının içinde LIVE rozeti var mı?"""
    l, t, r, b = sinir(kart)
    icindekiler = list(gez(kart))
    for y in ds:
        m = merkez(y)
        if m and l <= m[0] <= r and t <= m[1] <= b:
            icindekiler.append(y)
    return any(re.search(r"\b(live|canlı)\b", etiket(y).lower()) for y in icindekiler)

def _video_kartlari(ds):
    aday = []
    for x in ds:
        if not _uygulama_dugumu(x) or not x.get("clickable") or not gorunur(x):
            continue
        s = sinir(x)
        if not s:
            continue
        l, t, r, b = s
        if (r - l) < 250 or (b - t) < 250:
            continue
        cx, cy = (l + r) // 2, (t + b) // 2
        if cy < 350 or cy > 1400:
            continue
        et = etiket(x).strip().lower()
        if et in ("top", "videos", "videolar", "users", "kullanıcılar", "sounds", "sesler",
                  "hashtags", "etiketler", "places", "konumlar", "home", "friends", "create",
                  "inbox", "profile", "search", "for you", "following") or _live_mi(x, ds):
            continue
        aday.append(x)
    return _tekil_sec(aday)

def _izgara_bekle(deneme=5):
    """Videos ızgarası (sekmelerin hemen altında yan yana kartlar) geç yükleniyor:
    görünene kadar sınırlı süre bekler; görünmezse eldeki kartlarla sürer."""
    for _ in range(deneme):
        if sum(1 for x in _video_kartlari(dugumler()) if sinir(x)[1] < 400) >= 2:
            return True
        time.sleep(2.0)
    return False

def ilk_videoyu_ac():
    paketler, metinler = ekran_oku()
    _izgara_bekle()
    for deneme in range(3):
        ds = dugumler()
        kartlar = [x for x in _video_kartlari(ds) if sinir(x)]
        kartlar.sort(key=lambda x: (sinir(x)[1], sinir(x)[0]))
        if kartlar:
            if not dokun_xy(kartlar[0]):
                return "video_dokunulmadi", paketler, metinler
            time.sleep(random.uniform(1.8, 2.5))
            paketler, metinler = ekran_oku(3)
            if PAKET not in paketler:
                paketler, metinler = _tiktok_uyandir()
            if PAKET not in paketler:
                return "paket", paketler, metinler
            d = durum_arama(metinler)
            if d == "arama_sonuc":
                time.sleep(2.0)
                paketler, metinler = ekran_oku(2)
                d = durum_arama(metinler)
                # Kart yüklenmeden dokunulmuş olabilir: hâlâ sonuçlardaysa yeniden dene.
                if d == "arama_sonuc" and deneme < 2:
                    continue
            return d, paketler, metinler
        if deneme < 2:
            time.sleep(1.0)
            paketler, metinler = ekran_oku(2)
    return "video_yok", paketler, metinler

def _etiketsiz_arama_simgesi(ds):
    """Tablette arama simgesinin etiketi yok (21.12 canlı: ImageView, 2500,129).
    Yalnız sağ üst köşe; sol üstteki benzer simge (LIVE) seçilmez."""
    return [x for x in ds if _uygulama_dugumu(x) and x.get("clickable") and not etiket(x)
            and x.get("className") == "android.widget.ImageView"
            and (merkez(x) or (0, 0))[0] > 2350 and (merkez(x) or (0, 9999))[1] < 220]

def aramaya_gir(terim):
    """For You akışından aramaya gir, terimi yaz, sonuçlarda Videos sekmesindeki
    ilk videoyu aç. Her adımda ekran doğrulanır; uyarıda durur, kamera ekranını kapatır."""
    paketler, metinler = ekran_oku()
    if PAKET not in paketler:
        paketler, metinler = _tiktok_uyandir()
    if PAKET not in paketler:
        return "paket", paketler, metinler
    if durum(metinler) != "feed":
        return "feed_degil", paketler, metinler
    d = "simge_yok"
    for deneme in range(2):
        ds = dugumler()
        aday = [x for x in ds if _uygulama_dugumu(x) and gorunur(x)
                and etiket(x).strip().lower() in ("search", "ara")]
        tik = [x for x in aday if x.get("clickable")]
        if not _dokun_tekil(tik or aday or _etiketsiz_arama_simgesi(ds)):
            return "simge_yok", paketler, metinler
        time.sleep(random.uniform(1.0, 1.8))
        paketler, metinler = ekran_oku()
        if PAKET not in paketler:
            paketler, metinler = _tiktok_uyandir()
        if PAKET not in paketler:
            return "paket", paketler, metinler
        d = durum_arama(metinler)
        if d == "kamera":
            d, paketler, metinler = kameradan_cik()
            if d == "uyari":
                return "uyari", paketler, metinler
            if d == "feed" and deneme == 0:
                continue
            return d, paketler, metinler
        break
    if d != "arama_giris":
        return d, paketler, metinler
    ds = dugumler()
    giris = _arama_giris_dugumu(ds)
    if giris is None:
        return "giris_yok", paketler, metinler
    dokun_xy(giris); time.sleep(random.uniform(0.5, 0.9))
    if not _yaz_metin(terim):
        ds = dugumler()
        giris = _arama_giris_dugumu(ds)
        if giris is None or not dokun_xy(giris):
            return "yazilamadi", paketler, metinler
        time.sleep(random.uniform(0.6, 1.0))
        if not _yaz_metin(terim):
            return "yazilamadi", paketler, metinler
    time.sleep(random.uniform(0.7, 1.2))
    d, paketler, metinler = _arama_gonder(terim)
    if d != "arama_sonuc":
        return d, paketler, metinler
    d, paketler, metinler = video_sekmesine_git()
    if d == "arama_akis":
        return d, paketler, metinler
    if d != "videos_sonuc":
        return d, paketler, metinler
    return ilk_videoyu_ac()

def for_youya_don(deneme=6):
    """Arama sonuç/akış ekranından doğrulanmış geri tuşlarıyla For You akışına dön."""
    paketler, metinler = ekran_oku()
    for i in range(max(1, deneme)):
        if PAKET not in paketler:
            paketler, metinler = _tiktok_uyandir()
        if PAKET not in paketler:
            return "paket", paketler, metinler
        d = durum(metinler)
        if d == "feed":
            return "feed", paketler, metinler
        if d == "uyari":
            return "uyari", paketler, metinler
        if d == "kamera":
            d, paketler, metinler = kameradan_cik()
            if d == "feed":
                return "feed", paketler, metinler
            if d in ("uyari", "paket", "kamera"):
                return d, paketler, metinler
            continue
        if not geri_guvenli(metinler):
            return d, paketler, metinler
        cagir("POST", "/press_key", key="back")
        time.sleep(random.uniform(0.8, 1.3))
        paketler, metinler = ekran_oku()
    return durum(metinler), paketler, metinler

def arama_terimleri(a):
    if "--arama" not in a:
        return []
    i = a.index("--arama")
    if i + 1 >= len(a):
        return []
    return list(dict.fromkeys(t.strip() for t in a[i + 1].split(",") if t.strip()))

def arama_terim_sec(terimler):
    if not terimler:
        return []
    return random.sample(terimler, random.randint(1, min(2, len(terimler))))

KONTROL_METNI = ("add or remove", "read or add", "add comment", "sound:", "original sound",
                 "like video", "unlike", "share video", "contains:", "follow ")

def _meta(metinler):
    """(hesap, begeni etiketi, aciklama)"""
    hesap = next((m[:-len(" profile")].strip() for m in metinler if m.endswith(" profile")), "")
    hesap = hesap or next((m for m in metinler if m.startswith("@")), "")
    begeni = next((m for m in metinler if m.startswith("Like video ")), "")
    aciklama = max((m for m in metinler if len(m) > 25 and not m.lower().startswith(KONTROL_METNI)),
                   key=len, default="")
    return hesap, begeni, aciklama

def ekran_videosu(ds):
    """Yalnız ekrandaki videonun (hesap, begeni, aciklama) kimliği; komşu (ön yüklenmiş,
    ekran dışı ya da sıfır yükseklikli) düğümler sayılmaz. Belirsizse None."""
    gorunen = []
    for x in ds:
        s = sinir(x)
        if x.get("packageName") != PAKET or not gorunur(x) or (s and (s[2] <= s[0] or s[3] <= s[1])):
            continue
        gorunen.append(x)
    metinler = [m for m in (etiket(x) for x in gorunen) if m]
    begeniler = {merkez(x) or x.get("nodeId") for x in gorunen
                 if re.match(r"(like|unlike) video\b", etiket(x).lower())}
    hesaplar = {m for m in metinler if m.endswith(" profile")}
    if len(begeniler) != 1 or len(hesaplar) != 1 or uyari_var(metinler):
        return None
    if any(m.lower() in ("comments", "reply") for m in metinler):
        return None
    return _meta(metinler)

def video_isle(metinler, kaynak, ayarlar, durum_d):
    kimlik = ekran_videosu(dugumler())
    hesap, begeni, aciklama = kimlik or _meta(metinler)
    alt = aciklama.translate(TR).lower()
    aday = kelime_var(alt, ILGI)
    sure = bekleme(); durum_d["sayi"] += 1; sayi = durum_d["sayi"]
    begendi, yorum = False, ""
    # Kimlik belirsizse hiçbir eylem yok; her eylemden hemen önce yeniden doğrulanır.
    if aday and kimlik:
        if random.random() < ayarlar["begeni_oran"]:
            ds = dugumler()
            if ekran_videosu(ds) == kimlik:
                begendi = begen([x for x in ds if x.get("packageName") == PAKET])
                time.sleep(random.uniform(0.6, 1.4))
        if (random.random() < ayarlar["yorum_oran"] and durum_d["yorum_sayi"] < ayarlar["yorum_max"]
                and hesap and hesap not in durum_d["yorum_hesaplar"]):
            def ayni_video(ds):
                simdi = ekran_videosu(ds)
                # Beğeniden sonra sayaç değişir: hesap ve açıklama karşılaştırılır.
                return bool(simdi) and (simdi[0], simdi[2]) == (kimlik[0], kimlik[2])
            yorum_aday = yorum_metni(aciklama)
            if yorum_yap(yorum_aday, ayni_video):
                yorum = yorum_aday
                durum_d["yorum_sayi"] += 1
                durum_d["yorum_hesaplar"].add(hesap)
            time.sleep(random.uniform(0.6, 1.4))
    kayit = {"video": sayi, "hesap": hesap, "aciklama": aciklama[:200],
             "begeni": begeni.replace("Like video ", "").replace(" likes", "").replace(" like", ""),
             "aday": aday, "begendi": begendi, "yorum": yorum,
             "bekleme_sn": round(sure, 1), "tarih": time.strftime("%Y-%m-%d"),
             "saat": time.strftime("%H:%M:%S"), "kaynak": kaynak,
             "kimlik": bool(kimlik)}
    durum_d["kayitlar"].append(kayit)
    if aday:
        durum_d["adaylar"].append(kayit)
    print(json.dumps(kayit, ensure_ascii=False), flush=True)
    return kayit, sure

def _gez(bitis_dongu, kaynak, hedef, kontrol, ayarlar, durum_d, kurtar=None):
    while time.time() < bitis_dongu:
        paketler, metinler = ekran_oku()
        if PAKET not in paketler:
            paketler, metinler = _tiktok_uyandir()
        if PAKET not in paketler:
            return "paket", f"ön plan değişti {sorted(paketler)}"
        d = kontrol(metinler)
        if d == "kamera":
            d, paketler, metinler = kameradan_cik()
            if d == "uyari":
                return "uyari", "kamera kapatma sonrası uyarı/doğrulama: " + " | ".join(metinler)[:200]
            if d != hedef:
                return d, "kamera kapatıldı, akış doğrulanamadı: " + " | ".join(metinler)[:200]
        if d != hedef:
            if kurtar is not None and d not in ("uyari", "paket"):
                d, paketler, metinler = kurtar()
                if d == "uyari":
                    return d, "akış dışı/uyarı ekranı: " + " | ".join(metinler)[:200]
                if d != hedef:
                    return d, "akışa dönülemedi: " + " | ".join(metinler)[:200]
            else:
                ad = "akış dışı/uyarı ekranı" if d == "uyari" else f"akış dışı ekran ({d})"
                return d, ad + ": " + " | ".join(metinler)[:200]
        _kayit, sure = video_isle(metinler, kaynak, ayarlar, durum_d)
        time.sleep(sure)
        if random.random() < 0.07: time.sleep(random.uniform(5, 15))
        paketler, son = ekran_oku()
        d_son = kontrol(son)
        if d_son == "kamera":
            d_son, paketler, son = kameradan_cik()
            if d_son == "uyari":
                return d_son, "kamera kapatma sonrası uyarı/doğrulama: " + " | ".join(son)[:200]
            if d_son != hedef:
                return d_son, "kamera kapatıldı, akış doğrulanamadı: " + " | ".join(son)[:200]
        if PAKET not in paketler or d_son != hedef:
            if kurtar is not None and d_son not in ("uyari", "paket", "kamera"):
                d_son, paketler, son = kurtar()
            if d_son == "uyari":
                return d_son, "akış dışı/uyarı ekranı: " + " | ".join(son)[:200]
            if d_son != hedef:
                return d_son, "kaydırma öncesi ekran akış değil: " + " | ".join(son)[:200]
        d_son, ilerledi, paketler, son, _ = kaydir_ve_dogrula(
            video_imzasi(son), mesafe(), hedef=hedef, kontrol=kontrol, kurtar=kurtar)
        if d_son == "uyari":
            return d_son, "akış dışı/uyarı ekranı: " + " | ".join(son)[:200]
        if d_son == "kamera":
            d2, paketler, son = kameradan_cik()
            if d2 == "uyari":
                return "uyari", "kamera kapatma sonrası uyarı/doğrulama: " + " | ".join(son)[:200]
            return "kamera", "kamera ekranına düşüldü, kapatıldı; durum=" + str(d2) + ": " + " | ".join(son)[:200]
        if d_son == "paket":
            return "paket", f"ön plan değişti {sorted(paketler)}"
        if not ilerledi:
            return "ilerlemedi", "kaydırma ilerlemedi: " + " | ".join(son)[:200]
    return "tamam", ""

def arama_fazi(bitis_arama, bitis, terimler, ayarlar, durum_d):
    secilen = arama_terim_sec(terimler)
    if not secilen:
        return True, ""
    faz_baslangic = time.time()
    toplam = max(0.0, bitis_arama - faz_baslangic)
    for i, terim in enumerate(secilen):
        if time.time() >= min(bitis_arama, bitis):
            break
        terim_bitis = faz_baslangic + toplam * (i + 1) / len(secilen)
        paketler, metinler = ekran_oku()
        if PAKET not in paketler:
            paketler, metinler = _tiktok_uyandir()
        if PAKET not in paketler:
            return False, f"arama öncesi ön plan değişti {sorted(paketler)}"
        if durum(metinler) != "feed":
            return False, "arama öncesi akış değil: " + " | ".join(metinler)[:200]
        d, paketler, metinler = aramaya_gir(terim)
        if d == "simge_yok" and durum(metinler) == "feed":
            # Hiçbir yere dokunulmadı, hâlâ doğrulanmış akıştayız: For You gezisi sürer.
            print("Arama atlandı: arama simgesi bulunamadı", flush=True)
            return True, ""
        if d != "arama_akis":
            return False, f"aramaya girilemedi ({d}): " + " | ".join(metinler)[:200]
        kod, mesaj = _gez(min(terim_bitis, bitis), f"arama:{terim}", "arama_akis",
                          durum_arama, ayarlar, durum_d, kurtar=None)
        if kod != "tamam":
            return False, mesaj
        d, paketler, metinler = for_youya_don()
        if d != "feed":
            return False, f"For You'ya dönülemedi ({d}): " + " | ".join(metinler)[:200]
    return True, ""

def kayit_yaz(gunluk, durum_d):
    if not gunluk:
        return
    kayitlar, adaylar = durum_d["kayitlar"], durum_d["adaylar"]
    pathlib.Path(gunluk).parent.mkdir(parents=True, exist_ok=True)
    with open(gunluk, "a", encoding="utf-8") as f:
        for k in kayitlar: f.write(json.dumps(k, ensure_ascii=False) + "\n")
    if adaylar:
        kok = pathlib.Path(gunluk).parent
        with open(kok / "tiktok-adaylar.jsonl", "a", encoding="utf-8") as f:
            for k in adaylar: f.write(json.dumps(k, ensure_ascii=False) + "\n")
        gun = time.strftime("%Y-%m-%d")
        hepsi, gorulen = [], set()
        for satir in (kok / "tiktok-adaylar.jsonl").read_text(encoding="utf-8").splitlines():
            try: k = json.loads(satir)
            except ValueError: continue
            if k.get("tarih") != gun: continue
            anahtar = (k.get("hesap"), k.get("aciklama"))
            if anahtar in gorulen: continue
            gorulen.add(anahtar); hepsi.append(k)
        aday_dosya = kok / f"tiktok-adaylar-{gun}.md"
        satirlar = ["# TikTok beğeni/yorum adayları — " + gun, ""]
        for i, k in enumerate(hepsi, 1):
            satirlar.append(f"{i}. [ ] **{k.get('hesap') or '?'}** ({k.get('begeni','')} beğeni) — {k.get('aciklama')}")
        aday_dosya.write_text("\n".join(satirlar) + "\n", encoding="utf-8")

def uyut():
    try:
        cagir("POST", "/press_key", key="lock_screen")
    except Exception as e:
        print("Tablet uyutulamadı: " + type(e).__name__)

def _sonlandir(sinyal, _cerceve):
    raise SystemExit(128 + sinyal)

def main():
    a = sys.argv[1:]
    dakika = float(a[a.index("--dakika") + 1]) if "--dakika" in a else 10.0
    gunluk = a[a.index("--gunluk") + 1] if "--gunluk" in a else None
    # Pasif varsayılan (Nadia yöntemi): oran ancak bayrak açıkça verilirse >0.
    begeni_oran = float(a[a.index("--begeni-oran") + 1]) if "--begeni-oran" in a else 0.0
    yorum_oran = float(a[a.index("--yorum-oran") + 1]) if "--yorum-oran" in a else 0.0
    yorum_max = int(a[a.index("--yorum-max") + 1]) if "--yorum-max" in a else 2
    arama_listesi = arama_terimleri(a)
    if "--arama-oran" in a:
        arama_oran = float(a[a.index("--arama-oran") + 1])
    else:
        arama_oran = 0.5 if arama_listesi else 0.0
    arama_oran = max(0.0, min(1.0, arama_oran))
    durum_d = {"kayitlar": [], "adaylar": [], "sayi": 0, "yorum_sayi": 0, "yorum_hesaplar": set()}
    eski = {s: signal.signal(s, _sonlandir) for s in (signal.SIGTERM, signal.SIGHUP)}
    # Uyarı, hata veya SIGTERM ile çıkılsa da günlük yazılır ve tablet uyutulur.
    try:
        medya_hazirla()
        baslangic = time.time()
        bitis = baslangic + dakika * 60
        paketler, metinler = ekran_oku()
        if PAKET not in paketler:
            cagir("POST", "/open_app", package=PAKET); time.sleep(4)
            paketler, metinler = ekran_oku()
        if PAKET not in paketler:
            sys.exit(f"TikTok ön planda değil: {sorted(paketler)}")
        d = durum(metinler)
        if d == "uyari":
            sys.exit("TikTok akışta değil (uyarı veya farklı ekran): " + " | ".join(metinler)[:200])
        if d != "feed":
            d, paketler, metinler = akis_kurtar()
            if d != "feed":
                sys.exit("TikTok akışta değil (uyarı veya farklı ekran): " + " | ".join(metinler)[:200])
        ayarlar = {"begeni_oran": begeni_oran, "yorum_oran": yorum_oran, "yorum_max": yorum_max}
        durdu = False
        if arama_listesi and arama_oran > 0:
            arama_bitis = baslangic + (bitis - baslangic) * arama_oran
            tamam, mesaj = arama_fazi(arama_bitis, bitis, arama_listesi, ayarlar, durum_d)
            if not tamam:
                print("Durdu: " + mesaj); durdu = True
        if not durdu:
            kod, mesaj = _gez(bitis, "foryou", "feed", durum, ayarlar, durum_d, kurtar=akis_kurtar)
            if kod != "tamam":
                print("Durdu: " + mesaj)
    finally:
        for s in eski:
            signal.signal(s, signal.SIG_IGN)
        try:
            kayit_yaz(gunluk, durum_d)
        finally:
            uyut()
            for s, onceki in eski.items():
                signal.signal(s, onceki)
    print(json.dumps({"ozet": f"{durum_d['sayi']} video izlendi", "dakika": dakika,
                      "aday": len(durum_d["adaylar"]),
                      "begendi": sum(1 for k in durum_d["kayitlar"] if k.get("begendi")),
                      "yorum": durum_d["yorum_sayi"]}, ensure_ascii=False))

if __name__ == "__main__":
    main()
