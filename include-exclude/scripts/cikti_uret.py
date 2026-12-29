#!/usr/bin/env python3
"""cikti_uret.py - Aşama 7 ve 9: ön ya da nihai eleme raporu (XLSX + HTML, PRISMA 2020).

Kullanım:
  python cikti_uret.py --calisma-dizini DIR --protokol protokol.json --onek proje --cikti ciktilar --mod on
  python cikti_uret.py --calisma-dizini DIR --protokol protokol.json --onek proje --cikti ciktilar --mod nihai

--mod on    : her an üretilebilir; kesinleşmemiş kayıt sayısı gösterilir.
--mod nihai : bekleyen tek bir kayıt varsa durur (çıkış kodu 3) ve kayıtları listeler.
"""
import argparse, html, json, os, re, sys
from collections import Counter
from datetime import date
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ortak import ASAMA_AD, Durum, haric_kodlari, json_yaz, kappa_yaz, protokol_oku

SURUM = "1.0.0"

# ------------------------------------------------------------ XLSX
def xlsx_yaz(yol, du, ps, uyum, on):
    """Sayılar formülle yazılır; Python'da hesaplanan değer de hücrede saklanır (yeniden hesaplama gerekmez)."""
    import xlsxwriter
    from xlsxwriter.utility import xl_col_to_name as ad_
    p, K_, c = du.protokol, du.kayitlar, ps["c"]
    wb = xlsxwriter.Workbook(yol, {"strings_to_urls": False, "strings_to_formulas": False, "strings_to_numbers": False})
    f = {"font_name": "Arial", "font_size": 10, "valign": "top"}
    n_, kal = wb.add_format(f), wb.add_format({**f, "bold": True, "font_size": 11})
    bas, sar = wb.add_format({**f, "bold": True, "font_color": "#FFFFFF", "bg_color": "#1F4E79", "text_wrap": True}), wb.add_format({**f, "text_wrap": True})
    uyr = wb.add_format({**f, "bold": True, "font_color": "#8A5A00", "bg_color": "#FFF4DC", "text_wrap": True})
    oz = wb.add_worksheet("ozet"); pr_ = wb.add_worksheet("protokol")

    def sayfa(ad, B, satirlar, gen=None):
        ws = wb.add_worksheet(ad)
        for j, h in enumerate(B):
            ws.write_string(0, j, h, bas); ws.set_column(j, j, (gen or {}).get(h, min(max(len(h) + 2, 11), 40)))
            for i, s in enumerate(satirlar, 1):
                v = s.get(h, "")
                if isinstance(v, (int, float)) and not isinstance(v, bool): ws.write_number(i, j, v, n_)
                else: ws.write_string(i, j, str("" if v is None else v)[:32767], n_)
        ws.freeze_panes(1, 1)
        if satirlar: ws.autofilter(0, 0, len(satirlar), len(B) - 1)
        return ws

    K = ["kayit_no", "veritabani", "kaynak_dosya", "kaynak_satir", "kaynak_id", "baslik", "yazarlar", "yil", "kaynak", "doi", "belge_turu", "dil",
         "anahtar_sozcukler", "dizin_sozcukleri", "ozet", "eksik_alanlar", "mukerrer_durum", "tutulan_kayit", "eslesme_yontemi", "benzerlik", "birlestirme_notu",
         "oto_kod", "ba_karar", "ba_kod", "tm_karar", "tm_kod", "nicel_veri", "bagimli_kayit", "nihai_durum", "dayanak", "bekleyen"]
    son = len(K_) + 1
    def rng(a):
        s = ad_(K.index(a)); return f"tum_kayitlar!${s}$2:${s}${son}"
    say = lambda a, kosul: sum(1 for r in K_ if kosul(str(r.get(a, "") or "")))
    def formul(ws, r, col, fo, deger, fm=n_): ws.write_formula(r, col, "=" + fo, fm, deger)

    # ozet
    oz.set_column(0, 0, 50); oz.set_column(1, 1, 16); oz.set_column(2, 2, 14); oz.set_column(3, 3, 60)
    oz.write_string(0, 0, p.get("baslik", "Eleme özeti"), wb.add_format({**f, "bold": True, "font_size": 13}))
    oz.write_string(1, 0, f"{'ÖN RAPOR – kararlar kesinleşmemiştir' if on else 'NİHAİ RAPOR'} | Çalışma türü: {p.get('calisma_turu', '')} | Çerçeve: {p.get('cerceve', '')} | Protokol sürümü: {p.get('surum', '')} | {date.today().isoformat()} | include-exclude {SURUM}", uyr if on else n_)
    oz.write_string(2, 0, "Gösterge", bas); oz.write_string(2, 1, "n", bas)
    bw = lambda s: (lambda x: x.startswith(s))
    S = [("İndirilen kayıtlar (toplam)", f"COUNTA({rng('kayit_no')})", c["indirilen"]),
         ("Mükerrer (ayıklanan)", f'COUNTIF({rng("mukerrer_durum")},"Mükerrer")', c["mukerrer"]),
         ("Olası mükerrer (insan kararı bekleyen)", f'COUNTIF({rng("mukerrer_durum")},"Olası mükerrer")', say("mukerrer_durum", lambda x: x == "Olası mükerrer")),
         ("Otomatik filtreyle çıkarılan", f'COUNTIF({rng("nihai_durum")},"Hariç – otomatik*")', c["otomatik"]),
         ("Başlık–özette taranan", "B4-B5-B7", c["taranan"]),
         ("Başlık–özette hariç", f'COUNTIF({rng("nihai_durum")},"Hariç – başlık/özet*")', c["ba_haric"]),
         ("Tarama bekleyen", f'COUNTIF({rng("nihai_durum")},"Tarama bekliyor")', c["tarama_bekliyor"]),
         ("Tam metin bekleyen", f'COUNTIF({rng("nihai_durum")},"Tam metin bekleniyor")', c["tm_bekliyor"]),
         ("Tam metne erişilemeyen", f'COUNTIF({rng("nihai_durum")},"Erişilemedi")', c["erisilemedi"]),
         ("Tam metinde hariç", f'COUNTIF({rng("nihai_durum")},"Hariç – tam metin*")', c["tm_haric"]),
         ("Belirsiz – insan kararı", f'COUNTIF({rng("nihai_durum")},"Belirsiz*")', c["belirsiz"]),
         ("DAHİL EDİLEN" + (" (ÖN SAYI)" if on else ""), f'COUNTIF({rng("nihai_durum")},"Dahil")', c["dahil"]),
         ("Meta-analize uygun (nicel veri yeterli)", f'COUNTIF({rng("nicel_veri")},"Yeterli*")', say("nicel_veri", bw("Yeterli"))),
         ("Kararı kesinleşmemiş kayıt", f'COUNTIF({rng("bekleyen")},"?*")', say("bekleyen", bool)),
         ("Denetim (0 olmalı): taranan − bütün sonuçlar", "B8-SUM(B9:B15)", 0)]
    for i, (a, fo, v) in enumerate(S, 3):
        fm = kal if a.startswith("DAHİL") else n_
        oz.write_string(i, 0, a, fm); formul(oz, i, 1, fo, v, fm)
    r = 3 + len(S) + 1
    for j, h in enumerate(["Veri tabanı", "İndirilen", "Dahil (kaydı tutulan)"]): oz.write_string(r, j, h, bas)
    for v in sorted(ps["vt"]):
        r += 1; oz.write_string(r, 0, v, n_)
        formul(oz, r, 1, f'COUNTIF({rng("veritabani")},A{r + 1})', ps["vt"][v])
        formul(oz, r, 2, f'COUNTIFS({rng("veritabani")},A{r + 1},{rng("nihai_durum")},"Dahil")', sum(1 for x in K_ if x["veritabani"] == v and x["nihai_durum"] == "Dahil"))
    r += 2; oz.write_string(r, 0, "İnsan incelemesi ve uyum", kal)
    if not uyum: r += 1; oz.write_string(r, 0, "İnsan kararı girilmedi", n_)
    for u in uyum:
        r += 1; oz.write_string(r, 0, u["ad"], sar); oz.write_string(r, 3, "Karar: " + kappa_yaz(u["karar"]) + " | Karar + kod: " + kappa_yaz(u["karar_kod"]), sar)
    for u in ps["uyari"] + du.uyarilar: r += 1; oz.write_string(r, 0, "⚠ " + u, uyr)

    # protokol
    pr_.set_column(0, 0, 22); pr_.set_column(1, 1, 60); pr_.set_column(2, 6, 32); r = 0
    for a, b in [("baslik", "Başlık"), ("amac", "Amaç"), ("calisma_turu", "Çalışma türü"), ("raporlama_kilavuzu", "Raporlama kılavuzu"), ("cerceve", "Çerçeve"), ("surum", "Protokol sürümü")]:
        pr_.write_string(r, 0, b, kal); pr_.write_string(r, 1, str(p.get(a, "")), sar); r += 1
    if p.get("calistirma"): pr_.write_string(r, 0, "Model / çalıştırma", kal); pr_.write_string(r, 1, "; ".join(f"{k}: {v}" for k, v in p["calistirma"].items()), sar); r += 1
    pr_.write_string(r, 0, "Mükerrer ayarları", kal); pr_.write_string(r, 1, f"Öncelik: {', '.join(du.ust.get('oncelik', []))}; benzerlik ≥ {du.ust.get('bulanik_esik')}; yıl farkı ≤ {du.ust.get('yil_toleransi')}; {du.ust.get('benzerlik_yontemi', '')}", sar); r += 1
    for a in p.get("arama", []):
        cik = "; ".join(f"{k}: {v}" for k, v in (a.get("arayuzde_cikarilan") or {}).items())
        pr_.write_string(r, 0, f"Arama – {a.get('veritabani', '')}", kal)
        pr_.write_string(r, 1, f"{a.get('dize', '')} | Tarih: {a.get('tarih', '')} | Alan: {a.get('alanlar', '')} | Filtre: {a.get('filtreler', '')}" + (f" | Bulunan: {a['bulunan']}; arayüzde çıkarılan: {cik}" if a.get("bulunan") is not None else ""), sar); r += 1
    for s in p.get("arastirma_sorulari", []):
        pr_.write_string(r, 0, s.get("kod", ""), kal); pr_.write_string(r, 1, f"{s.get('soru', '')} → Ölçütler: {', '.join(s.get('olcutler', []))}", sar); r += 1
    r += 1
    for j, b in enumerate(["Kod", "Bileşen", "Dahil (✓)", "Hariç (✗)", "Belirsiz (?)", "Sınır örneği", "Aşama"]): pr_.write_string(r, j, b, bas)
    for o in p.get("olcutler", []):
        r += 1
        for j, a in enumerate(["kod", "bilesen", "dahil", "haric", "belirsiz", "sinir_ornegi", "asama"]): pr_.write_string(r, j, str(o.get(a, "")), sar)
    r += 2
    for j, b in enumerate(["Sıra", "Hariç kodu ve adı", "Ölçüt", "Otomatik"]): pr_.write_string(r, j, b, bas)
    for k, h in haric_kodlari(p).items():
        r += 1
        for j, v in enumerate([h.get("sira", ""), f"{k} – {h.get('ad', '')}", h.get("olcut", ""), "Evet" if h.get("otomatik") else "Hayır"]): pr_.write_string(r, j, str(v), n_)

    G = {"baslik": 60, "yazarlar": 30, "ozet": 50, "anahtar_sozcukler": 30, "dizin_sozcukleri": 30, "kaynak": 30, "nihai_durum": 28, "dayanak": 40, "bekleyen": 46,
         "olcut_degerlendirme": 60, "gerekce": 45, "kanit": 40, "baslik_1": 60, "baslik_2": 60, "durum": 38, "yontem": 32, "not": 60, "neden": 50, "eski_deger": 30, "yeni_deger": 30}
    sayfa("tum_kayitlar", K, K_, G)
    sayfa("mukerrer", ["kayit_no", "tutulan_kayit", "yontem", "benzerlik", "durum", "vt_1", "vt_2", "yil_1", "yil_2", "tur_1", "tur_2", "doi_1", "doi_2", "baslik_1", "baslik_2"], du.ciftler, G)
    KB = ["kayit_no", "baslik", "yil", "karar", "haric_kodu", "ikincil_kodlar", "olcut_degerlendirme", "gerekce", "kanit", "guven", "protokol_surumu"]
    yz = lambda asama: [{**k, "baslik": du.by[no]["baslik"], "yil": du.by[no]["yil"]} for (no, a), k in sorted(du.yz.items()) if a == asama]
    sayfa("baslik_ozet", KB, yz("baslik_ozet"), G)
    if ps["mod"] != "yok" or yz("tam_metin"): sayfa("tam_metin", KB + ["nicel_veri", "bagimli_kayit"], yz("tam_metin"), G)
    IB = ["kayit_no", "asama", "tur", "kodlayici", "yz_karar", "yz_kod", "yz_guven", "karar", "haric_kodu", "dayanak", "not", "tarih", "kaynak_dosya"]
    ins = []
    for s in du.insan:
        k = du.ilk.get((s["kayit_no"], s["asama"]), {})
        ins.append({**s, "asama": ASAMA_AD[s["asama"]], "tur": TUR_AD[s["tur"]], "yz_karar": k.get("karar", ""), "yz_kod": k.get("haric_kodu", ""), "yz_guven": k.get("guven", "")})
    sayfa("insan_kararlari", IB, ins, G)

    hs = wb.add_worksheet("haric_nedenleri"); kod = haric_kodlari(p)
    for j, (h, w) in enumerate(zip(["Sıra", "Kod", "Ad", "Otomatik", "Başlık–özet", "Tam metin", "Toplam"], [6, 8, 44, 11, 13, 11, 9])): hs.write_string(0, j, h, bas); hs.set_column(j, j, w)
    for i, (k, h) in enumerate(kod.items(), 1):
        v = [ps["oto_h"][k], ps["ba_h"][k], ps["tm_h"][k]]
        hs.write(i, 0, h.get("sira", ""), n_); hs.write_string(i, 1, k, n_); hs.write_string(i, 2, h.get("ad", ""), n_)
        formul(hs, i, 3, f'COUNTIF({rng("nihai_durum")},"Hariç – otomatik ("&B{i + 1}&")")', v[0])
        formul(hs, i, 4, f'COUNTIF({rng("nihai_durum")},"Hariç – başlık/özet ("&B{i + 1}&")")', v[1])
        formul(hs, i, 5, f'COUNTIF({rng("nihai_durum")},"Hariç – tam metin ("&B{i + 1}&")")', v[2])
        formul(hs, i, 6, f"SUM(D{i + 1}:F{i + 1})", sum(v))
    t = len(kod) + 1
    if kod:
        hs.write_string(t, 2, "Toplam", kal)
        for j, col, v in ((3, "D", sum(ps["oto_h"][k] for k in kod)), (4, "E", sum(ps["ba_h"][k] for k in kod)), (5, "F", sum(ps["tm_h"][k] for k in kod)),
                          (6, "G", sum(ps["oto_h"][k] + ps["ba_h"][k] + ps["tm_h"][k] for k in kod))): formul(hs, t, j, f"SUM({col}2:{col}{t})", v, kal)

    pm = wb.add_worksheet("prisma"); pm.set_column(0, 0, 52); pm.set_column(1, 1, 10); pm.set_column(2, 2, 80)
    for j, h in enumerate(["PRISMA 2020 kutusu", "n", "Not"]): pm.write_string(0, j, h, bas)
    r = 0
    def kutu(a, fo, v, nt=""):
        nonlocal r
        r += 1; pm.write_string(r, 0, a, n_); pm.write_string(r, 2, nt, n_)
        formul(pm, r, 1, fo, v) if fo else pm.write_number(r, 1, v, n_)
    if ps["arayuz"]:
        kutu("Veri tabanlarında bulunan kayıtlar", "", c["bulunan"], "; ".join(f"{x['veritabani']}: {x['bulunan']}" for x in ps["arayuz"]) + " (protokolden)")
        kutu("Veri tabanı arayüzünde çıkarılan", "", c["arayuzde_cikarilan"], "; ".join(f"{x['veritabani']} – {k}: {v}" for x in ps["arayuz"] for k, v in x["cikarilan"].items()) + " (protokolden)")
    kutu("İndirilen kayıtlar" if ps["arayuz"] else "Veri tabanlarından bulunan kayıtlar", "ozet!B4", c["indirilen"], "; ".join(f"{k}: {v}" for k, v in sorted(ps["vt"].items())))
    kutu("Taramadan önce çıkarılan – mükerrer", "ozet!B5", c["mukerrer"], f"Kural: {c['mukerrer'] - c['mukerrer_insan']}; insan onaylı: {c['mukerrer_insan']}")
    kutu("Taramadan önce çıkarılan – otomatik/diğer", "ozet!B7", c["otomatik"], "Protokoldeki otomatik meta veri ölçütleri")
    kutu("Taranan kayıtlar", "ozet!B8", c["taranan"])
    kutu("Hariç tutulan kayıtlar (başlık–özet)", "ozet!B9", c["ba_haric"], "Ayrıntı: haric_nedenleri")
    if ps["mod"] == "tam" or c["tm_istenen"]:
        kutu("Tam metni istenen raporlar", "" , c["tm_istenen"])
        kutu("Erişilemeyen raporlar", "ozet!B12", c["erisilemedi"])
        kutu("Uygunluk açısından değerlendirilen raporlar", "", c["tm_degerlendirilen"])
        kutu("Hariç tutulan raporlar (tam metin)", "ozet!B13", c["tm_haric"], "Ayrıntı: haric_nedenleri")
    kutu("Dahil edilen çalışmalar" + (" (ön sayı)" if on else ""), "ozet!B15", c["dahil"])
    if p.get("meta_analiz"): kutu("Meta-analize dahil edilen çalışmalar", "", c["meta_analiz"], "Nicel veri yeterli")

    if uyum:
        ws = wb.add_worksheet("uyum"); ws.set_column(0, 0, 62); ws.set_column(1, 12, 15); r = 0
        for u in uyum:
            ws.write_string(r, 0, u["ad"], kal); ws.write_string(r + 1, 0, u["aciklama"], sar); r += 2
            for a, d in (("Eşleşen / istenen kayıt", f"{u['karsilastirilan']} / {u['istenen']}"), ("Karar (Dahil/Hariç/Belirsiz)", kappa_yaz(u["karar"])),
                         (f"Yalnız kesin karar çiftleri (dışarıda kalan: {u['kesin_disi']})", kappa_yaz(u["kesin"])), ("Karar + hariç kodu (kesin çiftler)", kappa_yaz(u["karar_kod"])),
                         ("Hariç kodu (iki tarafın da hariç tuttuğu kayıtlar)", kappa_yaz(u["ortak_haric_kod"])), ("Mükerrer çıktığı için hesaba girmeyen", ", ".join(u["mukerrer_disi"]) or "0"), ("Karşı kararı eksik kayıtlar", ", ".join(u["eslesmeyen"][:40]) or "0")):
                ws.write_string(r, 0, a, n_); ws.write_string(r, 1, d, n_); r += 1
            m = u["matris"]; ws.write_string(r, 0, "Çapraz tablo (satır: ilk kaynak, sütun: ikinci kaynak)", bas)
            for j, k in enumerate(m["kategoriler"], 1): ws.write_string(r, j, k, bas)
            for k, h in zip(m["kategoriler"], m["hucreler"]):
                r += 1; ws.write_string(r, 0, k, n_)
                for j, v in enumerate(h, 1): ws.write_number(r, j, v, n_)
            r += 2
        sayfa("uyusmazliklar", ["karsilastirma", "kayit_no", "ilk_kaynak", "ikinci_kaynak", "nihai_durum", "dayanak", "baslik"],
              [{"karsilastirma": u["ad"], "kayit_no": x["kayit_no"], "ilk_kaynak": x["a"], "ikinci_kaynak": x["b"], "nihai_durum": du.by[x["kayit_no"]]["nihai_durum"],
                "dayanak": du.by[x["kayit_no"]]["dayanak"], "baslik": du.by[x["kayit_no"]]["baslik"]} for u in uyum for x in u["uyusmazlik"]], {**G, "karsilastirma": 60})
    sayfa("dogrulama", ["kayit_no", "baslik", "nihai_durum", "dogrulama"], [r_ for r_ in K_ if r_.get("dogrulama")], {**G, "dogrulama": 60})
    sayfa("degisiklik_kaydi", ["tarih", "kayit_no", "alan", "eski_deger", "yeni_deger", "neden", "kim"], du.degisiklikler(), G)
    sayfa("ice_aktarma", ["dosya", "bicim", "veritabani", "kayit", "basliksiz", "ozetsiz", "tarih", "sha256"], du.ust.get("dosyalar", []), {"dosya": 40, "sha256": 68})
    wb.close()

