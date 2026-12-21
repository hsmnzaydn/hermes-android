#!/usr/bin/env python3
"""Çevrimdışı testler: tiktok_gez.py begen / yorum_yap / yorum_metni."""
import tempfile
import unittest
from unittest import mock

import tiktok_gez as tg


def dugum(text=None, desc=None, paket="com.zhiliaoapp.musically", clickable=False,
          checked=None, editable=False, node_id=None, cocuklar=None):
    d = {"packageName": paket, "nodeId": node_id or (text or desc or "n")}
    if text is not None:
        d["text"] = text
    if desc is not None:
        d["contentDescription"] = desc
    if clickable:
        d["clickable"] = True
    if checked is not None:
        d["checked"] = checked
    if editable:
        d["editable"] = True
    if cocuklar:
        d["children"] = cocuklar
    return d


class FakeCagir:
    def __init__(self, ekranlar):
        self.ekranlar = list(ekranlar)
        self.taps = []
        self.diger = []

    def dugumler(self):
        return self.ekranlar.pop(0) if self.ekranlar else []

    def __call__(self, m, yol, **b):
        if yol == "/tap":
            self.taps.append(b.get("nodeId"))
            return {"data": {"success": True}}
        self.diger.append((m, yol, b))
        return {"data": {"success": True}}


class BegenTest(unittest.TestCase):
    def test_tek_like_dugumune_dokunur(self):
        ds = [
            dugum(text="Like video 12 likes", desc="Like video", clickable=True, checked=False, node_id="like1"),
            dugum(text="Comment 3", clickable=True, node_id="cmt"),
        ]
        f = FakeCagir([])
        with mock.patch.object(tg, "cagir", f):
            self.assertTrue(tg.begen(ds))
        self.assertEqual(f.taps, ["like1"])

    def test_isaretli_checked_dugume_dokunmaz(self):
        ds = [dugum(text="Like video", desc="Like video", clickable=True, checked=True, node_id="like1")]
        f = FakeCagir([])
        with mock.patch.object(tg, "cagir", f):
            self.assertFalse(tg.begen(ds))
        self.assertEqual(f.taps, [])

    def test_iki_aday_varsa_dokunmaz(self):
        ds = [
            dugum(text="Like video", desc="Like video", clickable=True, checked=False, node_id="like1"),
            dugum(text="Like video", desc="Like video", clickable=True, checked=False, node_id="like2"),
        ]
        f = FakeCagir([])
        with mock.patch.object(tg, "cagir", f):
            self.assertFalse(tg.begen(ds))
        self.assertEqual(f.taps, [])

    def test_unlike_dugumune_dokunmaz(self):
        ds = [dugum(text="Unlike video", desc="Unlike", clickable=True, checked=False, node_id="u1")]
        f = FakeCagir([])
        with mock.patch.object(tg, "cagir", f):
            self.assertFalse(tg.begen(ds))
        self.assertEqual(f.taps, [])

    def test_hic_like_yoksa_false(self):
        ds = [dugum(text="Comment 3", clickable=True, node_id="cmt")]
        f = FakeCagir([])
        with mock.patch.object(tg, "cagir", f):
            self.assertFalse(tg.begen(ds))
        self.assertEqual(f.taps, [])


class YorumTest(unittest.TestCase):
    def _calistir(self, ekranlar, metin="Clean explanation, this helps a lot."):
        f = FakeCagir(ekranlar)
        with mock.patch.object(tg, "dugumler", f.dugumler), \
                mock.patch.object(tg, "cagir", f), \
                mock.patch.object(tg.time, "sleep", lambda s: None):
            sonuc = tg.yorum_yap(metin)
        return sonuc, f

    def test_gonder_dugmesi_yoksa_false_ve_gonderim_yapmaz(self):
        acilis = [dugum(text="Comment", desc="Comment", clickable=True, node_id="cmt")]
        panel = [
            dugum(text="Add comment...", clickable=True, node_id="giris"),
            dugum(text="", editable=True, clickable=True, node_id="alan"),
        ]
        yazili = [
            dugum(text="", editable=True, clickable=True, node_id="alan"),
            dugum(text="Post video", clickable=True, node_id="postvid"),
        ]
        sonuc, f = self._calistir([acilis, panel, yazili])
        self.assertFalse(sonuc)
        self.assertNotIn("postvid", f.taps)
        self.assertTrue(any(y == "/press_key" for _, y, _ in f.diger))

    def test_tek_gonder_dugmesine_basar_true(self):
        acilis = [dugum(text="Comment", desc="Comment", clickable=True, node_id="cmt")]
        panel = [
            dugum(text="Add comment...", clickable=True, node_id="giris"),
            dugum(text="", editable=True, clickable=True, node_id="alan"),
        ]
        yazili = [
            dugum(text="", editable=True, clickable=True, node_id="alan"),
            dugum(text="Post comment", clickable=True, node_id="gonder"),
        ]
        sonuc, f = self._calistir([acilis, panel, yazili])
        self.assertTrue(sonuc)
        self.assertEqual(f.taps, ["cmt", "alan", "gonder"])
        self.assertIn(("POST", "/type", {"text": "Clean explanation, this helps a lot."}), f.diger)

    def test_iki_yorum_dugmesi_varsa_dokunmaz(self):
        acilis = [
            dugum(text="Comment", desc="Comment", clickable=True, node_id="cmt1"),
            dugum(text="Comments", desc="Comment", clickable=True, node_id="cmt2"),
        ]
        sonuc, f = self._calistir([acilis])
        self.assertFalse(sonuc)
        self.assertEqual(f.taps, [])

    def test_yorum_panelinde_uyari_cikarsa_durur(self):
        acilis = [dugum(text="Comment", desc="Comment", clickable=True, node_id="cmt")]
        panel = [dugum(text="Verify your account to comment", clickable=True, node_id="uyari")]
        sonuc, f = self._calistir([acilis, panel])
        self.assertFalse(sonuc)
        self.assertEqual(f.taps, ["cmt"])
        self.assertTrue(any(y == "/press_key" and b.get("key") == "back" for _, y, b in f.diger))

    def test_gonder_diger_videoyu_secmez(self):
        # "Post" kelimesi başka düğümde de geçse ("Posts from creator") yalnız tam
        # etiketli gönder düğmesine basılır, diğerine asla
        acilis = [dugum(text="Comment", desc="Comment", clickable=True, node_id="cmt")]
        panel = [
            dugum(text="", editable=True, clickable=True, node_id="alan"),
        ]
        yazili = [
            dugum(text="Post comment", clickable=True, node_id="gonder"),
            dugum(text="Posts from creator", clickable=True, node_id="yanlis"),
        ]
        sonuc, f = self._calistir([acilis, panel, yazili])
        self.assertTrue(sonuc)
        self.assertEqual(f.taps, ["cmt", "alan", "gonder"])
        self.assertNotIn("yanlis", f.taps)


