#!/usr/bin/env python3
"""karar_isle.py - Aşama 7–9: ön karar denetimi, insan inceleme dosyaları, insan kararlarının işlenmesi ve onay.

Alt komutlar (hepsi --calisma-dizini ve --protokol ister):
  kontrol    YZ ön kararlarını (kararlar.jsonl) kurallara göre denetler; eksik kayıtları listeler.
  inceleme   Açık inceleme dosyası: <onek>_insan_inceleme.xlsx (zorunlu kayıtlar, olası mükerrerler;
             --denetim N ile yüksek/orta güvenli kararlardan rastgele denetim örneklemi).
  kor        Bağımsız kodlayıcı için kör dosya: <onek>_kor_kodlama_<kodlayici>.xlsx (tabakalı rastgele örneklem).
  isle       Doldurulmuş dosyayı ya da metin listesini (kayıt no – karar – hariç kodu – not) içeri alır.
  onayla     İncelemeye seçilmeyen ön kararları araştırmacının açık onayıyla kesinleştirir.
  durum      Bekleyen işleri ve güncel sayıları yazar.

İnsan kararları insan_kararlari.jsonl dosyasına yazılır; YZ ön kararları hiçbir komutla değiştirilmez.
"""
import argparse, json, os, random, re, sys
from collections import Counter, OrderedDict
from datetime import date
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ortak import *
from ortak import ASAMA_AD, Durum
import kayit_yukle

BOS_SUTUN = ["insan_karar", "insan_haric_kodu", "insan_notu", "inceleyen", "tarih"]


# ------------------------------------------------------------ yardımcılar
def kilitle(du):
    """İncelemeye sunulan ilk ön kararları saklar; sonraki değişiklikler uyum hesabını etkilemez."""
    yol = os.path.join(du.dizin, D_KILIT)
    var = {(s["kayit_no"], norm_asama(s.get("asama"))) for s in jsonl_oku(yol)}
    yeni = [k for a, k in du.yz.items() if a not in var]
    if yeni:
        jsonl_yaz(yol, jsonl_oku(yol) + yeni)


def tabakali(kume, tabaka, n, tohum):
    """En büyük kalan yöntemiyle orantılı tabakalı rastgele örneklem (sabit tohum)."""
    rnd = random.Random(tohum)
    g = OrderedDict()
    for no in sorted(kume):
        g.setdefault(tabaka(no), []).append(no)
    n = min(n, len(kume))
    pay = {k: n * len(v) / len(kume) for k, v in g.items()}
    al = {k: int(p) for k, p in pay.items()}
    for k in sorted(pay, key=lambda k: (-(pay[k] - al[k]), str(k)))[:n - sum(al.values())]:
        al[k] += 1
    sec = [x for k, v in sorted(g.items(), key=lambda x: str(x[0])) for x in rnd.sample(v, al[k])]
    rnd.shuffle(sec)
    return sec, {str(k): {"evren": len(g[k]), "örneklem": al[k]} for k in g}


def baglanti(r):
    return f"https://doi.org/{r['doi']}" if r["doi"].startswith("10.") else r.get("url", "")


class Kitap:
    """XLSX yazımı: başlık biçimi, doldurulacak sarı sütunlar, açılır listeler."""

    def __init__(self, yol, ozellik=None):
        import xlsxwriter
        self.wb = xlsxwriter.Workbook(yol, {"strings_to_urls": False, "strings_to_formulas": False})
        f = {"font_name": "Arial", "font_size": 10, "valign": "top"}
        self.n = self.wb.add_format(f)
        self.w = self.wb.add_format({**f, "text_wrap": True})
        self.b = self.wb.add_format({**f, "bold": True, "font_color": "#FFFFFF", "bg_color": "#1F4E79", "text_wrap": True})
        self.s = self.wb.add_format({**f, "bg_color": "#FFF2CC", "text_wrap": True, "border": 1, "border_color": "#D9D9D9"})
        self.k = self.wb.add_format({**f, "bold": True, "font_size": 12})
        self.wb.set_properties(ozellik or {"title": "include-exclude"})

    def sayfa(self, ad, basliklar, satirlar, genislik, doldur=(), liste=None):
        ws = self.wb.add_worksheet(ad)
        for j, h in enumerate(basliklar):
            ws.write_string(0, j, h, self.b)
            ws.set_column(j, j, genislik.get(h, 14))
            for i, s in enumerate(satirlar, 1):
                ws.write_string(i, j, str(s.get(h, "") or ""), self.s if h in doldur else (self.w if h in ("baslik", "ozet", "gerekce", "olcut_degerlendirme", "kanit", "neden") else self.n))
            if liste and h in liste and satirlar:
                ws.data_validation(1, j, len(satirlar), j, {"validate": "list", "source": liste[h], "ignore_blank": True})
        ws.freeze_panes(1, 1)
        if satirlar:
            ws.autofilter(0, 0, len(satirlar), len(basliklar) - 1)
        return ws

    def metin(self, ad, satirlar):
        ws = self.wb.add_worksheet(ad)
        ws.set_column(0, 0, 130)
        for i, s in enumerate(satirlar):
            bas = s.startswith("# ")
            ws.write_string(i, 0, s[2:] if bas else s, self.k if bas else self.w)
        return ws