# ------------------------------------------------------------ HTML
def kisalt(s, n): return s if len(s) <= n else s[:n - 1].rstrip(' /–-') + '…'
TUR_AD = {"acik": "açık inceleme", "denetim": "rastgele denetim", "kor": "kör kodlama", "uzlasma": "uzlaşma"}
def e(s): return html.escape(str(s if s is not None else ""))

def prisma_svg(ps, protokol, hk_ad, on):
    c, vt, ba_h, tm_h, oto_h = ps["c"], ps["vt"], ps["ba_h"], ps["tm_h"], ps["oto_h"]
    tm_var = ps["mod"] == "tam" or c["tm_istenen"] > 0
    W = 920; L = 40; BW = 380; RX = 500; RW = 380
    parca = []; y = 20

    def kutu(x, y, w, satirlar, sinif="kutu"):
        h = 22 + 18 * len(satirlar)
        parca.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" class="{sinif}"/>')
        for i, s in enumerate(satirlar):
            kalin = ' font-weight="600"' if i == 0 else ""
            parca.append(f'<text x="{x+14}" y="{y+24+18*i}" class="t"{kalin}>{e(s)}</text>')
        return h

    def ok_asagi(x, y1, y2): parca.append(f'<line x1="{x}" y1="{y1}" x2="{x}" y2="{y2-4}" class="ok" marker-end="url(#uc)"/>')
    def ok_saga(y): parca.append(f'<line x1="{L+BW}" y1="{y}" x2="{RX-4}" y2="{y}" class="ok" marker-end="url(#uc)"/>')
    def neden_satirlari(cn):
        return [f"  {k} – {kisalt(hk_ad.get(k, ''), 40)}: {v}" for k, v in sorted(cn.items(), key=lambda x: -x[1])]

    bolum = []; cx = L + BW / 2

    def satir(sol, sag):
        nonlocal y
        h1 = kutu(L, y, BW, sol); h2 = kutu(RX, y, RW, sag, "kutu yan"); ok_saga(y + h1 / 2)
        alt = y + h1; yb = max(h1, h2); y += yb + 40; ok_asagi(cx, alt, y)
        return yb

    # Tanımlama
    y0 = y
    if ps["arayuz"]:
        satir([f"Bulunan kayıtlar (n = {c['bulunan']})"] + [f"  {x['veritabani']}: {x['bulunan']}" for x in ps["arayuz"]],
              [f"Veri tabanı arayüzünde çıkarılan (n = {c['arayuzde_cikarilan']})"] +
              [f"  {x['veritabani']} – {k}: {v}" for x in ps["arayuz"] for k, v in x["cikarilan"].items()])
    muk = f"  Mükerrer kayıtlar: {c['mukerrer']}" + (f" (insan onaylı: {c['mukerrer_insan']})" if c["mukerrer_insan"] else "")
    satir([f"{'İndirilen' if ps['arayuz'] else 'Bulunan'} kayıtlar (n = {c['indirilen']})"] + [f"  {k}: {v}" for k, v in sorted(vt.items())],
          [f"Taramadan önce çıkarılan (n = {c['mukerrer'] + c['otomatik']})", muk, f"  Otomatik/diğer nedenler: {c['otomatik']}"] + neden_satirlari(oto_h))
    bolum.append(("Tanımlama", y0, y - 40 - y0))
    # Tarama
    y0 = y
    satir([f"Taranan kayıtlar (n = {c['taranan']})"] + ([f"  Tarama bekleyen: {c['tarama_bekliyor']}"] if c['tarama_bekliyor'] else []),
          [f"Hariç tutulan kayıtlar (n = {c['ba_haric']})"] + neden_satirlari(ba_h))
    if tm_var:
        satir([f"Tam metni istenen raporlar (n = {c['tm_istenen']})"], [f"Erişilemeyen raporlar (n = {c['erisilemedi']})"])
        satir([f"Uygunluğu değerlendirilen raporlar (n = {c['tm_degerlendirilen']})"] +
              ([f"  Tam metin bekleyen: {c['tm_bekliyor']}"] if c['tm_bekliyor'] else []),
              [f"Hariç tutulan raporlar (n = {c['tm_haric']})"] + neden_satirlari(tm_h))
    bolum.append(("Tarama", y0, y - 40 - y0))
    # Dahil
    y0 = y
    dl = [f"Dahil edilen çalışmalar (n = {c['dahil']})" + (" – ÖN SAYI" if on else "")]
    if c["belirsiz"]: dl.append(f"  Belirsiz (dahil sayısına girmez): {c['belirsiz']}")
    if on: dl.append(f"  Kararı kesinleşmemiş kayıt (tüm akışta): {c['bekleyen']}")
    if protokol.get("meta_analiz"): dl.append(f"  Meta-analize dahil (nicel veri yeterli): {c['meta_analiz']}")
    h1 = kutu(L, y, BW, dl, "kutu dahil"); bolum.append(("Dahil", y0, h1)); y += h1 + 20
    ser = []
    for ad, yy, hh in bolum:
        ser.append(f'<rect x="4" y="{yy}" width="26" height="{hh}" rx="6" class="serit"/>'
                   f'<text transform="translate(21,{yy + hh/2}) rotate(-90)" text-anchor="middle" class="st">{ad}</text>')
    return (f'<svg viewBox="0 0 {W} {y}" role="img" aria-label="PRISMA 2020 akış şeması" xmlns="http://www.w3.org/2000/svg">'
            '<defs><marker id="uc" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto">'
            '<path d="M0,0 L10,5 L0,10 z" class="ucb"/></marker></defs>' + "".join(ser) + "".join(parca) + "</svg>")