class KopruHatasiTest(unittest.TestCase):
    """/tap hata dönerse (HTTP 400/500) dokunma başarılı sayılmamalı."""

    def _hatali(self, m, yol, **b):
        if yol == "/tap":
            return {"error": "Unknown nodeId"}
        return {"data": {"success": True}}

    def test_tap_hatali_donerse_begen_false(self):
        ds = [dugum(text="Like video 12 likes", desc="Like video", clickable=True,
                    checked=False, node_id="like1")]
        with mock.patch.object(tg, "cagir", self._hatali):
            self.assertFalse(tg.begen(ds))

    def test_tap_hatali_donerse_yorum_false_ve_geri_basmaz(self):
        acilis = [dugum(text="Comment", desc="Comment", clickable=True, node_id="cmt")]
        f = FakeCagir([])
        cagrilar = []

        def cagir(m, yol, **b):
            cagrilar.append((m, yol, b))
            return self._hatali(m, yol, **b)

        with mock.patch.object(tg, "dugumler", lambda: acilis), \
                mock.patch.object(tg, "cagir", cagir), \
                mock.patch.object(tg.time, "sleep", lambda s: None):
            self.assertFalse(tg.yorum_yap("Clean explanation, this helps a lot."))
        # yorum paneli hiç açılmadı: geri tuşuna basıp akıştan çıkmamalı
        self.assertFalse(any(y == "/press_key" for _, y, _ in cagrilar))
        self.assertFalse(any(y == "/type" for _, y, _ in cagrilar))


class GonderDugmesiTest(unittest.TestCase):
    """Gönder düğmesi tam etiketle seçilmeli: yorum satırındaki 'post' sayılmamalı."""

    def _calistir(self, yazili):
        acilis = [dugum(text="Comment", desc="Comment", clickable=True, node_id="cmt")]
        panel = [dugum(text="", editable=True, clickable=True, node_id="alan")]
        f = FakeCagir([acilis, panel, yazili])
        with mock.patch.object(tg, "dugumler", f.dugumler), \
                mock.patch.object(tg, "cagir", f), \
                mock.patch.object(tg.time, "sleep", lambda s: None):
            sonuc = tg.yorum_yap("Clean explanation, this helps a lot.")
        return sonuc, f

    def test_yorum_satirinda_post_gecse_de_gonder_dugmesini_secer(self):
        yazili = [
            dugum(text="nice post, thanks", clickable=True, node_id="yorum1"),
            dugum(text="Post", clickable=True, node_id="gonder"),
        ]
        sonuc, f = self._calistir(yazili)
        self.assertTrue(sonuc)
        self.assertEqual(f.taps, ["cmt", "alan", "gonder"])

    def test_iki_gonder_dugmesi_varsa_gondermez(self):
        yazili = [
            dugum(text="Post", clickable=True, node_id="g1"),
            dugum(text="Send", clickable=True, node_id="g2"),
        ]
        sonuc, f = self._calistir(yazili)
        self.assertFalse(sonuc)
        self.assertNotIn("g1", f.taps)
        self.assertNotIn("g2", f.taps)


class AkisTest(unittest.TestCase):
    """Ana döngü: koşu başına en çok yorum_max, hesap başına 1 yorum."""

    DS = [dugum(text="Like video 10 likes", desc="Like video", clickable=True,
                checked=False, node_id="like1"),
          dugum(text="Comment 4", desc="Comment", clickable=True, node_id="cmt")]

    def _kos(self, hesaplar, aciklama="Kali linux terminal tips and tricks for beginners",
             yorum_max=2, begeni_oran="1", yorum_oran="1", oranlari_ver=True):
        konum = {"i": 0}
        saat = {"v": 1000}

        def zaman():
            saat["v"] += 1
            return saat["v"]

        def ekran():
            h = hesaplar[min(konum["i"], len(hesaplar) - 1)]
            # Her kaydırma başka bir video gösterir (imza değişir); aynı hesapta
            # kalınan senaryolarda bile video farkını sıra numarası taşır.
            return ({"com.zhiliaoapp.musically"},
                    ["For You", "@kullanici", "Like video 10 likes", "Comment 4",
                     h + " profile", aciklama + " #" + str(konum["i"])])

        def cagir(m, yol, **b):
            if yol == "/swipe":
                konum["i"] += 1
            return {"success": True}

        yorumlar = []

        def yorum_yap(metin, dogrula=None):
            yorumlar.append(metin)
            return True

        ciktilar = []
        begeni_cagrilari = []

        def begen(ds):
            begeni_cagrilari.append(ds)
            return True

        def dugumler():
            h = hesaplar[min(konum["i"], len(hesaplar) - 1)]
            return self.DS + [dugum(text=h + " profile", node_id="hesap"),
                              dugum(text=aciklama + " #" + str(konum["i"]), node_id="aciklama")]

        argv = ["tiktok_gez.py", "--dakika", "3", "--yorum-max", str(yorum_max)]
        if oranlari_ver:
            argv += ["--begeni-oran", begeni_oran, "--yorum-oran", yorum_oran]
        with mock.patch.object(tg, "ekran", ekran), \
                mock.patch.object(tg, "dugumler", dugumler), \
                mock.patch.object(tg, "cagir", cagir), \
                mock.patch.object(tg, "yorum_yap", yorum_yap), \
                mock.patch.object(tg, "begen", begen), \
                mock.patch.object(tg.time, "sleep", lambda s: None), \
                mock.patch.object(tg.time, "time", zaman), \
                mock.patch.object(tg.sys, "argv", argv), \
                mock.patch("builtins.print", lambda *a, **k: ciktilar.append(a[0])):
            with mock.patch.object(tg, "medya_hazirla") as sessiz:
                tg.main()
                sessiz.assert_called_once_with()
        import json
        return yorumlar, json.loads(ciktilar[-1]), begeni_cagrilari

    def test_ayni_hesaba_ikinci_yorum_yok(self):
        yorumlar, ozet, _begeni_cagrilari = self._kos(["aynihesap"])
        self.assertEqual(len(yorumlar), 1)
        self.assertEqual(ozet["yorum"], 1)

    def test_kosu_basina_en_cok_yorum_max(self):
        yorumlar, ozet, _begeni_cagrilari = self._kos(["a", "b", "c", "d", "e", "f"], yorum_max=2)
        self.assertEqual(len(yorumlar), 2)
        self.assertEqual(ozet["yorum"], 2)

    def test_yorum_max_sifirsa_hic_yorum_yok(self):
        yorumlar, ozet, _begeni_cagrilari = self._kos(["a", "b", "c"], yorum_max=0)
        self.assertEqual(yorumlar, [])
        self.assertEqual(ozet["yorum"], 0)

    def test_oranlar_verilmezse_varsayilan_pasif_begeni_yorum_yok(self):
        # Nadia yöntemi: --begeni-oran/--yorum-oran yoksa aday videoda bile
        # beğeni çağrılmaz, hazır yorum metni kullanılmaz (oranlar 0).
        yorumlar, ozet, begeni_cagrilari = self._kos(["a", "b"], oranlari_ver=False)
        self.assertEqual(begeni_cagrilari, [])
        self.assertEqual(yorumlar, [])
        self.assertEqual(ozet["begendi"], 0)
        self.assertEqual(ozet["yorum"], 0)
        self.assertGreater(ozet["aday"], 0)  # video yine de aday sayılır; sadece etkileşim yok

    def test_ilgi_disi_videoda_begeni_yok(self):
        yorumlar, ozet, _begeni_cagrilari = self._kos(["a"], aciklama="Funny cat video compilation")
        self.assertEqual(ozet["begendi"], 0)
        self.assertEqual(ozet["aday"], 0)
        self.assertEqual(yorumlar, [])