def olcut_satirlari(p):
    c = ["# Ölçütler"]
    for o in p.get("olcutler", []):
        c.append(f"{o['kod']} – {o.get('bilesen', '')}: ✓ {o.get('dahil', '')} | ✗ {o.get('haric', '')} | ? {o.get('belirsiz', '')}" +
                 (f" | Sınır örneği: {o['sinir_ornegi']}" if o.get("sinir_ornegi") else ""))
    c += ["", "# Hariç kodları (sıralı; ilk karşılanmayan ölçütün kodu yazılır)"]
    c += [f"{h.get('sira', '')}. {k} – {h.get('ad', '')} ({h.get('olcut', '')})" for k, h in haric_kodlari(p).items()]
    return c


# ------------------------------------------------------------ kontrol
def k_kontrol(a, p):
    du = Durum(a.calisma_dizini, p, a.kararlar)
    eksik = [r["kayit_no"] for r in du.kayitlar if r["mukerrer_durum"] != "Mükerrer" and not r["oto_kod"] and (r["kayit_no"], "baslik_ozet") not in du.yz]
    sorun = OrderedDict()
    for (no, asama), k in sorted(du.yz.items()):
        s = karar_sorunlari(k, p)
        if s:
            sorun[f"{no} ({ASAMA_AD.get(asama, asama)})"] = s
    say = Counter((k["karar"] or "?") + (f" {k['haric_kodu']}" if k["haric_kodu"] else "") for (n, x), k in du.yz.items() if x == "baslik_ozet")
    guv = Counter(k["guven"] or "?" for (n, x), k in du.yz.items() if x == "baslik_ozet")
    bilinmeyen = sum(1 for (n, x), k in du.yz.items() if x == "baslik_ozet" and k["karar"] == "Belirsiz")
    n = sum(say.values())
    return {"karar_sayilari": dict(say), "guven": dict(guv), "belirsiz_orani": f"%{round(100 * bilinmeyen / n, 1)}" if n else "",
            "karari_eksik_kayit": len(eksik), "eksik_ilk_50": eksik[:50], "kural_sorunlari": sorun, "uyarilar": du.uyarilar}