def cubuk_svg(veri, hk_ad):
    if not veri: return '<p class="soluk">Hariç tutulan kayıt yok.</p>'
    ogeler = sorted(veri.items(), key=lambda x: -x[1]); m = max(v for _, v in ogeler)
    W = 760; sat = 30; h = sat * len(ogeler) + 10; p = []
    for i, (k, v) in enumerate(ogeler):
        w = max(2, (W - 330) * v / m); y = 5 + i * sat
        p.append(f'<text x="0" y="{y+19}" class="t">{e(k)} – {e(kisalt(hk_ad.get(k, ""), 36))}</text>'
                 f'<rect x="290" y="{y+4}" width="{w:.1f}" height="20" rx="4" class="bar"/>'
                 f'<text x="{296+w:.1f}" y="{y+19}" class="t">{v}</text>')
    return f'<svg viewBox="0 0 {W} {h}" xmlns="http://www.w3.org/2000/svg">{"".join(p)}</svg>'

def html_yaz(yol, du, ps, uyum, on):
    protokol, kayitlar, ciftler = du.protokol, du.kayitlar, du.ciftler
    c, ba_h, tm_h, oto_h, uyarilar = ps["c"], ps["ba_h"], ps["tm_h"], ps["oto_h"], ps["uyari"] + du.uyarilar
    hk_ad = {h["kod"]: h.get("ad", "") for h in protokol.get("haric_kodlari", [])}
    tum_h = Counter(); tum_h.update(oto_h); tum_h.update(ba_h); tum_h.update(tm_h)
    kartlar = [("Bulunan", c["bulunan"]), ("Mükerrer", c["mukerrer"]), ("Taranan", c["taranan"]),
               ("Hariç (toplam)", c["otomatik"] + c["ba_haric"] + c["tm_haric"]), ("Dahil (ön sayı)" if on else "Dahil", c["dahil"]),
               ("Kesinleşmemiş kayıt", c["bekleyen"])]
    olc = "".join(f"<tr><td><b>{e(o.get('kod'))}</b></td><td>{e(o.get('bilesen'))}</td><td>{e(o.get('dahil'))}</td>"
                  f"<td>{e(o.get('haric'))}</td><td>{e(o.get('belirsiz'))}</td><td>{e(o.get('sinir_ornegi'))}</td><td>{e(o.get('asama'))}</td></tr>"
                  for o in protokol.get("olcutler", []))
    hkt = "".join(f"<tr><td>{e(h.get('sira'))}</td><td><b>{e(h['kod'])}</b></td><td>{e(h.get('ad'))}</td><td>{e(h.get('olcut'))}</td>"
                  f"<td>{'Evet' if h.get('otomatik') else 'Hayır'}</td></tr>"
                  for h in sorted(protokol.get("haric_kodlari", []), key=lambda x: x.get("sira", 99)))
    aso = "".join(f"<li><b>{e(s.get('kod'))}</b> {e(s.get('soru'))} <span class='soluk'>→ {e(', '.join(s.get('olcutler', [])))}</span></li>"
                  for s in protokol.get("arastirma_sorulari", []))
    ara = "".join(f"<tr><td>{e(a.get('veritabani'))}</td><td><code>{e(a.get('dize'))}</code></td><td>{e(a.get('tarih'))}</td><td>{e(a.get('filtreler'))}</td></tr>"
                  for a in protokol.get("arama", []))
    kb = "".join(f"<tr><td>{e(b.get('blok'))}</td><td>{e(b.get('terimler'))}</td><td>{e(b.get('bilesen'))}</td><td>{e(b.get('gurultu'))}</td></tr>"
                 for b in protokol.get("kavram_bloklari", []))
    mk = protokol.get("mukerrer", {})
    ut = "".join(f"<tr><td><b>{e(x['ad'])}</b><div class='ayr'>{e(x['aciklama'])}</div></td><td>{e(x['karsilastirilan'])}/{e(x['istenen'])}</td><td>{e(kappa_yaz(x['karar']))}</td>"
                 f"<td>{e(kappa_yaz(x['kesin']))}<div class='ayr'>dışarıda kalan: {x['kesin_disi']}</div></td><td>{e(kappa_yaz(x['karar_kod']))}</td></tr>" for x in uyum)
    ut = ("<table><tr><th>Karşılaştırma</th><th>Eşleşen / istenen</th><th>Karar (Dahil/Hariç/Belirsiz)</th><th>Yalnız kesin karar çiftleri</th><th>Karar + hariç kodu</th></tr>" + ut + "</table>") if uyum else "<p class='soluk'>İnsan kararı girilmedi.</p>"
    onay = "".join(f"<p>Toplu onay: {len(o['kararlar'])} ön karar, {e(o['onaylayan'])}, {e(o['tarih'])}. {e(o['kapsam'])}</p>" for o in du.onaylar)
    veri = [{k: r.get(k, "") for k in ["kayit_no", "veritabani", "baslik", "yazarlar", "yil", "kaynak", "doi", "mukerrer_durum",
                                        "tutulan_kayit", "ba_karar", "ba_kod", "tm_karar", "tm_kod", "nihai_durum", "dayanak", "bekleyen"]} for r in kayitlar]
    for v in veri:
        for on_ek, asama in (("yb", "baslik_ozet"), ("yt", "tam_metin")):
            k = du.yz.get((v["kayit_no"], asama), {})
            if k: v[on_ek] = {a: k.get(a, "") for a in ("karar", "haric_kodu", "olcut_degerlendirme", "gerekce", "kanit", "guven")}
        ins = [f"{TUR_AD[s['tur']]} – {s['kodlayici']}: {s['karar']} {s['haric_kodu']} {s['not']}".strip() for a in ("baslik_ozet", "tam_metin") for s in du._ins.get((v["kayit_no"], a), [])]
        if ins: v["ins"] = ins
    uyarilar = ([f"ÖN RAPOR: Kararı kesinleşmemiş {c['bekleyen']} kayıt var. Sayılar yapay zekâ ön kararlarını içerir ve nihai olarak raporlanamaz."] if on else []) + uyarilar
    uyari_html = "".join(f'<div class="uyari">⚠ {e(x)}</div>' for x in uyarilar)
    sayfa = f"""<!DOCTYPE html><html lang="tr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{e(protokol.get('baslik','Eleme raporu'))} – {'Ön' if on else 'Nihai'} Eleme Raporu</title>
<style>
:root{{--bg:#f7f8fa;--yuzey:#fff;--metin:#1c2430;--soluk:#5b6675;--cizgi:#d9dee5;--vurgu:#1f4e79;--vurgu2:#e8f0f8;
--dahil:#1b7f4b;--dahil-bg:#e6f4ec;--haric:#b3261e;--haric-bg:#fbe9e7;--bel:#8a5a00;--bel-bg:#fff4dc;--kutu:#ffffff;--yan:#f1f3f6;color-scheme:light;
box-sizing:border-box;padding-top:env(safe-area-inset-top,0px);padding-bottom:env(safe-area-inset-bottom,0px)}}
@media (prefers-color-scheme:dark){{:root:not([data-theme="light"]){{--bg:#12161c;--yuzey:#1a2029;--metin:#e6e9ee;--soluk:#9aa5b3;--cizgi:#2e3744;
--vurgu:#7fb2e5;--vurgu2:#1f2b3a;--dahil:#5fd39a;--dahil-bg:#16302a;--haric:#ff8a80;--haric-bg:#3a1d1b;--bel:#f0c060;--bel-bg:#352a12;--kutu:#1f2631;--yan:#232b37;color-scheme:dark}}}}
:root[data-theme="dark"]{{--bg:#12161c;--yuzey:#1a2029;--metin:#e6e9ee;--soluk:#9aa5b3;--cizgi:#2e3744;--vurgu:#7fb2e5;--vurgu2:#1f2b3a;
--dahil:#5fd39a;--dahil-bg:#16302a;--haric:#ff8a80;--haric-bg:#3a1d1b;--bel:#f0c060;--bel-bg:#352a12;--kutu:#1f2631;--yan:#232b37;color-scheme:dark}}
*{{box-sizing:border-box}} body{{margin:0;background:var(--bg);color:var(--metin);font:15px/1.55 system-ui,-apple-system,"Segoe UI",Roboto,Arial,sans-serif}}
main{{max-width:1180px;margin:0 auto;padding:24px 18px 60px}} h1{{font-size:1.5rem;margin:.2rem 0 .3rem}} h2{{font-size:1.15rem;margin:2rem 0 .8rem;color:var(--vurgu)}}
.soluk{{color:var(--soluk)}} .kart-izgara{{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin:18px 0}}
.kart{{background:var(--yuzey);border:1px solid var(--cizgi);border-radius:12px;padding:14px}} .kart b{{display:block;font-size:1.7rem}}
.panel{{background:var(--yuzey);border:1px solid var(--cizgi);border-radius:12px;padding:16px;overflow-x:auto}}
table{{border-collapse:collapse;width:100%;font-size:.88rem}} th,td{{border-bottom:1px solid var(--cizgi);padding:7px 8px;text-align:left;vertical-align:top}}
th{{background:var(--vurgu2);position:sticky;top:0}} code{{font-size:.82rem;word-break:break-word}}
svg{{max-width:100%;height:auto}} svg .kutu{{fill:var(--kutu);stroke:var(--vurgu);stroke-width:1.4}} svg .yan{{fill:var(--yan)}}
svg .dahil{{fill:var(--dahil-bg);stroke:var(--dahil)}} svg .t{{fill:var(--metin);font-size:13px;font-family:inherit}}
svg .ok{{stroke:var(--soluk);stroke-width:1.6}} svg .ucb{{fill:var(--soluk)}} svg .serit{{fill:var(--vurgu)}} svg .st{{fill:var(--yuzey);font-size:12px;font-weight:600}}
svg .bar{{fill:var(--vurgu)}} .uyari{{background:var(--bel-bg);color:var(--bel);padding:8px 12px;border-radius:8px;margin:6px 0}}
.filtre{{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:10px}} input,select,button{{font:inherit;padding:7px 10px;border-radius:8px;border:1px solid var(--cizgi);background:var(--yuzey);color:var(--metin)}}
.rozet{{display:inline-block;padding:1px 8px;border-radius:99px;font-size:.78rem;white-space:nowrap}}
.r-Dahil{{background:var(--dahil-bg);color:var(--dahil)}} .r-Hariç{{background:var(--haric-bg);color:var(--haric)}} .r-Belirsiz,.r-Erişilemedi{{background:var(--bel-bg);color:var(--bel)}}
.r-Mükerrer{{background:var(--yan);color:var(--soluk)}} details summary{{cursor:pointer;color:var(--vurgu)}} .ayr{{font-size:.82rem;color:var(--soluk);margin-top:4px}}
.sayfa{{display:flex;gap:8px;align-items:center;margin-top:10px}} ul{{padding-left:1.2rem}}
</style></head><body><main>
<p class="soluk">{e(protokol.get('calisma_turu',''))} · {e(protokol.get('raporlama_kilavuzu',''))} · Çerçeve: {e(protokol.get('cerceve',''))} · Protokol sürümü {e(protokol.get('surum',''))} · {date.today().isoformat()}</p>
<h1>{e(protokol.get('baslik',''))}</h1><p>{e(protokol.get('amac',''))}</p>
<div class="kart-izgara">{''.join(f'<div class="kart"><span class="soluk">{e(a)}</span><b>{v}</b></div>' for a, v in kartlar)}</div>
{uyari_html}
<h2>PRISMA 2020 akış şeması</h2><div class="panel">{prisma_svg(ps, protokol, hk_ad, on)}</div>
<h2>Eleme stratejisi</h2><div class="panel">
<h3>Araştırma soruları ve bağlı ölçütler</h3><ul>{aso}</ul>
<h3>Arama</h3><table><tr><th>Veri tabanı</th><th>Arama dizesi</th><th>Tarih</th><th>Filtreler</th></tr>{ara}</table>
{'<h3>Kavram blokları</h3><table><tr><th>Blok</th><th>Terimler</th><th>Bileşen</th><th>Beklenen gürültü</th></tr>' + kb + '</table>' if kb else ''}
<h3>Dahil etme / hariç tutma ölçütleri</h3><table><tr><th>Kod</th><th>Bileşen</th><th>Dahil (✓)</th><th>Hariç (✗)</th><th>Belirsiz (?)</th><th>Sınır örneği</th><th>Aşama</th></tr>{olc}</table>
<h3>Hariç nedeni hiyerarşisi</h3><p class="soluk">Bir kayıt birden çok ölçütü karşılamıyorsa birincil neden, bu sıradaki ilk karşılanmayan ölçüttür.</p>
<table><tr><th>Sıra</th><th>Kod</th><th>Ad</th><th>Ölçüt</th><th>Otomatik</th></tr>{hkt}</table>
<h3>Mükerrer kuralları</h3><p>Geçiş 1: normalleştirilmiş DOI · Geçiş 2: normalleştirilmiş başlık + yıl · Geçiş 3: başlık benzerliği ≥ {e(mk.get('bulanik_esik', 0.93))}, yıl farkı ≤ {e(mk.get('yil_toleransi', 1))}, aynı ilk yazar → olası mükerrer (insan kararı). Çelişen DOI, belge türü, ilk yazar ya da eksik yıl varsa otomatik birleştirme yapılmaz. Veri tabanı önceliği: {e(', '.join(du.ust.get('oncelik', [])))}. {e(mk.get('surum_kurali',''))}</p>
</div>
<h2>Hariç tutma nedenleri</h2><div class="panel">{cubuk_svg(tum_h, hk_ad)}</div>
<h2>İnsan incelemesi ve uyum</h2><div class="panel">{onay}{ut}</div>
<h2>Kayıtlar ve kararlar</h2><div class="panel">
<div class="filtre"><input id="ara" type="search" placeholder="Başlık, yazar, kayıt no, gerekçe…" style="flex:1;min-width:220px">
<select id="fd"><option value="">Tüm durumlar</option></select><select id="fv"><option value="">Tüm veri tabanları</option></select>
<select id="fg"><option value="">Tümü</option><option value="1">Yalnızca kesinleşmemiş</option></select></div>
<div style="overflow-x:auto"><table><thead><tr><th>Kayıt</th><th>Başlık / ayrıntı</th><th>Yıl</th><th>VT</th><th>B-Ö</th><th>TM</th><th>Nihai durum</th></tr></thead><tbody id="tb"></tbody></table></div>
<div class="sayfa"><button id="geri">‹</button><span id="bilgi"></span><button id="ileri">›</button></div></div>
<h2>Mükerrer eşleşmeleri</h2><div class="panel"><table><tr><th>Kayıt</th><th>Tutulan</th><th>Yöntem</th><th>Benzerlik</th><th>Durum</th><th>Başlık (tutulan / ayıklanan)</th></tr>
{''.join(f"<tr><td>{e(x['kayit_no'])}</td><td>{e(x['tutulan_kayit'])}</td><td>{e(x['yontem'])}</td><td>{e(x['benzerlik'])}</td><td>{e(x['durum'])}</td><td>{e(x['baslik_1'])}<div class='ayr'>{e(x['baslik_2'])}</div></td></tr>" for x in ciftler[:2000])}
</table></div>
<p class="soluk" style="margin-top:2rem">{'Bu rapordaki yapay zekâ kararları ön kodlamadır; kesinleşmemiş kayıtlar insan uzman tarafından incelenmelidir.' if on else 'Her nihai kararın dayanağı kayıt ayrıntısında yazılıdır.'} include-exclude {SURUM}</p>
</main>
<script>
const V={json.dumps(veri, ensure_ascii=False).replace('</', '<' + chr(92) + '/')};
const $=id=>document.getElementById(id);let s=0;const B=100;
const esc=t=>String(t??"").replace(/[&<>"]/g,c=>({{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}})[c]);
const roz=k=>k?`<span class="rozet r-${{esc(k.split(" ")[0])}}">${{esc(k)}}</span>`:"";
[...new Set(V.map(r=>r.nihai_durum))].sort().forEach(d=>$("fd").insertAdjacentHTML("beforeend",`<option>${{esc(d)}}</option>`));
[...new Set(V.map(r=>r.veritabani))].sort().forEach(d=>$("fv").insertAdjacentHTML("beforeend",`<option>${{esc(d)}}</option>`));
const oz=k=>esc(k.karar+" "+k.haric_kodu)+" (güven: "+esc(k.guven)+")<br>"+esc(k.olcut_degerlendirme)+"<br>"+esc(k.gerekce)+(k.kanit?" <i>Kanıt: "+esc(k.kanit)+"</i>":"")+"<br>";
function liste(){{const q=$("ara").value.toLowerCase(),d=$("fd").value,v=$("fv").value,g=$("fg").value;
return V.filter(r=>(!d||r.nihai_durum===d)&&(!v||r.veritabani===v)&&(!g||r.bekleyen)&&(!q||JSON.stringify(r).toLowerCase().includes(q)));}}
function ciz(){{const L=liste();s=Math.min(s,Math.max(0,Math.floor((L.length-1)/B)));const P=L.slice(s*B,s*B+B);
$("tb").innerHTML=P.map(r=>`<tr><td>${{esc(r.kayit_no)}}</td><td>${{esc(r.baslik)}}<div class="ayr">${{esc((r.yazarlar||"").split(";").slice(0,3).join(";"))}} · ${{esc(r.kaynak)}}${{r.doi?" · "+esc(r.doi):""}}</div>
<details><summary>Gerekçe</summary><div class="ayr">${{r.mukerrer_durum!=="Özgün"?"Mükerrer durumu: "+esc(r.mukerrer_durum)+" ("+esc(r.tutulan_kayit)+")<br>":""}}
${{r.yb?"<b>YZ ön kararı (B-Ö):</b> "+oz(r.yb):""}}${{r.yt?"<b>YZ ön kararı (TM):</b> "+oz(r.yt):""}}${{(r.ins||[]).map(x=>"<b>İnsan:</b> "+esc(x)+"<br>").join("")}}
${{r.dayanak?"<b>Dayanak:</b> "+esc(r.dayanak)+"<br>":""}}${{r.bekleyen?"<b>Bekleyen:</b> "+esc(r.bekleyen):""}}</div></details></td>
<td>${{esc(r.yil)}}</td><td>${{esc(r.veritabani)}}</td><td>${{roz(r.ba_karar)}} ${{esc(r.ba_kod)}}</td><td>${{roz(r.tm_karar)}} ${{esc(r.tm_kod)}}</td><td>${{roz(r.nihai_durum)}}</td></tr>`).join("");
$("bilgi").textContent=`${{L.length}} kayıt · sayfa ${{L.length?s+1:0}}/${{Math.ceil(L.length/B)}}`;}}
["ara","fd","fv","fg"].forEach(i=>$(i).addEventListener("input",()=>{{s=0;ciz();}}));
$("geri").onclick=()=>{{if(s>0){{s--;ciz();}}}};$("ileri").onclick=()=>{{s++;ciz();}};ciz();
</script></body></html>"""
    open(yol, "w", encoding="utf-8").write(sayfa)