class YorumMetniTest(unittest.TestCase):
    def test_konuya_gore_secer(self):
        self.assertEqual(tg.yorum_metni("Kali linux terminal tricks"), "Good breakdown, learned something new.")
        self.assertEqual(tg.yorum_metni("Ubuntu desktop tour"), "Nice, Linux makes this so much easier.")
        self.assertEqual(tg.yorum_metni("Docker compose setup"), "This really simplifies the setup, thanks.")
        self.assertEqual(tg.yorum_metni("Python tips"), "Clean explanation, this helps a lot.")
        self.assertEqual(tg.yorum_metni("My homelab tour"), "Great tip, thanks for sharing.")
        self.assertEqual(tg.yorum_metni("Bash tricks"), "Useful tip, thanks for sharing.")
        self.assertEqual(tg.yorum_metni("Funny cat video"), "Great video, thanks for sharing.")

    def test_turkce_karakterler(self):
        self.assertEqual(tg.yorum_metni("Sistem yönetimi ve sunucu İPUÇLARI"), "Great video, thanks for sharing.")
        self.assertEqual(tg.yorum_metni("İşletim sistemi Ubuntu"), "Nice, Linux makes this so much easier.")

    def test_yanlis_tetiklenmemeli(self):
        # "arch" -> "search", "git" -> "digital" gibi ek eşleşmeler konuyu yanlış seçmemeli
        self.assertEqual(tg.yorum_metni("Google search tricks"), "Great video, thanks for sharing.")
        self.assertEqual(tg.yorum_metni("Digital art timelapse"), "Great video, thanks for sharing.")


class AkisKurtarmaTest(unittest.TestCase):
    def test_zararsiz_ekranlar_uyari_degil(self):
        self.assertEqual(tg.durum(["For You", "Like video 2", "Comment 4"]), "feed")
        self.assertEqual(tg.durum(["Comments", "Add comment...", "Like video 2"]), "yorum")
        self.assertEqual(tg.durum(["Edit profile", "Followers", "Following"]), "profil")
        self.assertEqual(tg.durum(["Verify your identity", "For You"]), "uyari")
        self.assertEqual(tg.durum(["Log in to TikTok"]), "uyari")

    def test_yorum_panelinde_once_geri_basarak_akisa_doner(self):
        ekranlar = [
            ({"com.zhiliaoapp.musically"}, ["Comments", "Add comment...", "Like video 2"]),
            ({"com.zhiliaoapp.musically"}, ["For You", "Like video 2", "Comment 4"]),
        ]
        cagrilar = []

        def cagir(m, yol, **b):
            cagrilar.append((m, yol, b))
            return {"data": {"success": True}}

        with mock.patch.object(tg, "ekran", lambda: ekranlar.pop(0)), \
                mock.patch.object(tg, "cagir", cagir), \
                mock.patch.object(tg.time, "sleep", lambda s: None):
            d, _, _ = tg.akis_kurtar()
        self.assertEqual(d, "feed")
        self.assertTrue(any(y == "/press_key" and b.get("key") == "back" for _, y, b in cagrilar))

    def test_profil_sayfasinda_for_you_sekmesine_dokunur(self):
        ekranlar = [
            ({"com.zhiliaoapp.musically"}, ["Edit profile", "Followers", "Following"]),
            ({"com.zhiliaoapp.musically"}, ["For You", "Like video 2", "Comment 4"]),
        ]
        sekme = dugum(text="For You", clickable=True, node_id="1_2_3_4",
                      cocuklar=None)
        sekme["bounds"] = {"left": 200, "top": 100, "right": 400, "bottom": 180}
        cagrilar = []

        def cagir(m, yol, **b):
            cagrilar.append((m, yol, b))
            if yol == "/screen":
                return {"data": {"tree": [sekme]}}
            return {"data": {"success": True}}

        with mock.patch.object(tg, "ekran", lambda: ekranlar.pop(0)), \
                mock.patch.object(tg, "cagir", cagir), \
                mock.patch.object(tg.time, "sleep", lambda s: None):
            d, _, _ = tg.akis_kurtar()
        self.assertEqual(d, "feed")
        self.assertTrue(any(y == "/tap" for _, y, _ in cagrilar))
        self.assertFalse(any(y == "/press_key" for _, y, _ in cagrilar))

    def test_kaydirma_ayni_videoda_kalirsa_daha_uzun_mesafeyle_tekrarlar(self):
        konum = {"swipe": 0, "ekran": 0}
        cagrilar = []

        def ekran():
            # İlk kaydırmadan sonra hâlâ aynı video; ikinci kaydırmadan sonra yeni video.
            v = 1 if konum["swipe"] <= 1 else 2
            return ({"com.zhiliaoapp.musically"},
                    ["For You", "@u", "Like video " + str(v), "Comment 4",
                     "hesap profile", "Linux video " + str(v) + " description long enough"])

        def cagir(m, yol, **b):
            cagrilar.append((m, yol, b))
            if yol == "/swipe":
                konum["swipe"] += 1
            return {"data": {"success": True}}

        with mock.patch.object(tg, "ekran", ekran), \
                mock.patch.object(tg, "cagir", cagir), \
                mock.patch.object(tg.time, "sleep", lambda s: None):
            ilk = tg.video_imzasi(ekran()[1])
            d, ilerledi, _, metinler, _ = tg.kaydir_ve_dogrula(ilk, "short")
        self.assertEqual(d, "feed")
        self.assertTrue(ilerledi)
        self.assertIn("Linux video 2", " | ".join(metinler))
        self.assertEqual([b.get("distance") for _, y, b in cagrilar if y == "/swipe"],
                         ["short", "medium"])

    def test_uyari_ekraninda_kaydirma_durdurur(self):
        cagrilar = []

        def ekran():
            return ({"com.zhiliaoapp.musically"},
                    ["Verify your account", "For You", "Like video 1"])

        def cagir(m, yol, **b):
            cagrilar.append((m, yol, b))
            return {"data": {"success": True}}

        with mock.patch.object(tg, "ekran", ekran), \
                mock.patch.object(tg, "cagir", cagir), \
                mock.patch.object(tg.time, "sleep", lambda s: None):
            d, ilerledi, _, _, _ = tg.kaydir_ve_dogrula(("x",), "short")
        self.assertEqual(d, "uyari")
        self.assertFalse(ilerledi)
        self.assertEqual([y for _, y, _ in cagrilar], ["/swipe"])