# ------------------------------------------------------------ açık inceleme
def k_inceleme(a, p):
    du = Durum(a.calisma_dizini, p, a.kararlar)
    eksik = [r["kayit_no"] for r in du.kayitlar if r["nihai_durum"] == "Tarama bekliyor"]
    if eksik:
        dur(f"{len(eksik)} kaydın ön kararı yok (ör. {', '.join(eksik[:8])}). Önce tarama tamamlanmalı.")
    kilitle(du)
    B = ["kayit_no", "inceleme_turu", "neden", "on_karar", "on_haric_kodu", "guven", "olcut_degerlendirme", "gerekce", "kanit", "baslik",
         "yazarlar", "yil", "kaynak", "belge_turu", "veritabani", "doi", "baglanti", "anahtar_sozcukler", "dizin_sozcukleri", "ozet", "tutulan_kayit"] + BOS_SUTUN

    def satir(no, tur, asama, neden):
        r, k = du.by[no], du.yz.get((no, asama), {})
        s = {x: r.get(x, "") for x in B}
        s.update(inceleme_turu=tur, neden=neden, on_karar=k.get("karar", ""), on_haric_kodu=k.get("haric_kodu", ""), guven=k.get("guven", ""),
                 olcut_degerlendirme=k.get("olcut_degerlendirme", ""), gerekce=k.get("gerekce", ""), kanit=k.get("kanit", ""), baglanti=baglanti(r), tutulan_kayit="")
        s.update({x: "" for x in BOS_SUTUN})
        return s

    mod, bo, tm, muk = tm_modu(p), [], [], []
    for r in du.kayitlar:
        no = r["kayit_no"]
        if r["mukerrer_durum"] == "Mükerrer" or r["oto_kod"]:
            continue
        for asama, hedef in (("baslik_ozet", bo), ("tam_metin", tm)):
            if (no, asama) in du._ins and any(s["tur"] != "kor" for s in du._ins[(no, asama)]):
                continue
            ned = du.zorunlu_nedenler(no, asama)
            if asama == "baslik_ozet" and mod == "secici" and du.yz[(no, asama)]["karar"] == "Belirsiz" and not r["tm_karar"]:
                s = satir(no, ASAMA_AD["tam_metin"], asama, "; ".join(ned))     # seçici modda Belirsiz kayıt tam metin incelemesine gider
                tm.append(s)
                continue
            if asama == "baslik_ozet" and (mod == "tam" or (no, "tam_metin") in du.yz) and du.yz[(no, asama)]["karar"] in ("Dahil", "Belirsiz"):
                ned = [x for x in ned if x not in ("Belirsiz karar", "Düşük güven", "Sınır durumu")]
            if ned:
                hedef.append(satir(no, ASAMA_AD[asama], asama, "; ".join(ned)))
        if r["mukerrer_durum"] == "Olası mükerrer":
            t = du.by[r["tutulan_kayit"]]
            muk.append({"kayit_no": no, "inceleme_turu": "mükerrer", "yontem": r["eslesme_yontemi"], "benzerlik": r["benzerlik"], "tutulan_kayit": t["kayit_no"],
                        **{f"{x}_{i}": z.get(x, "") for i, z in ((1, t), (2, r)) for x in ("baslik", "yazarlar", "yil", "kaynak", "belge_turu", "doi", "veritabani")}})
    den, bilgi = [], None
    if a.denetim:
        guv = [norm_guven(x) for x in a.denetim_guven.split(",")]
        zor = {s["kayit_no"] for s in bo + tm}
        yapilan = {s["kayit_no"] for s in du.insan if s["tur"] != "kor"}
        evren = [n for (n, x), k in du.yz.items() if x == "baslik_ozet" and k["guven"] in guv and n not in zor and n not in yapilan
                 and k["karar"] in ("Dahil", "Hariç") and du.by[n]["mukerrer_durum"] != "Mükerrer" and not du.by[n]["oto_kod"]]
        rnd = random.Random(a.tohum)
        sec = sorted(rnd.sample(sorted(evren), min(a.denetim, len(evren))))
        den = [satir(n, "denetim", "baslik_ozet", "Rastgele denetim örneklemi") for n in sec]
        bilgi = {"n": len(sec), "evren": len(evren), "guven": guv, "tohum": a.tohum, "tarih": date.today().isoformat(), "kayitlar": sec}
        json_yaz(os.path.join(a.calisma_dizini, D_DENETIM), bilgi)
    if not (bo or tm or muk or den):
        return {"mesaj": "İncelemeye gidecek kayıt yok."}
    os.makedirs(a.cikti, exist_ok=True)
    yol = os.path.join(a.cikti, f"{a.onek}_insan_inceleme.xlsx")
    kt = Kitap(yol)
    kt.metin("kilavuz", ["# İnsan uzman incelemesi", "Yalnız sarı sütunları doldurun. Diğer sütunları ve kayıt numaralarını değiştirmeyin.",
        "insan_karar: Dahil / Hariç. Karar tam metin gerektiriyorsa 'Tam metin' yazabilirsiniz. 'mukerrer' sayfasında: Mükerrer / Özgün.",
        "insan_haric_kodu: Hariç kararında zorunludur; hiyerarşide ilk karşılanmayan ölçütün kodudur.",
        "İnceleme sırasında kaydın başka bir kaydın kopyası olduğu görülürse insan_karar = Mükerrer yazın ve tutulan_kayit sütununa kopyası olduğu kayıt numarasını girin.",
        "Karar tam metne dayanıyorsa insan_notu 'Tam metin' sözcükleriyle başlasın ve sayfa/bölüm verilsin.",
        "Birden çok inceleyen varsa her biri dosyanın ayrı kopyasını doldurur.", "",
        "Örnek: R0044 | insan_karar: Dahil | insan_haric_kodu: (boş) | insan_notu: Tam metin; s. 4: ders yüz yüze ve çevrim içi yürütülmüş",
        "Örnek: R0297 | insan_karar: Hariç | insan_haric_kodu: H4 | insan_notu: terim başka anlamda kullanılmış", ""] + olcut_satirlari(p))
    G = {"baslik": 55, "ozet": 90, "gerekce": 45, "kanit": 40, "olcut_degerlendirme": 45, "neden": 28, "yazarlar": 26, "kaynak": 28, "doi": 24,
         "baglanti": 28, "anahtar_sozcukler": 34, "dizin_sozcukleri": 34, "insan_notu": 45, "kayit_no": 9, "yil": 6}
    kodlar = list(haric_kodlari(p))
    L = {"insan_karar": ["Dahil", "Hariç", "Tam metin", "Mükerrer"], "insan_haric_kodu": kodlar}
    for ad, s in (("baslik_ozet", bo), ("tam_metin", tm), ("denetim", den)):
        if s:
            kt.sayfa(ad, B, s, G, set(BOS_SUTUN) | {"tutulan_kayit"}, {k: v for k, v in L.items() if v})
    if muk:
        M = ["kayit_no", "inceleme_turu", "yontem", "benzerlik", "tutulan_kayit"] + [f"{x}_{i}" for x in ("baslik", "yazarlar", "yil", "kaynak", "belge_turu", "doi", "veritabani") for i in (1, 2)] + BOS_SUTUN
        kt.sayfa("mukerrer", M, muk, {"baslik_1": 50, "baslik_2": 50, "yontem": 34, "insan_notu": 40, "kaynak_1": 26, "kaynak_2": 26}, set(BOS_SUTUN), {"insan_karar": ["Mükerrer", "Özgün"]})
    kt.wb.close()
    return {"dosya": yol, "baslik_ozet": len(bo), "tam_metin": len(tm), "olasi_mukerrer": len(muk), "denetim_orneklemi": len(den),
            "nedenler": dict(Counter(x for s in bo + tm for x in s["neden"].split("; ")))}


