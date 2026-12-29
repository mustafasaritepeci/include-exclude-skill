#!/usr/bin/env python3
"""ortak.py - include-exclude betiklerinin ortak çekirdeği.

Dosya okuma/yazma, karar normalleştirme, nihai durum hesabı, PRISMA sayımı ve
uyum (yüzde, Cohen kappa) hesapları burada tek yerde tutulur. Ön rapor, nihai
rapor ve nihai analiz dosyası aynı durum hesabını kullanır.
"""
import csv, hashlib, json, os, re, sys
from collections import Counter, OrderedDict

csv.field_size_limit(min(sys.maxsize, 2**31 - 1))

# Çalışma dizinindeki dosyalar
D_KAYIT = "kayitlar.json"
D_HAM = "ham_kayitlar.jsonl"
D_MUKERRER = "mukerrer.json"
D_MUK_KARAR = "mukerrer_kararlari.json"
D_OTO = "otomatik_kararlar.jsonl"
D_KARAR = "kararlar.jsonl"                    # YZ ön kararları (insan kararı buraya yazılmaz)
D_KILIT = "on_kararlar_kilitli.jsonl"         # incelemeye sunulan ilk ön kararlar
D_INSAN = "insan_kararlari.jsonl"
D_ONAY = "toplu_onay.json"
D_KOR = "kor_orneklem.json"
D_DENETIM = "denetim_orneklemi.json"
D_HATA = "insan_karar_hatalari.json"
D_DEGISIKLIK = "degisiklik.jsonl"

ASAMA_AD = {"baslik_ozet": "başlık–özet", "tam_metin": "tam metin"}


def dur(mesaj, kod=2):
    print("HATA: " + mesaj, file=sys.stderr)
    sys.exit(kod)


# ------------------------------------------------------------ dosya
def json_oku(yol, varsayilan=None):
    if not yol or not os.path.exists(yol):
        return varsayilan
    with open(yol, encoding="utf-8") as f:
        return json.load(f)


def json_yaz(yol, veri):
    gecici = yol + ".tmp"
    with open(gecici, "w", encoding="utf-8") as f:
        json.dump(veri, f, ensure_ascii=False, indent=1)
    os.replace(gecici, yol)


def jsonl_oku(yol):
    if not yol or not os.path.exists(yol):
        return []
    cikti = []
    with open(yol, encoding="utf-8") as f:
        for i, s in enumerate(f, 1):
            if s.strip():
                try:
                    cikti.append(json.loads(s))
                except json.JSONDecodeError as e:
                    dur(f"{os.path.basename(yol)} satır {i} geçerli JSON değil: {e}")
    return cikti


def jsonl_yaz(yol, satirlar):
    gecici = yol + ".tmp"
    with open(gecici, "w", encoding="utf-8") as f:
        for s in satirlar:
            f.write(json.dumps(s, ensure_ascii=False) + "\n")
    os.replace(gecici, yol)


def dosya_ozeti(yol):
    h = hashlib.sha256()
    with open(yol, "rb") as f:
        for parca in iter(lambda: f.read(1 << 20), b""):
            h.update(parca)
    return h.hexdigest()


def temiz(s):
    return re.sub(r"\s+", " ", str("" if s is None else s)).strip()


def protokol_oku(yol):
    p = json_oku(yol)
    if p is None:
        dur(f"Protokol bulunamadı: {yol}")
    return p


# ------------------------------------------------------------ karar sözlüğü
def norm_karar(k):
    k = temiz(k).lower().replace("i̇", "i")
    if not k:
        return ""
    if k.startswith(("dah", "incl")) or k == "evet":
        return "Dahil"
    if k.startswith(("har", "excl")) or k == "hayır":
        return "Hariç"
    if k.startswith("eri") or "retriev" in k:
        return "Erişilemedi"
    if k.startswith(("bel", "unc", "uns")) or k == "maybe":
        return "Belirsiz"
    if k.startswith(("tam metin", "full text", "full-text")):
        return "Tam metin"
    if k.startswith(("mük", "muk", "dup")):
        return "Mükerrer"
    if k.startswith(("özg", "ozg", "uniq")):
        return "Özgün"
    return ""


def norm_asama(a):
    a = temiz(a).lower()
    if a in ("otomatik", "auto"):
        return "otomatik"
    if a.startswith(("tam", "full")):
        return "tam_metin"
    return "baslik_ozet"