class AramaTerimTest(unittest.TestCase):
    def test_arama_bayragi_virgullu_liste(self):
        self.assertEqual(tg.arama_terimleri(["--arama", "linux,kali linux,ubuntu,terminal,bash"]),
                         ["linux", "kali linux", "ubuntu", "terminal", "bash"])
        self.assertEqual(tg.arama_terimleri([]), [])
        self.assertEqual(tg.arama_terimleri(["--arama", " linux , , linux, ubuntu "]), ["linux", "ubuntu"])

    def test_kosu_basinda_1_veya_2_terim_secer(self):
        with mock.patch.object(tg.random, "randint", return_value=2) as r:
            secilen = tg.arama_terim_sec(["linux", "ubuntu", "bash"])
        r.assert_called_once_with(1, 2)
        self.assertEqual(len(secilen), 2)
        self.assertTrue(set(secilen) <= {"linux", "ubuntu", "bash"})
        self.assertEqual(len(set(secilen)), 2)
        with mock.patch.object(tg.random, "randint", return_value=1):
            self.assertEqual(len(tg.arama_terim_sec(["linux"])), 1)
        self.assertEqual(tg.arama_terim_sec([]), [])


class AramaDurumTest(unittest.TestCase):
    def test_arama_ekranlari(self):
        self.assertEqual(tg.durum_arama(["Search", "Cancel", "Recent searches"]), "arama_giris")
        self.assertEqual(tg.durum_arama(["Top", "Videos", "Users", "Sounds", "Hashtags", "linux"]), "arama_sonuc")
        self.assertEqual(tg.durum_arama(["@u", "Like video 10 likes", "Comment 4",
                                         "u profile", "Linux terminal tips for beginners long description"]),
                         "arama_akis")
        self.assertEqual(tg.durum_arama(["Verify your account", "Search"]), "uyari")
        self.assertEqual(tg.durum_arama(["CREATE", "Camera", "Flip"]), "kamera")
        self.assertEqual(tg.durum_arama(["For You", "Like video 2", "Comment 4", "x profile"]), "feed")
        # Açıklamada "follow back" geçse bile video kontrolleri varsa arama akışıdır.
        self.assertEqual(tg.durum_arama(["@u", "Like video 5", "Comment 2", "u profile",
                                         "Follow back if you love linux terminal tips"]), "arama_akis")

    def test_kamera_ekrani_ayrimi(self):
        self.assertTrue(tg.kamera_ekrani(["Flip", "CAMERA"]))
        self.assertTrue(tg.kamera_ekrani(["CREATE", "Camera"]))
        self.assertFalse(tg.kamera_ekrani(["For You", "Like video 2", "Comment 4", "camera"]))
        self.assertEqual(tg.durum(["Flip", "CAMERA"]), "kamera")

    def test_arama_akisinda_kaydirma_ilerler(self):
        konum = {"swipe": 0}

        def ekran():
            v = 1 if konum["swipe"] == 0 else 2
            return ({"com.zhiliaoapp.musically"},
                    ["@u", "Like video " + str(v), "Comment 4", "u profile",
                     "Linux terminal tips for beginners description long " + str(v)])

        def cagir(m, yol, **b):
            if yol == "/swipe":
                konum["swipe"] += 1
            return {"data": {"success": True}}

        with mock.patch.object(tg, "ekran", ekran), \
                mock.patch.object(tg, "cagir", cagir), \
                mock.patch.object(tg.time, "sleep", lambda s: None):
            ilk = tg.video_imzasi(ekran()[1])
            d, ilerledi, _, metinler, _ = tg.kaydir_ve_dogrula(
                ilk, "short", hedef="arama_akis", kontrol=tg.durum_arama, kurtar=None)
        self.assertEqual(d, "arama_akis")
        self.assertTrue(ilerledi)
        self.assertIn("Linux terminal tips for beginners description long 2", " | ".join(metinler))

    def test_arama_akisinda_uyarida_durur_ve_kurtarma_denedmez(self):
        cagrilar = []

        def cagir(m, yol, **b):
            cagrilar.append((m, yol, b))
            return {"data": {"success": True}}

        with mock.patch.object(tg, "ekran", lambda: ({"com.zhiliaoapp.musically"},
                                                      ["Verify your account", "Like video 1", "Comment 2"])), \
                mock.patch.object(tg, "cagir", cagir), \
                mock.patch.object(tg.time, "sleep", lambda s: None):
            d, ilerledi, _, _, _ = tg.kaydir_ve_dogrula(
                ("x",), "short", hedef="arama_akis", kontrol=tg.durum_arama, kurtar=None)
        self.assertEqual(d, "uyari")
        self.assertFalse(ilerledi)
        self.assertEqual([y for _, y, _ in cagrilar], ["/swipe"])