# ------------------------------------------------------------ kör kodlama
def k_kor(a, p):
    du = Durum(a.calisma_dizini, p, a.kararlar)
    yol_k = os.path.join(a.calisma_dizini, D_KOR)
    if a.iptal:
        if a.kodlayici not in du.kor:
            dur(f"Kör örneklem yok: {a.kodlayici}")
        del du.kor[a.kodlayici]
        json_yaz(yol_k, du.kor)
        return {"mesaj": f"{a.kodlayici} için kör örneklem kaldırıldı."}
    if a.kodlayici in du.kor:
        dur(f"{a.kodlayici} için örneklem zaten çekilmiş. Yeniden çekmek için önce --iptal kullanın.")
    evren = [r["kayit_no"] for r in du.kayitlar if r["mukerrer_durum"] != "Mükerrer" and not r["oto_kod"] and r["ba_karar"]]
    if not evren:
        dur("Kör örneklem için karara bağlanmış kayıt yok.")
    kilitle(du)
    ayni = next((o for o in du.kor.values()), None) if a.ayni_orneklem else None
    if a.ayni_orneklem and not ayni:
        dur("--ayni-orneklem için daha önce çekilmiş bir kör örneklem gerekir.")
    n = a.n or max(1, round(len(evren) * a.oran))
    tab = lambda no: " ".join(x for x in (du.by[no]["ba_karar"], du.by[no]["ba_kod"]) if x)
    sec, dag = (list(ayni["kayitlar"]), ayni["tabakalar"]) if ayni else tabakali(evren, tab, n, a.tohum)
    if ayni:
        random.Random(a.tohum + 1).shuffle(sec)
    os.makedirs(a.cikti, exist_ok=True)
    ad = re.sub(r"\W+", "_", a.kodlayici)
    yol = os.path.join(a.cikti, f"{a.onek}_kor_kodlama_{ad}.xlsx")
    kt = Kitap(yol, {"title": "Kör kodlama"})
    kt.metin("kilavuz", ["# Bağımsız kodlama kılavuzu", "Her kaydı yalnız başlık, özet ve anahtar sözcüklere göre, aşağıdaki ölçütlerle bağımsız olarak kodlayın.",
        "insan_karar: Dahil / Hariç / Belirsiz. Hariç kararında insan_haric_kodu zorunludur: hiyerarşide ilk karşılanmayan ölçütün kodu.",
        "Kodlama bitene kadar diğer kodlayıcılarla kararları paylaşmayın.", ""] + olcut_satirlari(p))
    B = ["kayit_no", "baslik", "ozet", "anahtar_sozcukler", "dizin_sozcukleri", "yil", "kaynak", "belge_turu", "insan_karar", "insan_haric_kodu", "insan_notu"]
    L = {"insan_karar": ["Dahil", "Hariç", "Belirsiz"], "insan_haric_kodu": list(haric_kodlari(p))}
    kt.sayfa("kodlama", B, [{x: du.by[no].get(x, "") if x[:5] != "insan" else "" for x in B} for no in sec],
             {"baslik": 55, "ozet": 100, "anahtar_sozcukler": 34, "dizin_sozcukleri": 34, "kaynak": 28, "insan_notu": 45, "kayit_no": 9, "yil": 6},
             {"insan_karar", "insan_haric_kodu", "insan_notu"}, {k: v for k, v in L.items() if v})
    kt.wb.close()
    du.kor[a.kodlayici] = {"asama": "baslik_ozet", "n": len(sec), "evren": len(evren), "tohum": a.tohum, "tabakalar": dag,
                           "tarih": date.today().isoformat(), "kayitlar": sec}
    json_yaz(yol_k, du.kor)
    return {"dosya": yol, "n": len(sec), "evren": len(evren), "tabakalar": dag, "not": "Tabaka bilgisi yalnız çalışma dizininde tutulur; dosyada yer almaz."}