def norm_guven(g):
    g = temiz(g).lower()
    if g.startswith(("y", "h")):
        return "Yüksek"
    if g.startswith(("o", "m")):
        return "Orta"
    if g.startswith(("d", "l")):
        return "Düşük"
    return ""


def tm_modu(protokol):
    """tam_metin_asamasi: true → 'tam'; 'secici' → yalnız seçilen kayıtlar; false → 'yok'."""
    v = protokol.get("tam_metin_asamasi", True)
    if isinstance(v, str):
        v = v.strip().lower()
        if v.startswith(("seç", "sec")):
            return "secici"
        return "yok" if v in ("false", "hayır", "yok") else "tam"
    return "tam" if v else "yok"


def haric_kodlari(protokol):
    return OrderedDict((h["kod"], h) for h in
                       sorted(protokol.get("haric_kodlari", []), key=lambda x: x.get("sira", 99)))


def ilk_haric_kodu(degerlendirme, protokol):
    """Ölçüt değerlendirmesindeki ✗ işaretlerinden hiyerarşideki ilk hariç kodunu bulur."""
    kodlar = haric_kodlari(protokol)
    olcut = {h.get("olcut"): k for k, h in kodlar.items() if h.get("olcut")}
    sira = {k: i for i, k in enumerate(kodlar)}
    xs = re.findall(r"([A-ZÇĞİÖŞÜ]{1,3}\d+)\s*✗", degerlendirme or "")
    aday = sorted((olcut[x] for x in xs if x in olcut), key=lambda c: sira[c])
    return aday[0] if aday else ""


def karar_sorunlari(k, protokol):
    """Bir YZ ön kararının kural denetimi. Boş liste = sorun yok."""
    kodlar = haric_kodlari(protokol)
    od = k.get("olcut_degerlendirme", "") or ""
    s = []
    if not k.get("karar"):
        s.append("Karar değeri tanınmadı")
    if k.get("karar") == "Hariç":
        kod = k.get("haric_kodu", "")
        if "✗" not in od:
            s.append("Hariç ama ✗ ölçüt yok")
        if not kod:
            s.append("Hariç kodu eksik")
        elif kodlar and kod not in kodlar:
            s.append(f"Tanımsız hariç kodu ({kod})")
        bek = ilk_haric_kodu(od, protokol)
        if bek and kod in kodlar and bek != kod:
            s.append(f"Hiyerarşi uyumsuz (beklenen {bek})")
    if k.get("karar") in ("Dahil", "Belirsiz") and "✗" in od:
        s.append(f"✗ ölçüt var ama karar {k['karar']}")
    if k.get("karar") in ("Dahil", "Hariç", "Belirsiz") and not k.get("guven"):
        s.append("Güven düzeyi yok")
    ps = temiz(k.get("protokol_surumu"))
    if ps and ps != temiz(protokol.get("surum")):
        s.append(f"Karar eski protokol sürümüyle verilmiş ({ps})")
    return s