class SahteAramaTableti:
    """Arama akışı için durum makinesi: /tap koordinatına göre ekran değişir."""

    def __init__(self):
        self.durum = "feed"
        self.tap = []
        self.yaz = []
        self.tus = []
        self.hatali_ekran = None  # "uyari" gibi zorla ekran
        self.kamera_sonrasi = "feed"

    def _dugum(self, text, l, t, r, b, clickable=False, editable=False, node_id=None):
        x = dugum(text=text, clickable=clickable, editable=editable,
                  node_id=node_id or (text or "n"))
        x["bounds"] = {"left": l, "top": t, "right": r, "bottom": b}
        return x

    def agac(self):
        if self.hatali_ekran == "uyari":
            return [self._dugum("Verify your account", 100, 100, 900, 200)]
        if self.durum == "feed":
            return [self._dugum("Search", 2390, 70, 2510, 190, clickable=True, node_id="arama_ikonu")]
        if self.durum == "giris":
            return [self._dugum("Search", 100, 80, 2200, 190, editable=True, node_id="giris_alani")]
        if self.durum == "oneri":
            return [self._dugum("Search", 2250, 1400, 2520, 1560, clickable=True, node_id="klavye_ara")]
        if self.durum in ("sonuc", "videos"):
            ds = [self._dugum("Videos", 300, 150, 500, 240, clickable=True, node_id="videos_sekmesi")]
            if self.durum == "videos":
                ds.append(self._dugum("Linux terminal 1.2M likes", 100, 450, 800, 1100,
                                      clickable=True, node_id="ilk_video"))
            return ds
        if self.durum == "kamera":
            return [self._dugum("Close", 40, 110, 100, 170, clickable=True, node_id="kapat")]
        return []

    def ekran(self):
        if self.hatali_ekran == "uyari":
            return ({"com.zhiliaoapp.musically"}, ["Verify your account", "Search"])
        if self.durum == "feed":
            return ({"com.zhiliaoapp.musically"},
                    ["For You", "@u", "Like video 2", "Comment 4", "u profile",
                     "Linux terminal tips for beginners long description"])
        if self.durum == "giris":
            return ({"com.zhiliaoapp.musically"}, ["Search", "Cancel", "Recent searches"])
        if self.durum == "oneri":
            return ({"com.zhiliaoapp.musically"}, ["Search", "linux", "Search for linux"])
        if self.durum in ("sonuc", "videos"):
            return ({"com.zhiliaoapp.musically"},
                    ["Top", "Videos", "Users", "Sounds", "Hashtags", "linux"])
        if self.durum == "kamera":
            return ({"com.zhiliaoapp.musically"}, ["CREATE", "Camera", "Flip"])
        if self.durum == "akis":
            return ({"com.zhiliaoapp.musically"},
                    ["@linuxuser", "Like video 10 likes", "Comment 4", "linuxuser profile",
                     "Linux terminal tips and tricks for beginners long description"])
        return (set(), [])

    def cagir(self, m, yol, **b):
        if yol == "/tap":
            xy = (b.get("x"), b.get("y"))
            self.tap.append(xy)
            if xy == (2450, 130) and self.durum == "feed":
                self.durum = "kamera" if self.kamera_sonrasi == "kamera" else "giris"
            elif xy == (1150, 135):
                pass
            elif xy == (2385, 1480) and self.durum == "oneri":
                self.durum = "sonuc"
            elif xy == (400, 195) and self.durum == "sonuc":
                self.durum = "videos"
            elif xy == (450, 775) and self.durum == "videos":
                self.durum = "akis"
            elif xy == (70, 140) and self.durum == "kamera":
                self.durum = self.kamera_sonrasi
            elif self.durum == "kamera":
                self.durum = self.kamera_sonrasi
            return {"data": {"success": True}}
        if yol == "/type":
            self.yaz.append(b)
            if self.durum == "giris":
                self.durum = "oneri"
            return {"data": {"success": True}}
        if yol == "/press_key":
            self.tus.append(b.get("key"))
            if b.get("key") == "back":
                if self.durum == "akis":
                    self.durum = "videos"
                elif self.durum == "videos":
                    self.durum = "sonuc"
                elif self.durum == "sonuc":
                    self.durum = "giris"
                elif self.durum == "giris":
                    self.durum = "feed"
            return {"data": {"success": True}}
        return {"data": {"success": True}}

    def calistir(self, fn):
        with mock.patch.object(tg, "ekran", self.ekran), \
                mock.patch.object(tg, "dugumler", self.agac), \
                mock.patch.object(tg, "cagir", self.cagir), \
                mock.patch.object(tg.time, "sleep", lambda s: None):
            return fn()


def _v(metin, l, t, r, b, **k):
    x = dugum(text=metin, node_id=metin or "n", **k)
    x["bounds"] = {"left": l, "top": t, "right": r, "bottom": b}
    return x


def _video(hesap, aciklama, y=0, begeni="Like video 5 likes"):
    return [_v(hesap + " profile", 2400, y + 500, 2500, y + 600, clickable=True),
            _v(begeni, 2400, y + 700, 2500, y + 800, clickable=True),
            _v("Read or add comments. 2 comments", 2400, y + 850, 2500, y + 950, clickable=True),
            _v(aciklama, 30, y + 1400, 700, y + 1500)]