# ------------------------------------------------------------ içeri alma
def satir_oku(yol):
    """XLSX (bütün sayfalar), CSV, JSONL ya da metin listesi → sözlük listesi."""
    u = os.path.splitext(yol)[1].lower()
    if u == ".jsonl":
        return jsonl_oku(yol)
    if u in (".xlsx", ".xls", ".csv"):
        import pandas as pd
        if u == ".csv":
            sayfa = {"csv": pd.read_csv(yol, dtype=str, keep_default_na=False, encoding="utf-8-sig", sep=None, engine="python")}
        else:
            sayfa = pd.read_excel(yol, sheet_name=None, dtype=str, keep_default_na=False)
        c = []
        for ad, df in sayfa.items():
            df.columns = [temiz(x).lower() for x in df.columns]
            if "kayit_no" in df.columns and "insan_karar" in df.columns:
                for s in df.to_dict("records"):
                    s = {k: temiz(v) for k, v in s.items()}
                    if s["kayit_no"]:
                        c.append({**s, "_sayfa": ad})
        return c
    c = []
    for i, s in enumerate(kayit_yukle.dosya_oku(yol).splitlines(), 1):
        s = s.strip().lstrip("-•* ").strip()
        if not s or s.startswith("#"):
            continue
        ayrac = r"(?<=\s)[–—-](?=\s|$)" if re.match(r"R\d+\s+[–—-]\s", s) else r"[|;\t]"
        b = [x.strip() for x in re.split(ayrac, s, maxsplit=3)]
        m = re.fullmatch(r"R\d+", b[0])
        if not m:
            c.append({"kayit_no": b[0], "insan_karar": "", "_hata": f"satır {i} çözümlenemedi: {s[:80]}"})
            continue
        b += [""] * (4 - len(b))
        if norm_karar(b[1]) == "Mükerrer":
            h = re.search(r"R\d+", b[2] + " " + b[3])
            c.append({"kayit_no": b[0], "insan_karar": b[1], "tutulan_kayit": h.group(0) if h else "", "insan_notu": b[3]})
        elif b[2] and not re.fullmatch(r"[A-ZÇĞİÖŞÜ]{1,3}\d+", b[2]):
            c.append({"kayit_no": b[0], "insan_karar": b[1], "insan_haric_kodu": "", "insan_notu": " – ".join(x for x in b[2:] if x)})
        else:
            c.append({"kayit_no": b[0], "insan_karar": b[1], "insan_haric_kodu": b[2], "insan_notu": b[3]})
    return c