# ------------------------------------------------------------ ana
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--calisma-dizini", required=True); ap.add_argument("--protokol", required=True)
    ap.add_argument("--kararlar", help="varsayılan: <calisma-dizini>/kararlar.jsonl")
    ap.add_argument("--onek", default="eleme"); ap.add_argument("--cikti", default="ciktilar")
    ap.add_argument("--mod", choices=["on", "nihai"], default="on")
    a = ap.parse_args()
    du = Durum(a.calisma_dizini, protokol_oku(a.protokol), a.kararlar)
    bek = du.bekleyenler()
    if a.mod == "nihai" and bek:
        print(json.dumps({"hata": "Nihai rapor üretilmedi: kararı kesinleşmemiş kayıt var.", "bekleyen": len(bek),
                          "kayitlar": [{"kayit_no": r["kayit_no"], "neden": r["bekleyen"]} for r in bek[:100]]}, ensure_ascii=False, indent=1))
        sys.exit(3)
    on, ps, uyum = a.mod == "on", du.prisma(), du.uyum()
    os.makedirs(a.cikti, exist_ok=True)
    ek = "on_eleme" if on else "eleme"
    xp, hp = os.path.join(a.cikti, f"{a.onek}_{ek}.xlsx"), os.path.join(a.cikti, f"{a.onek}_{ek}_raporu.html")
    xlsx_yaz(xp, du, ps, uyum, on); html_yaz(hp, du, ps, uyum, on)
    json_yaz(os.path.join(a.calisma_dizini, "uyum.json"), uyum)
    print(json.dumps({"mod": a.mod, "xlsx": xp, "html": hp, "sayilar": {k: v for k, v in ps["c"].items() if v}, "veritabani": dict(ps["vt"]),
                      "haric_otomatik": dict(ps["oto_h"]), "haric_baslik_ozet": dict(ps["ba_h"]), "haric_tam_metin": dict(ps["tm_h"]),
                      "bekleyen": len(bek), "uyum": [{"ad": u["ad"], "karar": kappa_yaz(u["karar"]), "karar_kod": kappa_yaz(u["karar_kod"])} for u in uyum],
                      "uyarilar": ps["uyari"] + du.uyarilar}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