class IncelemeBulgulariTest(unittest.TestCase):
    def test_kartta_like_comment_gecmesi_akis_sayilmaz(self):
        for metinler in (["Top", "Videos", "Like video 5", "Read or add comments", "u profile"],
                         ["bash", "Clear search field", "Like video 5", "Add comment...", "u profile"],
                         ["How to like video and comment on a profile in linux terminal", "u profile"]):
            self.assertNotEqual(tg.durum_arama(metinler), "arama_akis", metinler)
        self.assertNotEqual(tg.durum(["tips for you video", "u profile"]), "feed")

    def test_izgara_yuklenene_kadar_bekler(self):
        ust = [_v("", 17, 883, 636, 1600, clickable=True)]
        izgara = [_v("", 17, 280, 636, 1449, clickable=True), _v("", 653, 280, 1272, 1449, clickable=True)]
        okumalar = [ust, ust, izgara]
        with mock.patch.object(tg, "dugumler", lambda: okumalar.pop(0)), \
                mock.patch.object(tg.time, "sleep", lambda s: None):
            self.assertTrue(tg._izgara_bekle())
        self.assertEqual(okumalar, [])

    def test_bos_kartin_alt_agacindaki_live_secilmez(self):
        kart = _v("", 17, 500, 636, 1300, clickable=True, cocuklar=[_v("LIVE", 40, 520, 140, 560)])
        kart2 = _v("", 700, 500, 1300, 1300, clickable=True)
        duz = [kart, kart2, _v("LIVE now", 720, 520, 900, 560)]
        self.assertEqual(tg._video_kartlari([kart]), [])
        self.assertEqual(tg._video_kartlari(duz), [])

    def test_etiketsiz_gonder_dugmesine_basilmaz(self):
        acilis = [dugum(text="Comment", clickable=True, node_id="cmt")]
        panel = [dugum(text="", editable=True, node_id="alan")]
        yazili = [_v("", 2400, 800, 2500, 900, clickable=True)]
        f = FakeCagir([acilis, panel, yazili])
        with mock.patch.object(tg, "dugumler", f.dugumler), mock.patch.object(tg, "cagir", f), \
                mock.patch.object(tg.time, "sleep", lambda s: None):
            self.assertFalse(tg.yorum_yap("x"))
        self.assertEqual(f.taps, ["cmt", "alan"])
        self.assertNotIn(None, f.taps)

    def test_komsu_video_kimlige_karismaz(self):
        ds = _video("eski", "A very long linux description of the previous one", y=-1600) \
            + _video("yeni", "Short cat video description here")
        ds.append(_v("Video", 0, 0, 2560, 0))
        self.assertEqual(tg.ekran_videosu(ds)[0], "yeni")
        self.assertEqual(tg.ekran_videosu(ds)[2], "Short cat video description here")

    def test_eylemden_once_video_degisirse_begeni_ve_yorum_yok(self):
        ilk = _video("a", "Linux terminal tips number one for you")
        sonra = _video("b", "Linux terminal tips number two for you")
        okumalar = [ilk, sonra, sonra]
        f = FakeCagir([])
        with mock.patch.object(tg, "dugumler", lambda: okumalar.pop(0)), \
                mock.patch.object(tg, "cagir", f), \
                mock.patch.object(tg.time, "sleep", lambda s: None), mock.patch("builtins.print"):
            k, _ = tg.video_isle([], "foryou", {"begeni_oran": 1, "yorum_oran": 1, "yorum_max": 2},
                                 {"kayitlar": [], "adaylar": [], "sayi": 0, "yorum_sayi": 0,
                                  "yorum_hesaplar": set()})
        self.assertEqual((k["begendi"], k["yorum"], f.taps), (False, "", []))

    def test_yorumdan_hemen_once_video_degisirse_yorum_yok(self):
        ilk = _video("a", "Linux terminal tips number one for you")
        sonra = _video("b", "Linux terminal tips number two for you")
        okumalar = [ilk, sonra]
        f = FakeCagir([])
        with mock.patch.object(tg, "dugumler", lambda: okumalar.pop(0)), \
                mock.patch.object(tg, "cagir", f), \
                mock.patch.object(tg.random, "random", lambda: 0.0), \
                mock.patch.object(tg.time, "sleep", lambda s: None), mock.patch("builtins.print"):
            k, _ = tg.video_isle([], "foryou", {"begeni_oran": 0, "yorum_oran": 1, "yorum_max": 2},
                                 {"kayitlar": [], "adaylar": [], "sayi": 0, "yorum_sayi": 0,
                                  "yorum_hesaplar": set()})
        self.assertEqual((k["begendi"], k["yorum"], f.taps), (False, "", []))

    def test_baska_uygulamada_swipe_ve_acma_yok(self):
        cagrilar = []
        with mock.patch.object(tg, "ekran", lambda: ({"com.android.chrome"}, ["Bank"])), \
                mock.patch.object(tg, "cagir", lambda m, y, **b: cagrilar.append((y, b)) or {}), \
                mock.patch.object(tg.time, "sleep", lambda s: None):
            tg._tiktok_uyandir()
        self.assertEqual(cagrilar, [("/press_key", {"key": "wake"})])

    def test_tanimsiz_ekranda_geri_ve_kaydirma_yok(self):
        for fn in (tg.akis_kurtar, tg.for_youya_don, tg.kameradan_cik):
            cagrilar = []
            with mock.patch.object(tg, "ekran", lambda: ({tg.PAKET}, ["Balance", "Recharge"])), \
                    mock.patch.object(tg, "dugumler", lambda: []), \
                    mock.patch.object(tg, "cagir", lambda m, y, **b: cagrilar.append(y) or {}), \
                    mock.patch.object(tg.time, "sleep", lambda s: None):
                self.assertEqual(fn()[0], "diger")
            self.assertEqual(cagrilar, [], fn.__name__)

    def test_kurtarma_basarisizsa_yeniden_kaydirmaz(self):
        cagrilar = []
        with mock.patch.object(tg, "ekran", lambda: ({tg.PAKET}, ["Balance"])), \
                mock.patch.object(tg, "cagir", lambda m, y, **b: cagrilar.append(y) or {}), \
                mock.patch.object(tg.time, "sleep", lambda s: None):
            tg.kaydir_ve_dogrula(("x",), "short", kurtar=lambda: ("diger", {tg.PAKET}, ["Balance"]))
        self.assertEqual(cagrilar, ["/swipe"])

    def test_turkce_giris_ve_dogrulama_uyarisi(self):
        for m in ("GİRİŞ YAP", "Hesabını doğrula", "Doğrulama kodu", "Çok fazla deneme yaptın"):
            self.assertEqual(tg.durum([m, "For You"]), "uyari", m)
            self.assertEqual(tg.durum_arama([m, "Like video 5", "Comment 2"]), "uyari", m)

    def test_turkce_arama_giris_ekrani(self):
        self.assertEqual(tg.durum_arama(["ARA", "İPTAL", "SON ARAMALAR"]), "arama_giris")
        metinler = ["Like video 5", "Read or add comments. 2 comments", "u profile", "Ara"]
        self.assertNotEqual(tg.durum_arama(metinler), "arama_akis")

    def test_sigterm_ve_hatada_gunluk_yazilir_ve_tablet_uyutulur(self):
        def terim_gez(*a, **k):
            a[5]["kayitlar"].append({"video": 1})
            tg.signal.raise_signal(tg.signal.SIGTERM)

        def patlayan_gez(*a, **k):
            raise RuntimeError("x")

        for gez, hata in ((terim_gez, SystemExit), (patlayan_gez, RuntimeError)):
            cagrilar = []
            with tempfile.TemporaryDirectory() as klasor:
                gunluk = klasor + "/g.jsonl"
                with mock.patch.object(tg, "ekran", lambda: ({tg.PAKET}, ["For You", "Like video 1"])), \
                        mock.patch.object(tg, "medya_hazirla"), \
                        mock.patch.object(tg, "cagir", lambda m, y, **b: cagrilar.append((y, b)) or {}), \
                        mock.patch.object(tg, "_gez", gez), \
                        mock.patch.object(tg.sys, "argv", ["x", "--gunluk", gunluk]):
                    with self.assertRaises(hata):
                        tg.main()
                if gez is terim_gez:
                    with open(gunluk) as f:
                        self.assertIn('"video": 1', f.read())
            self.assertEqual(cagrilar[-1], ("/press_key", {"key": "lock_screen"}))