def k_isle(a, p):
    du = Durum(a.calisma_dizini, p, a.kararlar)
    if not os.path.exists(a.girdi):
        dur(f"Dosya yok: {a.girdi}")
    kodlar, bugun = haric_kodlari(p), a.tarih or date.today().isoformat()
    satirlar = satir_oku(a.girdi)
    if not satirlar:
        dur("Dosyada kayit_no ve insan_karar sütunları (ya da 'kayıt no – karar – kod – not' satırları) bulunamadı.")
    kilitle(du)
    mevcut = {(s["kayit_no"], s["asama"], s["tur"], s["kodlayici"]): s for s in du.insan}
    onceki = dict(mevcut)
    muk = json_oku(os.path.join(a.calisma_dizini, D_MUK_KARAR), {})
    hata, bos, yeni, ayni, guncel, muk_yeni, gorulen = [], [], 0, 0, 0, 0, {}
    for s in satirlar:
        no = temiz(s.get("kayit_no")).upper()
        h = lambda m: hata.append({"kayit_no": no, "sorun": m, "dosya": os.path.basename(a.girdi)})
        if s.get("_hata"):
            h(s["_hata"]); continue
        tur_s = temiz(s.get("inceleme_turu")).lower()
        ham_karar = temiz(s.get("insan_karar") or s.get("karar"))
        if not ham_karar:
            if no in du.by:
                bos.append(no)
            continue
        karar, kod, notu = norm_karar(ham_karar), temiz(s.get("insan_haric_kodu") or s.get("haric_kodu")).upper(), temiz(s.get("insan_notu") or s.get("not"))
        kisi = temiz(a.kodlayici or s.get("inceleyen") or s.get("kodlayici"))
        if no not in du.by:
            h("Tanınmayan kayıt no"); continue
        if not karar or karar == "Erişilemedi" and tur_s not in ("tam metin", "tam_metin"):
            h(f"Tanınmayan karar: '{ham_karar}'"); continue
        if not kisi:
            h("İnceleyen belirtilmemiş (dosyada 'inceleyen' sütunu ya da --kodlayici)"); continue
        # mükerrer kararı
        if karar in ("Mükerrer", "Özgün"):
            if a.tur == "kor":
                h("Kör kodlamada mükerrer kararı verilemez"); continue
            r = du.by[no]
            hedef = temiz(s.get("tutulan_kayit")).upper() or r.get("tutulan_kayit", "")
            if karar == "Mükerrer" and (hedef not in du.by or hedef == no):
                h("Mükerrer kararında geçerli bir tutulan_kayit gerekli"); continue
            if karar == "Özgün" and tur_s != "mükerrer" and not r.get("tutulan_kayit"):
                h("Özgün kararı yalnız mükerrer incelemesinde kullanılır"); continue
            v = {"karar": karar, "tutulan_kayit": hedef if karar == "Mükerrer" else "", "kodlayici": kisi, "tarih": temiz(s.get("tarih")) or bugun, "not": notu,
                 "onceki": r["mukerrer_durum"]}
            e = muk.get(no)
            e = e if isinstance(e, dict) else ({"karar": norm_karar(e)} if e else None)
            if e and (e["karar"], e.get("tutulan_kayit") or v["tutulan_kayit"]) == (v["karar"], v["tutulan_kayit"]):
                ayni += 1; continue
            if e and not a.guncelle:
                h(f"Önceki mükerrer kararıyla çelişiyor ({e['karar']} → {karar}); bilinçli değişiklik için --guncelle"); continue
            if e:
                v["onceki"] = e["karar"]
            muk[no] = v; muk_yeni += 1
            continue
        asama = norm_asama(a.asama or ("tam_metin" if tur_s.startswith("tam") else "baslik_ozet"))
        tur = a.tur if a.tur != "acik" else ("denetim" if tur_s == "denetim" else "acik")
        if karar == "Hariç":
            if not kod:
                h("Hariç kararında hariç kodu eksik"); continue
            if kod not in kodlar:
                h(f"Protokolde olmayan hariç kodu: {kod}"); continue
        elif kod:
            h(f"{karar} kararında hariç kodu olmamalı ({kod})"); continue
        if tur == "kor" and kisi in du.kor and no not in du.kor[kisi]["kayitlar"]:
            h("Kayıt bu kodlayıcının kör örnekleminde değil"); continue
        if tur == "uzlasma" and karar not in ("Dahil", "Hariç"):
            h("Uzlaşma kararı Dahil ya da Hariç olmalı"); continue
        if tur == "uzlasma" and not notu:
            h("Uzlaşma kararında gerekçe (insan_notu) zorunlu"); continue
        day = "tam metin" if asama == "tam_metin" or notu.lower().startswith("tam metin") else ""
        v = {"kayit_no": no, "asama": asama, "tur": tur, "kodlayici": kisi, "karar": karar, "haric_kodu": kod, "not": notu, "dayanak": day,
             "tarih": temiz(s.get("tarih")) or bugun, "kaynak_dosya": os.path.basename(a.girdi), "protokol_surumu": temiz(p.get("surum"))}
        anahtar = (no, asama, tur, kisi)
        if anahtar in gorulen and gorulen[anahtar] != (karar, kod):
            h("Aynı dosyada bu kayıt için çelişen iki karar var; ikisi de işlenmedi")
            if anahtar in onceki:
                mevcut[anahtar] = onceki[anahtar]
            elif mevcut.pop(anahtar, None):
                yeni -= 1
            continue
        gorulen[anahtar] = (karar, kod)
        e = mevcut.get(anahtar)
        if e and (e["karar"], e["haric_kodu"]) == (karar, kod):
            ayni += 1; continue
        if e and not a.guncelle:
            h(f"Önceki kararla çelişiyor ({e['karar']} {e['haric_kodu']} → {karar} {kod}); bilinçli değişiklik için --guncelle"); continue
        if e:
            guncel += 1
            jsonl_yaz(os.path.join(a.calisma_dizini, D_DEGISIKLIK), du.degisiklik_ek + [{"tarih": v["tarih"], "kayit_no": no, "alan": f"insan kararı ({tur})",
                      "eski_deger": f"{e['karar']} {e['haric_kodu']}".strip(), "yeni_deger": f"{karar} {kod}".strip(), "neden": notu or "inceleyen kararını güncelledi", "kim": kisi}])
            du.degisiklik_ek = jsonl_oku(os.path.join(a.calisma_dizini, D_DEGISIKLIK))
        else:
            yeni += 1
        mevcut[anahtar] = v
    jsonl_yaz(os.path.join(a.calisma_dizini, D_INSAN), list(mevcut.values()))
    json_yaz(os.path.join(a.calisma_dizini, D_HATA), hata)
    sonuc = {"yeni_karar": yeni, "guncellenen": guncel, "zaten_islenmis": ayni, "mukerrer_karari": muk_yeni,
             "bos_birakilan": len(set(bos)), "bos_ilk_30": sorted(set(bos))[:30], "hatali_satir": len(hata), "hatalar": hata}
    if muk_yeni:
        json_yaz(os.path.join(a.calisma_dizini, D_MUK_KARAR), muk)
        s = kayit_yukle.yeniden_kur(a.calisma_dizini, p, yalniz_bekleyen=True)
        sonuc["mukerrer_yeniden_hesap"] = {k: s[k] for k in ("kesin_mukerrer", "olasi_mukerrer", "ozgun", "taranacak")}
    sonuc["bekleyen_kayit"] = len(Durum(a.calisma_dizini, p, a.kararlar).bekleyenler())
    return sonuc