# ------------------------------------------------------------ durum yükleme
class Durum:
    """Çalışma dizinindeki bütün tabloları bir arada tutar."""

    def __init__(self, dizin, protokol, kararlar=None):
        self.dizin, self.protokol = dizin, protokol
        y = lambda ad: os.path.join(dizin, ad)
        d = json_oku(y(D_KAYIT))
        if d is None:
            dur(f"{D_KAYIT} yok. Önce kayit_yukle.py çalıştırılmalı.")
        self.ust = d
        self.kayitlar = d["kayitlar"]
        self.by = {k["kayit_no"]: k for k in self.kayitlar}
        self.ciftler = json_oku(y(D_MUKERRER), [])
        self.uyarilar = []
        self.oto = {o["kayit_no"]: o for o in jsonl_oku(y(D_OTO))}
        self.yz = self._yz_oku(jsonl_oku(kararlar or y(D_KARAR)), True)
        kilit = self._yz_oku(jsonl_oku(y(D_KILIT)), False)
        self.ilk = dict(self.yz)
        self.ilk.update(kilit)
        self.insan = jsonl_oku(y(D_INSAN))
        self.onaylar = json_oku(y(D_ONAY), [])
        self.kor = json_oku(y(D_KOR), {})
        self.denetim = json_oku(y(D_DENETIM), {})
        self.hatalar = json_oku(y(D_HATA), [])
        self.degisiklik_ek = jsonl_oku(y(D_DEGISIKLIK))
        self._ins = {}
        for s in self.insan:
            self._ins.setdefault((s["kayit_no"], s["asama"]), []).append(s)
        self._onay = {}
        for o in self.onaylar:
            for anahtar, imza in o.get("kararlar", {}).items():
                self._onay[(anahtar, imza)] = o
        self.hesapla()

    def _yz_oku(self, satirlar, uyar):
        son, tekrar, yabanci = {}, 0, []
        for s in satirlar:
            k = dict(s)
            k["karar"], k["asama"] = norm_karar(k.get("karar")), norm_asama(k.get("asama"))
            k["guven"] = norm_guven(k.get("guven"))
            k["haric_kodu"] = temiz(k.get("haric_kodu")) if k["karar"] == "Hariç" else ""
            if k.get("kayit_no") not in self.by:
                yabanci.append(str(k.get("kayit_no")))
                continue
            a = (k["kayit_no"], k["asama"])
            tekrar += a in son
            son[a] = k
        if uyar and tekrar:
            self.uyarilar.append(f"{D_KARAR}: aynı kayıt ve aşama için {tekrar} yinelenen satır var; son satır kullanıldı")
        if uyar and yabanci:
            self.uyarilar.append(f"{D_KARAR}: tanınmayan kayıt no: {', '.join(yabanci[:10])}")
        return son

    # ---------------------------------------------------- tek aşama kararı
    @staticmethod
    def imza(k):
        return f"{k['karar']}|{k.get('haric_kodu', '')}"

    def zorunlu_nedenler(self, no, asama):
        """Ön kararın insan incelemesini zorunlu kılan nedenler."""
        k = self.yz.get((no, asama))
        if not k:
            return []
        n = []
        if k["karar"] == "Belirsiz":
            n.append("Belirsiz karar")
        if k["guven"] == "Düşük":
            n.append("Düşük güven")
        if str(k.get("sinir_durumu", "")).lower() in ("true", "1", "evet"):
            n.append("Sınır durumu")
        return n + karar_sorunlari(k, self.protokol)

    def asama_karari(self, no, asama, uzlasma=True, belirsiz_gecer=False):
        """(karar, kod, dayanak, bekleyen) döndürür. bekleyen boşsa karar kesindir."""
        satirlar = self._ins.get((no, asama), [])
        yz = self.yz.get((no, asama))
        etiket = ASAMA_AD[asama]
        if uzlasma:
            u = [s for s in satirlar if s["tur"] == "uzlasma"]
            if u:
                s = u[-1]
                return s["karar"], s["haric_kodu"], f"uzlaşma: {s.get('dayanak') or etiket} ({s['kodlayici']})", ""
        acik = [s for s in satirlar if s["tur"] in ("acik", "denetim")]
        sonuc = None
        if acik:
            if len({(s["karar"], s["haric_kodu"]) for s in acik}) > 1:
                s = acik[0]
                sonuc = (s["karar"], s["haric_kodu"], "", f"{etiket}: inceleyenler arasında uyuşmazlık, uzlaşma gerekli")
            else:
                s = acik[-1]
                kim = ", ".join(OrderedDict.fromkeys(x["kodlayici"] for x in acik))
                bek = f"{etiket}: insan kararı Belirsiz" if s["karar"] == "Belirsiz" else ""
                sonuc = (s["karar"], s["haric_kodu"], f"insan uzman: {s.get('dayanak') or etiket} ({kim})", bek)
        elif yz:
            ned = self.zorunlu_nedenler(no, asama)
            if belirsiz_gecer and yz["karar"] in ("Dahil", "Belirsiz"):
                ned = [x for x in ned if x not in ("Belirsiz karar", "Düşük güven", "Sınır durumu")]
            if ned:
                sonuc = (yz["karar"], yz["haric_kodu"], "", f"{etiket}: insan incelemesi ({'; '.join(ned)})")
            else:
                o = self._onay.get((f"{no}|{asama}", self.imza(yz)))
                if o:
                    sonuc = (yz["karar"], yz["haric_kodu"],
                             f"YZ ön kararı ({etiket}); toplu araştırmacı onayı ({o['onaylayan']}, {o['tarih']})", "")
                elif belirsiz_gecer and yz["karar"] == "Belirsiz":
                    sonuc = (yz["karar"], "", "", "")
                else:
                    sonuc = (yz["karar"], yz["haric_kodu"], "", f"{etiket}: araştırmacı onayı")
        if sonuc is None:
            return "", "", "", ""
        return sonuc

    # ---------------------------------------------------- nihai durum
    def hesapla(self):
        mod = tm_modu(self.protokol)
        kor_eksik = {}
        for ad, o in self.kor.items():
            yapan = {(s["kayit_no"], s["asama"]) for s in self.insan if s["tur"] == "kor" and s["kodlayici"] == ad}
            for no in o["kayitlar"]:
                if (no, o["asama"]) not in yapan:
                    kor_eksik.setdefault(no, []).append(ad)
        for r in self.kayitlar:
            no = r["kayit_no"]
            r.update(oto_kod="", ba_karar="", ba_kod="", tm_karar="", tm_kod="", son_karar="", son_kod="",
                     dayanak="", bekleyen="", tm_istendi=False)
            bek = []
            if r["mukerrer_durum"] == "Mükerrer":
                r["son_karar"] = "Mükerrer"
                r["dayanak"] = ("insan uzman: mükerrer" if r.get("mukerrer_insan_karari") else "kural: " + (r.get("eslesme_yontemi") or "mükerrer"))
                r["nihai_durum"] = "Mükerrer – ayıklandı"
                r["dogrulama"] = ""
                continue
            if r["mukerrer_durum"] == "Olası mükerrer":
                bek.append(f"mükerrer kararı ({r.get('tutulan_kayit')})")
            o = self.oto.get(no)
            if o:
                r["oto_kod"] = o["haric_kodu"]
                r["son_karar"], r["son_kod"], r["dayanak"] = "Hariç", o["haric_kodu"], "otomatik meta veri kuralı"
                r["nihai_durum"] = f"Hariç – otomatik ({o['haric_kodu']})"
                r["bekleyen"] = r["dogrulama"] = "; ".join(bek)
                continue
            tm_var = (no, "tam_metin") in self.yz or (no, "tam_metin") in self._ins
            b = self.asama_karari(no, "baslik_ozet", belirsiz_gecer=(mod == "tam" or (mod == "secici" and tm_var)))
            r["ba_karar"], r["ba_kod"] = b[0], b[1]
            if not b[0]:
                r["son_karar"], durum = "Bekliyor", "Tarama bekliyor"
                bek.append("başlık–özet taraması")
            elif b[0] == "Hariç":
                r["son_karar"], r["son_kod"], r["dayanak"] = "Hariç", b[1], b[2]
                durum = f"Hariç – başlık/özet ({b[1] or '?'})"
                bek += [b[3]] if b[3] else []
            else:
                gider = mod == "tam" or (mod == "secici" and (tm_var or b[0] in ("Tam metin", "Belirsiz")))
                if mod == "yok" and tm_var:
                    bek.append("protokolde tam metin aşaması kapalı, ancak tam metin kararı var")
                if not gider:
                    r["son_karar"], r["dayanak"] = b[0], b[2]
                    durum = "Dahil" if b[0] == "Dahil" else "Belirsiz – insan kararı"
                    if b[3]:
                        bek.append(b[3])
                    elif b[0] != "Dahil":
                        bek.append("insan kararı")
                else:
                    r["tm_istendi"] = True
                    if b[3] and "uyuşmazlık" in b[3]:              # inceleyenler arası uyuşmazlık
                        bek.append(b[3])
                    t = self.asama_karari(no, "tam_metin")
                    r["tm_karar"], r["tm_kod"] = t[0], t[1]
                    if not t[0]:
                        r["son_karar"], durum = "Bekliyor", "Tam metin bekleniyor"
                        bek.append("tam metin değerlendirmesi")
                    else:
                        r["son_karar"], r["son_kod"], r["dayanak"] = t[0], t[1], t[2]
                        durum = {"Hariç": f"Hariç – tam metin ({t[1] or '?'})", "Dahil": "Dahil",
                                 "Erişilemedi": "Erişilemedi"}.get(t[0], "Belirsiz – insan kararı")
                        bek += [t[3]] if t[3] else []
            # Kör kodlama: karar düzeyindeki uyuşmazlık uzlaşma olmadan kesinleşmez
            satirlar = self._ins.get((no, "baslik_ozet"), []) + self._ins.get((no, "tam_metin"), [])
            if not any(s["tur"] == "uzlasma" for s in satirlar):
                bek += [f"kör kodlayıcıyla ({s['kodlayici']}) uyuşmazlık, uzlaşma gerekli" for s in satirlar
                        if s["tur"] == "kor" and s["karar"] != r["son_karar"]]
            for ad in kor_eksik.get(no, []):
                bek.append(f"kör kodlama tamamlanmadı ({ad})")
            r["nihai_durum"] = durum
            r["bekleyen"] = "; ".join(OrderedDict.fromkeys(bek))
            r["dogrulama"] = "; ".join(x for x in bek if "araştırmacı onayı" not in x)
            yzt = self.yz.get((no, "tam_metin")) or {}
            r["nicel_veri"], r["bagimli_kayit"] = yzt.get("nicel_veri", ""), yzt.get("bagimli_kayit", "")

    def bekleyenler(self):
        return [r for r in self.kayitlar if r.get("bekleyen")]

    def dahiller(self):
        return [r for r in self.kayitlar if r["son_karar"] == "Dahil"]

    # ---------------------------------------------------- PRISMA
    def prisma(self):
        mod = tm_modu(self.protokol)
        c = Counter()
        vt, ba_h, tm_h, oto_h = Counter(), Counter(), Counter(), Counter()
        for r in self.kayitlar:
            vt[r.get("veritabani") or "Diğer"] += 1
            c["indirilen"] += 1
            if r["son_karar"] == "Mükerrer":
                c["mukerrer"] += 1
                c["mukerrer_insan"] += bool(r.get("mukerrer_insan_karari"))
                continue
            if r["oto_kod"]:
                c["otomatik"] += 1
                oto_h[r["oto_kod"]] += 1
                continue
            c["taranan"] += 1
            c["bekleyen"] += bool(r["bekleyen"])
            if not r["ba_karar"]:
                c["tarama_bekliyor"] += 1
                continue
            if r["ba_karar"] == "Hariç":
                c["ba_haric"] += 1
                ba_h[r["ba_kod"] or "?"] += 1
                continue
            if not r["tm_istendi"]:
                c["dahil" if r["son_karar"] == "Dahil" else "belirsiz"] += 1
                continue
            c["tm_istenen"] += 1
            if not r["tm_karar"]:
                c["tm_bekliyor"] += 1
            elif r["tm_karar"] == "Erişilemedi":
                c["erisilemedi"] += 1
            else:
                c["tm_degerlendirilen"] += 1
                if r["tm_karar"] == "Hariç":
                    c["tm_haric"] += 1
                    tm_h[r["tm_kod"] or "?"] += 1
                elif r["tm_karar"] == "Dahil":
                    c["dahil"] += 1
                    c["meta_analiz"] += (r.get("nicel_veri") or "").lower().startswith("yeterli") and "etersiz" not in (r.get("nicel_veri") or "")
                else:
                    c["belirsiz"] += 1
        arayuz, uyari = [], []
        for a in self.protokol.get("arama", []):
            cik = a.get("arayuzde_cikarilan") or {}
            if a.get("bulunan") is None:
                continue
            arayuz.append({"veritabani": a.get("veritabani", ""), "bulunan": int(a["bulunan"]), "cikarilan": cik})
            ind = sum(n for v, n in vt.items() if vt_esit(v, a.get("veritabani", "")))
            if int(a["bulunan"]) - sum(cik.values()) != ind:
                uyari.append(f"{a.get('veritabani')}: bulunan − arayüzde çıkarılan = {int(a['bulunan']) - sum(cik.values())}, indirilen = {ind}")
        c["bulunan"] = sum(x["bulunan"] for x in arayuz) if arayuz else c["indirilen"]
        c["arayuzde_cikarilan"] = sum(sum(x["cikarilan"].values()) for x in arayuz)
        if c["indirilen"] - c["mukerrer"] - c["otomatik"] != c["taranan"]:
            uyari.append("İndirilen − mükerrer − otomatik ≠ taranan")
        son = c["ba_haric"] + c["tm_haric"] + c["dahil"] + c["erisilemedi"] + c["belirsiz"] + c["tarama_bekliyor"] + c["tm_bekliyor"]
        if son != c["taranan"]:
            uyari.append("Taranan ≠ hariç + dahil + erişilemeyen + bekleyen")
        return {"c": c, "vt": vt, "ba_h": ba_h, "tm_h": tm_h, "oto_h": oto_h, "arayuz": arayuz, "uyari": uyari, "mod": mod}

    # ---------------------------------------------------- değişiklik kaydı
    def degisiklikler(self):
        cikti = list(self.degisiklik_ek)
        for r in self.kayitlar:
            if r.get("mukerrer_insan_karari"):
                b = r.get("mukerrer_insan_bilgi") or {}
                cikti.append({"tarih": b.get("tarih", ""), "kayit_no": r["kayit_no"], "alan": "mukerrer_durum",
                              "eski_deger": b.get("onceki", "Olası mükerrer"),
                              "yeni_deger": r["mukerrer_insan_karari"] + (f" (tutulan: {r['tutulan_kayit']})" if r["mukerrer_durum"] == "Mükerrer" else ""),
                              "neden": "insan uzman kararı" + (f": {b['not']}" if b.get("not") else ""), "kim": b.get("kodlayici", "")})
        for r in self.kayitlar:
            if r["mukerrer_durum"] == "Mükerrer":
                continue
            for asama, on in (("baslik_ozet", "ba"), ("tam_metin", "tm")):
                yz = self.ilk.get((r["kayit_no"], asama))
                for s in self._ins.get((r["kayit_no"], asama), []):
                    if s["tur"] == "kor" or not yz:
                        continue
                    eski, yeni = f"{yz['karar']} {yz['haric_kodu']}".strip(), f"{s['karar']} {s['haric_kodu']}".strip()
                    if eski != yeni:
                        cikti.append({"tarih": s.get("tarih", ""), "kayit_no": r["kayit_no"], "alan": f"{asama} kararı",
                                      "eski_deger": f"{eski} (YZ; güven: {yz['guven'] or '?'})", "yeni_deger": yeni,
                                      "neden": ("uzlaşma kararı" if s["tur"] == "uzlasma" else "insan uzman kararı") + (f": {s['not']}" if s.get("not") else ""),
                                      "kim": s["kodlayici"]})
        for o in self.onaylar:
            cikti.append({"tarih": o["tarih"], "kayit_no": "(toplu)", "alan": "onay", "eski_deger": "YZ ön kararı",
                          "yeni_deger": f"{len(o['kararlar'])} ön karar onaylandı", "neden": o.get("kapsam", ""), "kim": o["onaylayan"]})
        return cikti

    # ---------------------------------------------------- uyum
    def uyum(self):
        """Karşılaştırma başına: üç kategori, kesin karar çiftleri ve karar+kod düzeyi."""
        cikti = []
        muk = {r["kayit_no"] for r in self.kayitlar if r["mukerrer_durum"] == "Mükerrer"}

        def ekle(ad, aciklama, a, b, kume):
            disi = sorted(n for n in kume if n in muk)
            kume = [n for n in kume if n not in muk]
            ort = [n for n in kume if n in a and n in b]
            if not kume:
                return
            cift = [(a[n], b[n]) for n in ort]
            kesin = [(x, y) for x, y in cift if x[0] in ("Dahil", "Hariç") and y[0] in ("Dahil", "Hariç")]
            kd = lambda x: x[1] or "Hariç (kodsuz)" if x[0] == "Hariç" else x[0]
            ikisi = [(x, y) for x, y in kesin if x[0] == y[0] == "Hariç"]
            cikti.append({"ad": ad, "aciklama": aciklama, "istenen": len(kume), "karsilastirilan": len(ort),
                          "eslesmeyen": sorted(set(kume) - set(ort)), "mukerrer_disi": disi,
                          "karar": kappa([(x[0], y[0]) for x, y in cift]),
                          "kesin": kappa([(x[0], y[0]) for x, y in kesin]), "kesin_disi": len(cift) - len(kesin),
                          "karar_kod": kappa([(kd(x), kd(y)) for x, y in kesin]),
                          "ortak_haric_kod": kappa([(kd(x), kd(y)) for x, y in ikisi]),
                          "matris": matris([(kd(x), kd(y)) for x, y in cift]),
                          "uyusmazlik": [{"kayit_no": n, "a": f"{a[n][0]} {a[n][1]}".strip(), "b": f"{b[n][0]} {b[n][1]}".strip()}
                                         for n in ort if a[n] != b[n]]})

        t = lambda s: (s["karar"], s.get("haric_kodu", ""))
        for asama in ("baslik_ozet", "tam_metin"):
            yz = {n: t(k) for (n, a), k in self.ilk.items() if a == asama}
            for tur, ad, ac in (("acik", "YZ ön kararı – açık insan incelemesi", "Kör değildir: inceleyen, ön kararı ve gerekçesini görür. İncelemeye seçilen kayıtları kapsar."),
                                ("denetim", "YZ ön kararı – rastgele denetim örneklemi", "Kör değildir: yüksek/orta güvenli kararlardan rastgele seçilen kayıtlar.")):
                kod = OrderedDict()
                for s in self.insan:
                    if s["asama"] == asama and s["tur"] == tur:
                        kod.setdefault(s["kodlayici"], {})[s["kayit_no"]] = t(s)
                for kisi, m in kod.items():
                    ekle(f"{ad} ({kisi}; {ASAMA_AD[asama]})", ac, yz, m, sorted(m))
            kor = OrderedDict()
            for s in self.insan:
                if s["asama"] == asama and s["tur"] == "kor":
                    kor.setdefault(s["kodlayici"], {})[s["kayit_no"]] = t(s)
            once = {}
            for r in self.kayitlar:
                x = self.asama_karari(r["kayit_no"], "tam_metin", uzlasma=False) if r.get("tm_istendi") else ("", "")
                x = x if x[0] else self.asama_karari(r["kayit_no"], "baslik_ozet", uzlasma=False)
                if x[0]:
                    once[r["kayit_no"]] = (x[0], x[1])
            for kisi, m in kor.items():
                kume = sorted((self.kor.get(kisi) or {}).get("kayitlar") or m)
                ekle(f"YZ ön kararı – kör kodlayıcı ({kisi}; {ASAMA_AD[asama]})", "Bağımsız ve kör: kodlayıcı önceki kararları görmez.", yz, m, kume)
                ekle(f"Uzlaşma öncesi nihai karar – kör kodlayıcı ({kisi}; {ASAMA_AD[asama]})",
                     "Bağımsız ve kör. Uzlaşmada değişen kararlar bu hesaba girmez.", once, m, kume)
            ad = list(kor)
            for i in range(len(ad)):
                for j in range(i + 1, len(ad)):
                    ort = sorted(set(kor[ad[i]]) & set(kor[ad[j]]))
                    ekle(f"Kör kodlayıcı {ad[i]} – {ad[j]} ({ASAMA_AD[asama]})", "İki bağımsız insan kodlayıcı.", kor[ad[i]], kor[ad[j]], ort)
        return cikti