class AramaSaglamlikTest(unittest.TestCase):
    VIDEO = ["@u", "Like video 5", "Comment 2", "u profile", "Linux terminal tips long description"]

    def test_videonun_altindaki_yorum_cubugu_panel_sayilmaz(self):
        self.assertEqual(tg.durum_arama(self.VIDEO + ["Add comment..."]), "arama_akis")
        self.assertEqual(tg.durum_arama(self.VIDEO + ["Add comment...", "12 comments", "Reply"]), "yorum")

    def test_live_karti_video_sayilmaz(self):
        kartlar = []
        for i, metin in enumerate(("LIVE now", "Linux terminal")):
            x = dugum(text=metin, clickable=True, node_id=metin)
            x["bounds"] = {"left": 100 + 800 * i, "top": 450, "right": 800 + 800 * i, "bottom": 1100}
            kartlar.append(x)
        self.assertEqual([tg.etiket(x) for x in tg._video_kartlari(kartlar)], ["Linux terminal"])

    def test_etiketsiz_arama_simgesi_yalniz_sag_ustten_secilir(self):
        def simge(sol, ad):
            x = dugum(text="", clickable=True, node_id=ad)
            x["className"] = "android.widget.ImageView"
            x["bounds"] = {"left": sol, "top": 70, "right": sol + 119, "bottom": 189}
            return x
        secilen = tg._etiketsiz_arama_simgesi([simge(0, "live"), simge(2441, "ara")])
        self.assertEqual([x["nodeId"] for x in secilen], ["ara"])

    def test_kart_dokunusu_tutmazsa_yeniden_dener(self):
        kart = dugum(text="", clickable=True, node_id="kart")
        kart["bounds"] = {"left": 17, "top": 883, "right": 636, "bottom": 1600}
        dokunus = []

        def cagir(m, yol, **b):
            dokunus.append(yol)
            return {"data": {"success": True}}

        def ekran():
            if len(dokunus) < 2:
                return {tg.PAKET}, ["Top", "Videos", "Users", "bash"]
            return {tg.PAKET}, self.VIDEO + ["Add comment..."]

        with mock.patch.object(tg, "ekran", ekran), \
                mock.patch.object(tg, "dugumler", lambda: [kart]), \
                mock.patch.object(tg, "cagir", cagir), \
                mock.patch.object(tg.time, "sleep", lambda s: None):
            d, _, _ = tg.ilk_videoyu_ac()
        self.assertEqual(d, "arama_akis")
        self.assertEqual(dokunus, ["/tap", "/tap"])

    def test_arama_simgesi_yoksa_for_you_surer(self):
        akis = ["For You", "Like video 2", "Comment 4"]
        with mock.patch.object(tg, "arama_terim_sec", return_value=["linux"]), \
                mock.patch.object(tg, "ekran_oku", lambda *a, **k: ({tg.PAKET}, akis)), \
                mock.patch.object(tg, "aramaya_gir", lambda t: ("simge_yok", {tg.PAKET}, akis)), \
                mock.patch.object(tg, "_gez") as gez, \
                mock.patch("builtins.print"):
            tamam, _ = tg.arama_fazi(1e12, 1.1e12, ["linux"], {}, {})
        self.assertTrue(tamam)
        gez.assert_not_called()


class AramaGezinmeTest(unittest.TestCase):
    def test_for_you_akisindan_aramaya_girip_ilk_videoyu_acar(self):
        f = SahteAramaTableti()
        d, paketler, metinler = f.calistir(lambda: tg.aramaya_gir("linux"))
        self.assertEqual(d, "arama_akis")
        self.assertIn("com.zhiliaoapp.musically", paketler)
        self.assertIn("linuxuser", " | ".join(metinler))
        # Arama ikonu -> giriş alanı -> klavye Search -> Videos sekmesi -> ilk video
        self.assertIn((2450, 130), f.tap)
        self.assertIn((2385, 1480), f.tap)
        self.assertIn((400, 195), f.tap)
        self.assertIn((450, 775), f.tap)
        self.assertEqual(len(f.yaz), 1)
        self.assertEqual(f.yaz[0].get("text"), "linux")
        self.assertTrue(f.yaz[0].get("clearFirst"))

    def test_arama_sirasinda_uyari_ekraninda_durur_ve_yazmaz(self):
        # Akış değilse hiç dokunmadan durur.
        f = SahteAramaTableti()
        f.durum = "giris"
        f.hatali_ekran = "uyari"
        d, _, _ = f.calistir(lambda: tg.aramaya_gir("linux"))
        self.assertEqual(d, "feed_degil")
        self.assertEqual(f.tap, [])
        self.assertEqual(f.yaz, [])
        # Akıştayken arama ikonuna dokununca doğrulama ekranı gelirse yazmaz.
        f2 = SahteAramaTableti()
        orijinal = f2.cagir

        def cagir(m, yol, **b):
            r = orijinal(m, yol, **b)
            if yol == "/tap" and b.get("x") == 2450 and b.get("y") == 130:
                f2.hatali_ekran = "uyari"
            return r

        with mock.patch.object(tg, "ekran", f2.ekran), \
                mock.patch.object(tg, "dugumler", f2.agac), \
                mock.patch.object(tg, "cagir", cagir), \
                mock.patch.object(tg.time, "sleep", lambda s: None):
            d2, _, _ = tg.aramaya_gir("linux")
        self.assertEqual(d2, "uyari")
        self.assertEqual(f2.yaz, [])
        self.assertEqual(f2.tap, [(2450, 130)])

    def test_kamera_ekranindan_kapatir_ve_dogrular(self):
        f = SahteAramaTableti()
        f.durum = "kamera"
        f.kamera_sonrasi = "feed"
        d, paketler, metinler = f.calistir(lambda: tg.kameradan_cik())
        self.assertEqual(d, "feed")
        self.assertIn((70, 140), f.tap)  # Close düğümü
        self.assertFalse(tg.kamera_ekrani(metinler))

    def test_kamera_ekraninda_close_yoksa_x_koordinati_ve_geri_tusu_denenir(self):
        f = SahteAramaTableti()
        f.durum = "kamera"
        f.agac = lambda: []
        f.kamera_sonrasi = "feed"
        d, _, _ = f.calistir(lambda: tg.kameradan_cik())
        self.assertEqual(d, "feed")
        self.assertIn((68, 140), f.tap)

    def test_for_youya_don_geri_tuslariyla_doner(self):
        f = SahteAramaTableti()
        f.durum = "akis"
        d, _, _ = f.calistir(lambda: tg.for_youya_don())
        self.assertEqual(d, "feed")
        self.assertEqual(f.tus, ["back", "back", "back", "back"])

    def test_for_youya_don_uyarida_durur_ve_geriye_basmaz(self):
        cagrilar = []

        def cagir(m, yol, **b):
            cagrilar.append((m, yol, b))
            return {"data": {"success": True}}

        with mock.patch.object(tg, "ekran", lambda: ({"com.zhiliaoapp.musically"},
                                                      ["Verify your account", "For You"])), \
                mock.patch.object(tg, "cagir", cagir), \
                mock.patch.object(tg.time, "sleep", lambda s: None):
            d, _, _ = tg.for_youya_don()
        self.assertEqual(d, "uyari")
        self.assertEqual(cagrilar, [])