# ------------------------------------------------------------ toplu onay ve durum
def k_onayla(a, p):
    if not temiz(a.onaylayan):
        dur("--onaylayan boş olamaz.")
    du = Durum(a.calisma_dizini, p, a.kararlar)
    kilitle(du)
    al, say = {}, Counter()
    for r in du.kayitlar:
        for asama in ("baslik_ozet", "tam_metin"):
            if r["bekleyen"] and f"{ASAMA_AD[asama]}: araştırmacı onayı" in r["bekleyen"]:
                k = du.yz[(r["kayit_no"], asama)]
                al[f"{r['kayit_no']}|{asama}"] = du.imza(k)
                say[f"{k['karar']} {k['haric_kodu']}".strip() + f" ({k['guven']})"] += 1
    if not al:
        return {"mesaj": "Toplu onay bekleyen ön karar yok."}
    if not a.evet:
        return {"onay_bekleyen": len(al), "dagilim": dict(say), "mesaj": "Onay kaydedilmedi. Araştırmacı bu grubu açıkça onayladıysa komutu --evet ile yineleyin."}
    o = {"onaylayan": temiz(a.onaylayan), "tarih": a.tarih or date.today().isoformat(), "protokol_surumu": temiz(p.get("surum")),
         "kapsam": a.kapsam or "İncelemeye seçilmeyen yüksek/orta güvenli YZ ön kararlarının toplu onayı (tek tek inceleme değildir)",
         "dagilim": dict(say), "kararlar": al}
    json_yaz(os.path.join(a.calisma_dizini, D_ONAY), du.onaylar + [o])
    return {"onaylanan": len(al), "dagilim": dict(say), "onaylayan": o["onaylayan"], "bekleyen_kayit": len(Durum(a.calisma_dizini, p, a.kararlar).bekleyenler())}