def vt_esit(a, b):
    k = lambda s: "wos" if ("web of science" in (s or "").lower() or (s or "").lower() == "wos") else (s or "").lower().strip()
    return k(a) == k(b)


def vt_kisa(v):
    return "WoS" if vt_esit(v, "WoS") else (v or "Diğer")


# ------------------------------------------------------------ istatistik
def kappa(ciftler):
    """n, yüzde uyum ve Cohen κ. Beklenen uyum 1 ise κ tanımsızdır (None)."""
    if not ciftler:
        return None
    n = len(ciftler)
    kat = sorted({x for p in ciftler for x in p})
    sa, sb = Counter(a for a, _ in ciftler), Counter(b for _, b in ciftler)
    uy = sum(a == b for a, b in ciftler)
    pe_pay = sum(sa[k] * sb[k] for k in kat)               # tam sayı: yuvarlama hatası yok
    po = uy / n
    k = None if pe_pay == n * n else round((po - pe_pay / (n * n)) / (1 - pe_pay / (n * n)), 3)
    return {"n": n, "uyusan": uy, "uyum": round(po * 100, 1), "kappa": k}


def kappa_yaz(d):
    if not d:
        return "hesaplanmadı (uygun çift yok)"
    return f"n = {d['n']}; uyuşan {d['uyusan']} (%{str(d['uyum']).replace('.', ',')}); κ = " + \
           ("tanımsız" if d["kappa"] is None else str(d["kappa"]).replace(".", ","))


def matris(ciftler):
    kat = sorted({x for p in ciftler for x in p}, key=lambda s: (s not in ("Dahil",), s))
    c = Counter(ciftler)
    return {"kategoriler": kat, "hucreler": [[c[(a, b)] for b in kat] for a in kat]}