class AramaFaziTest(unittest.TestCase):
    def _ayarlar(self):
        return {"begeni_oran": 0.0, "yorum_oran": 0.0, "yorum_max": 2}

    def _durum(self):
        return {"kayitlar": [], "adaylar": [], "sayi": 0, "yorum_sayi": 0, "yorum_hesaplar": set()}

    def test_video_kaydinda_kaynak_arama_terimi_ve_foryou(self):
        metinler = ["For You", "@linuxcu", "Like video 12 likes", "Comment 3", "linuxcu profile",
                    "Kali linux terminal tips for beginners long aciklama"]
        durum_d = self._durum()
        with mock.patch.object(tg, "dugumler", lambda: []), \
                mock.patch("builtins.print"):
            a, _ = tg.video_isle(metinler, "arama:kali linux", self._ayarlar(), durum_d)
            b, _ = tg.video_isle(metinler, "foryou", self._ayarlar(), durum_d)
        self.assertEqual(a["kaynak"], "arama:kali linux")
        self.assertEqual(b["kaynak"], "foryou")
        self.assertEqual([k["kaynak"] for k in durum_d["kayitlar"]], ["arama:kali linux", "foryou"])
        self.assertEqual(len(durum_d["adaylar"]), 2)

    def test_secime_gore_terimleri_gezer_ve_for_youya_doner(self):
        cagrilar = []

        def gez(bitis, kaynak, hedef, kontrol, ayarlar, durum_d, kurtar=None):
            cagrilar.append((kaynak, hedef, kurtar, kontrol))
            return "tamam", ""

        def don():
            cagrilar.append(("for_you",))
            return "feed", {"com.zhiliaoapp.musically"}, ["For You", "Like video 2", "Comment 4"]

        simdi = {"t": 1000.0}

        def zaman():
            simdi["t"] += 0.01
            return simdi["t"]

        with mock.patch.object(tg, "arama_terim_sec", return_value=["linux", "ubuntu"]), \
                mock.patch.object(tg, "ekran_oku", lambda *a, **k: ({"com.zhiliaoapp.musically"},
                        ["For You", "Like video 2", "Comment 4", "u profile", "Linux tips description long"])), \
                mock.patch.object(tg, "aramaya_gir", lambda t: ("arama_akis", {"com.zhiliaoapp.musically"}, ["Linux"])), \
                mock.patch.object(tg, "_gez", gez), \
                mock.patch.object(tg, "for_youya_don", don), \
                mock.patch.object(tg.time, "time", zaman):
            tamam, mesaj = tg.arama_fazi(1050, 1100, ["linux", "ubuntu"], self._ayarlar(), self._durum())
        self.assertTrue(tamam, mesaj)
        kaynaklar = [c[0] for c in cagrilar]
        self.assertEqual(kaynaklar, ["arama:linux", "for_you", "arama:ubuntu", "for_you"])
        self.assertEqual(cagrilar[0][1], "arama_akis")
        self.assertIs(cagrilar[0][2], None)  # arama akışında kurtarma yok
        self.assertIs(cagrilar[0][3], tg.durum_arama)

    def test_arama_gecisinde_uyarida_durur(self):
        with mock.patch.object(tg, "arama_terim_sec", return_value=["linux"]), \
                mock.patch.object(tg, "ekran_oku", lambda *a, **k: ({"com.zhiliaoapp.musically"},
                        ["For You", "Like video 2", "Comment 4", "u profile", "Linux tips description long"])), \
                mock.patch.object(tg, "aramaya_gir", lambda t: ("uyari", {"com.zhiliaoapp.musically"}, ["Verify your account"])), \
                mock.patch.object(tg, "ekran", lambda: ({"com.zhiliaoapp.musically"}, ["For You"])):
            tamam, mesaj = tg.arama_fazi(1e12, 1.1e12, ["linux"], self._ayarlar(), self._durum())
        self.assertFalse(tamam)
        self.assertIn("aramaya girilemedi", mesaj)
        self.assertIn("uyari", mesaj)


class MainAramaTest(unittest.TestCase):
    def _calistir(self, argv, zaman=1000.0):
        ciktilar = []
        with mock.patch.object(tg, "ekran", lambda: ({"com.zhiliaoapp.musically"},
                                                      ["For You", "Like video 2", "Comment 4", "u profile",
                                                       "Linux terminal tips for beginners long"])), \
                mock.patch.object(tg, "medya_hazirla"), \
                mock.patch.object(tg.time, "time", lambda: zaman), \
                mock.patch.object(tg.time, "sleep", lambda s: None), \
                mock.patch.object(tg, "cagir", lambda *a, **k: {"data": {"success": True}}), \
                mock.patch.object(tg.sys, "argv", ["tiktok_gez.py"] + argv), \
                mock.patch.object(tg, "arama_fazi", return_value=(True, "")) as af, \
                mock.patch.object(tg, "_gez", return_value=("tamam", "")) as gez, \
                mock.patch("builtins.print", lambda *a, **k: ciktilar.append(a[0])):
            tg.main()
        return af, gez, ciktilar

    def test_arama_bayragi_olmadan_foryou_gezisine_gider(self):
        af, gez, ciktilar = self._calistir(["--dakika", "1"])
        af.assert_not_called()
        self.assertEqual(gez.call_count, 1)
        args = gez.call_args[0]
        self.assertEqual(args[0], 1060.0)          # bitis = baslangic + 60 sn
        self.assertEqual(args[1], "foryou")
        self.assertEqual(args[2], "feed")
        self.assertEqual(args[3], tg.durum)
        self.assertEqual(gez.call_args[1], {"kurtar": tg.akis_kurtar})
        self.assertEqual(ciktilar[-1], '{"ozet": "0 video izlendi", "dakika": 1.0, "aday": 0, "begendi": 0, "yorum": 0}')

    def test_arama_bayragi_ile_once_arama_yarisi_sonra_foryou(self):
        af, gez, _ = self._calistir(["--dakika", "2", "--arama", "linux,ubuntu", "--arama-oran", "0.5"])
        af.assert_called_once()
        a = af.call_args[0]
        self.assertEqual(a[0], 1060.0)  # 2 dk = 120 sn, yarım süre 60 sn
        self.assertEqual(a[1], 1120.0)
        self.assertEqual(a[2], ["linux", "ubuntu"])
        self.assertEqual(gez.call_count, 1)
        self.assertEqual(gez.call_args[0][1], "foryou")

    def test_arama_bayragi_verilince_oran_verilmezse_yarim_eski_sure_kullanilir(self):
        af, _, _ = self._calistir(["--dakika", "2", "--arama", "linux"])
        self.assertEqual(af.call_args[0][0], 1060.0)

    def test_aramada_durulursa_for_you_gezisi_calismaz(self):
        with mock.patch.object(tg, "ekran", lambda: ({"com.zhiliaoapp.musically"},
                                                      ["For You", "Like video 2", "Comment 4", "u profile",
                                                       "Linux terminal tips for beginners long"])), \
                mock.patch.object(tg, "medya_hazirla"), \
                mock.patch.object(tg.time, "time", lambda: 1000.0), \
                mock.patch.object(tg.time, "sleep", lambda s: None), \
                mock.patch.object(tg, "cagir", lambda *a, **k: {"data": {"success": True}}), \
                mock.patch.object(tg.sys, "argv", ["tiktok_gez.py", "--dakika", "2", "--arama", "linux"]), \
                mock.patch.object(tg, "arama_fazi", return_value=(False, "arama testi durdu")), \
                mock.patch.object(tg, "_gez") as gez, \
                mock.patch("builtins.print") as yazdir:
            tg.main()
        gez.assert_not_called()
        self.assertTrue(any("Durdu: arama testi durdu" in str(c) for c in yazdir.call_args_list))


if __name__ == "__main__":
    unittest.main()