def k_durum(a, p):
    du = Durum(a.calisma_dizini, p, a.kararlar)
    b = du.bekleyenler()
    ps = du.prisma()
    ned = Counter(re.sub(r"\(R\d+\)", "", x).strip() for r in b for x in r["bekleyen"].split("; "))
    return {"sayilar": dict(ps["c"]), "haric": {"otomatik": dict(ps["oto_h"]), "baslik_ozet": dict(ps["ba_h"]), "tam_metin": dict(ps["tm_h"])},
            "nihai_rapor_uretilebilir": not b, "bekleyen_kayit": len(b), "bekleme_nedenleri": dict(ned), "bekleyen_ilk_30": [r["kayit_no"] for r in b[:30]],
            "uyum": [{"ad": u["ad"], "karar": kappa_yaz(u["karar"]), "karar_kod": kappa_yaz(u["karar_kod"])} for u in du.uyum()],
            "uyarilar": du.uyarilar + ps["uyari"], "son_dosyadaki_hatalar": len(du.hatalar)}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    alt = ap.add_subparsers(dest="komut", required=True)
    P = {}
    for ad in ("kontrol", "inceleme", "kor", "isle", "onayla", "durum"):
        P[ad] = alt.add_parser(ad)
        P[ad].add_argument("--calisma-dizini", required=True); P[ad].add_argument("--protokol", required=True)
        P[ad].add_argument("--kararlar", help=f"varsayılan: <calisma-dizini>/{D_KARAR}")
    for ad in ("inceleme", "kor"):
        P[ad].add_argument("--onek", default="eleme"); P[ad].add_argument("--cikti", default="ciktilar"); P[ad].add_argument("--tohum", type=int, default=42)
    P["inceleme"].add_argument("--denetim", type=int, default=0, help="rastgele denetim örneklemi büyüklüğü")
    P["inceleme"].add_argument("--denetim-guven", default="Yüksek,Orta")
    P["kor"].add_argument("--kodlayici", required=True); P["kor"].add_argument("--oran", type=float, default=0.10); P["kor"].add_argument("--n", type=int)
    P["kor"].add_argument("--ayni-orneklem", action="store_true", help="ilk kör örneklemi ikinci kodlayıcıya da verir"); P["kor"].add_argument("--iptal", action="store_true")
    P["isle"].add_argument("--girdi", required=True); P["isle"].add_argument("--tur", choices=["acik", "kor", "uzlasma"], default="acik")
    P["isle"].add_argument("--kodlayici"); P["isle"].add_argument("--asama", choices=["baslik_ozet", "tam_metin"]); P["isle"].add_argument("--tarih")
    P["isle"].add_argument("--guncelle", action="store_true", help="aynı kişinin önceki kararını bilerek değiştirir")
    P["onayla"].add_argument("--onaylayan", required=True); P["onayla"].add_argument("--kapsam"); P["onayla"].add_argument("--tarih"); P["onayla"].add_argument("--evet", action="store_true")
    a = ap.parse_args()
    s = {"kontrol": k_kontrol, "inceleme": k_inceleme, "kor": k_kor, "isle": k_isle, "onayla": k_onayla, "durum": k_durum}[a.komut](a, protokol_oku(a.protokol))
    print(json.dumps(s, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
