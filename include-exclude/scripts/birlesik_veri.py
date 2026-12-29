#!/usr/bin/env python3
"""birlesik_veri.py - Aşama 9: nihai analiz dosyası (birleşik veri şeması, 52 sütun) ve alan sözlüğü.

Kullanım:
  python birlesik_veri.py --calisma-dizini DIR --protokol protokol.json --onek proje --cikti ciktilar
                          [--sablon kullanici_sablonu.csv]

Yalnız kesinleşmiş Dahil kayıtlar yazılır. Bekleyen tek bir kayıt varsa dosya üretilmez (çıkış kodu 3).
Çıktılar: <onek>_birlesik_veri.csv (UTF-8 BOM, virgül) ve <onek>_birlesik_veri_alan_sozlugu.xlsx.
"""
import argparse, csv, json, os, re, sys
from collections import Counter
from datetime import date
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ortak import D_HAM, Durum, dur, jsonl_oku, protokol_oku, temiz, vt_esit, vt_kisa
from kayit_yukle import baslik_norm, doi_norm, dosya_oku, telif_ayikla, vt_sira, yil_al

# sütun: (WoS etiketi, WoS Excel sütunu, Scopus CSV sütunu, ortak alan, kural)
S = [
 ("record_id", "", "", "", "", "Elemedeki kalıcı kayıt numarası (R0001…)"),
 ("source_db", "", "", "", "", "Çalışmanın bulunduğu veri tabanları (mükerrer grubundan)"),
 ("scopus_eid", "", "", "EID", "", "Scopus kaydı varsa"),
 ("wos_ut", "UT", "UT (Unique WOS ID)", "", "", "WoS kaydı varsa"),
 ("doi", "DI", "DOI", "DOI", "doi", "Küçük harf; https://doi.org/ öneki yok"),
 ("pubmed_id", "PM", "Pubmed Id", "PubMed ID", "", ""),
 ("title", "TI", "Article Title", "Title", "baslik", ""),
 ("authors", "AU", "Authors", "Authors", "yazarlar", "'Soyad, BH' biçimi (BH = noktasız baş harfler); Scopus 'Soyad B.' biçimi dönüştürülür. Scopus'ta ikinci baş harf eksik olabilir; yazar analizinde authors_full tercih edilir"),
 ("authors_full", "AF", "Author Full Names", "Author full names", "", "'Soyad, Ad'; Scopus kimlik numaraları ayıklanır"),
 ("author_ids_scopus", "", "", "Author(s) ID", "", ""),
 ("researcher_id_wos", "RI", "Researcher Ids", "", "", ""),
 ("orcid_wos", "OI", "ORCIDs", "", "", ""),
 ("year", "PY", "Publication Year", "Year", "yil", "Kaynaklar farklıysa öncelikli veri tabanı; fark merge_note'ta"),
 ("pub_date", "PD", "Publication Date", "", "", "Yalnız WoS"),
 ("source", "SO", "Source Title", "Source title", "kaynak", "Büyük harf (kaynaklar arası tutarlılık için)"),
 ("source_abbrev", "J9", "Journal Abbreviation", "Abbreviated Source Title", "", "Scopus kısaltması noktasız büyük harfe çevrilir"),
 ("volume", "VL", "Volume", "Volume", "cilt", ""),
 ("issue", "IS", "Issue", "Issue", "sayi", ""),
 ("page_start", "BP", "Start Page", "Page start", "", ""),
 ("page_end", "EP", "End Page", "Page end", "", ""),
 ("article_number", "AR", "Article Number", "Art. No.", "", ""),
 ("issn", "SN", "ISSN", "ISSN", "", "0000-0000 biçimi"),
 ("eissn", "EI", "eISSN", "", "", "0000-0000 biçimi"),
 ("isbn", "BN", "ISBN", "ISBN", "", ""),
 ("publisher", "PU", "Publisher", "Publisher", "", ""),
 ("doc_type", "DT", "Document Type", "Document Type", "belge_turu", "Uyumlaştırılır (Article, Review, Conference Paper…); fark merge_note'ta"),
 ("language", "LA", "Language", "Language of Original Document", "dil", ""),
 ("stage", "", "", "Publication Stage", "", "Scopus aşaması; yalnız WoS kaydında belge türünden Early Access ya da Final"),
 ("early_access_date", "EA", "Early Access Date", "", "", ""),
 ("open_access", "OA", "Open Access Designations", "Open Access", "", "İki kaynağın terimleri farklıdır"),
 ("abstract", "AB", "Abstract", "Abstract", "ozet", "Yayıncı telif ifadesi ayıklanır; özet yoksa boş"),
 ("author_keywords", "DE", "Author Keywords", "Author Keywords", "anahtar_sozcukler", ""),
 ("index_keywords_scopus", "", "", "Index Keywords", "", "Veri tabanının otomatik terimlerini içerir"),
 ("keywords_plus_wos", "ID", "Keywords Plus", "", "", ""),
 ("wos_categories", "WC", "WoS Categories", "", "", ""),
 ("research_areas", "SC", "Research Areas", "", "", ""),
 ("affiliations", "C1", "Addresses", "Affiliations", "", "WoS adreslerinden yazar köşeli ayraçları çıkarılır. Ülke adları kaynaklar arasında farklıdır (Peoples R China / China); analizden önce uyumlaştırılır"),
 ("authors_with_affiliations", "C1", "Addresses", "Authors with affiliations", "", "WoS '[Yazarlar] Adres'; Scopus 'Yazar, Adres'"),
 ("organizations_wos", "C3", "Affiliations", "", "", "WoS kurum adı standardizasyonu"),
 ("corresponding", "RP", "Reprint Addresses", "Correspondence Address", "", ""),
 ("cited_by_scopus", "", "", "Cited by", "", "Dışa aktarım tarihindeki değer; WoS sayısıyla toplanmaz"),
 ("cited_by_wos_core", "TC", "Times Cited, WoS Core", "", "", ""),
 ("cited_by_wos_all", "Z9", "Times Cited, All Databases", "", "", ""),
 ("references_scopus", "", "", "References", "", "Biçim farkı nedeniyle ayrı sütun"),
 ("references_wos", "CR", "Cited References", "", "", "WoS 'Full Record and Cited References' gerektirir; Excel dışa aktarımında boş olabilir"),
 ("ref_count", "NR", "Cited Reference Count", "", "", "WoS NR; yoksa Scopus kaynakçasında yılla biten öğe sayısı (yaklaşık)"),
 ("funding_details", "FU", "Funding Orgs", "Funding Details", "", ""),
 ("funding_text", "FX", "Funding Text", "Funding Texts", "", ""),
 ("merge_note", "", "", "", "", "Birleştirme izi: kaynak durumu, ayıklanan kayıtlar, tamamlanan alanlar, farklar"),
 ("inclusion_decision", "", "", "", "", "Tüm satırlarda Dahil"),
 ("exclusion_reason", "", "", "", "", "Boş"),
 ("screening_note", "", "", "", "", "Nihai kararın dayanağı ve ön karar güveni"),
]
SUTUNLAR = [s[0] for s in S]
ESDEGER = {"Journal Abbreviation": ["J9 Abbreviation"], "Funding Orgs": ["Funding Name Preferred"], "UT (Unique WOS ID)": ["UT (Unique ID)"]}


def ham_al(h, *adlar):
    a = h.get("alanlar", {})
    for ad in adlar:
        for x in [ad] + ESDEGER.get(ad, []):
            v = a.get(x) if x else None
            if v:
                return temiz("; ".join(temiz(i) for i in v)) if isinstance(v, list) and len(v) > 1 else temiz(v[0] if isinstance(v, list) else v)
    return ""


BAS_HARF = re.compile(r"(?:[^\W\d_]{1,2}[.\- ]*)+")
AD_SONU = re.compile(r"^(.*?)\s+((?:[^\W\d_]{1,2}\.[\- ]?)+)$")


def yazar_bicim(s):
    """'Test A.B.' ve 'Test, A.-B.' → 'Test, AB'; açık adlar değişmez."""
    c, sade = [], lambda x: re.sub(r"[.\- ]", "", x)
    for y in (x.strip() for x in s.split(";")):
        if not y:
            continue
        if "," in y:
            soyad, ad = (x.strip() for x in y.split(",", 1))
            kisa = BAS_HARF.fullmatch(ad) and ("." in ad or ad.isupper())
            c.append(f"{soyad}, {sade(ad) if kisa else ad}")
        else:
            m = AD_SONU.match(y)
            c.append(f"{m.group(1)}, {sade(m.group(2))}" if m else y)
    return "; ".join(c)


def issn_bicim(s):
    c = []
    for x in re.split(r"[;,]\s*", s):
        t = re.sub(r"[^0-9Xx]", "", x).upper()
        if len(t) == 8:
            c.append(f"{t[:4]}-{t[4:]}")
        elif x.strip():
            c.append(x.strip())
    return "; ".join(dict.fromkeys(c))


def tur_bicim(t):
    d = (t or "").lower()
    if not d.strip(): return ""
    if "retract" in d: return "Retracted"
    if any(x in d for x in ("erratum", "correction", "corrigendum")): return "Erratum"
    if "conference review" in d: return "Conference Review"
    if "review" in d: return "Review"
    if re.search(r"\barticle\b", d): return "Article"
    if any(x in d for x in ("conference", "proceeding", "inproceedings")): return "Conference Paper"
    if "chapter" in d or d.strip() in ("incollection", "inbook"): return "Book Chapter"
    if "book" in d: return "Book"
    return temiz(t.split(";")[0])


def deger(sutun, r, h):
    """Bir ham kaydın verilen sütundaki, biçimlendirilmiş değeri."""
    _, tag, wx, sc, ortak_alan, _ = next(s for s in S if s[0] == sutun)
    wos, sco = vt_esit(r["veritabani"], "WoS"), vt_esit(r["veritabani"], "Scopus")
    ilk = r.get("ilk_degerler", {})
    if wos: v = ham_al(h, tag, wx) if tag or wx else ""
    elif sco: v = ham_al(h, sc) if sc else ""
    else: v = ""
    if not v and ortak_alan:
        v = temiz(ilk.get(ortak_alan) if ortak_alan in ilk else r.get(ortak_alan))
    if sutun == "scopus_eid": return v or (r["kaynak_id"] if sco and str(r["kaynak_id"]).startswith("2-s2.0") else "")
    if sutun == "wos_ut": return v or (r["kaynak_id"] if wos else "")
    if sutun == "pubmed_id" and not v and vt_esit(r["veritabani"], "PubMed"): return r["kaynak_id"]
    if not v:
        if sutun == "year": return yil_al(ham_al(h, "EA", "Early Access Date"))
        if sutun == "stage" and wos: return "Early Access" if "early access" in ham_al(h, "DT", "Document Type").lower() else "Final"
        if sutun == "ref_count" and sco:
            x = ham_al(h, "References"); return str(len([i for i in re.split(r"\(\d{4}\)(?:;|$)", x) if i.strip(" ;.,")])) if x else ""
        if sutun in ("page_start", "page_end") and not wos and not sco and "-" in str(r["sayfalar"]):
            return r["sayfalar"].split("-")[0 if sutun == "page_start" else -1].strip()
        return ""
    if sutun == "doi": return doi_norm(v)
    if sutun == "year": return yil_al(v)
    if sutun == "authors": return yazar_bicim(v)
    if sutun == "authors_full": return re.sub(r"\s*\(\d{6,}\)", "", v)
    if sutun == "source": return v.upper()
    if sutun == "source_abbrev": return temiz(v.replace(".", " ")).upper() if sco else v
    if sutun in ("issn", "eissn"): return issn_bicim(v)
    if sutun == "doc_type": return tur_bicim(v)
    if sutun == "abstract": return telif_ayikla("" if "no abstract available" in v.lower()[:30] else v)[0]
    if sutun == "affiliations" and wos: return "; ".join(x.strip() for x in re.sub(r"\[[^\]]*\]\s*", "", v).split("; ") if x.strip())
    return v


def calisma_satiri(r, uyeler, ham, oncelik, du):
    """Bir çalışmanın 52 alanı. uyeler: mükerrer grubundaki bütün kayıtlar (öncelik sırasıyla)."""
    s, kaynak, tamam = {}, {}, {}
    for sutun in SUTUNLAR[2:48]:
        for u in (sorted(uyeler, key=lambda u: not vt_esit(u["veritabani"], "Scopus")) if sutun == "stage" else uyeler):
            v = deger(sutun, u, ham.get(u["kayit_no"], {}))
            if v:
                s[sutun], kaynak[sutun] = v, u
                break
        else:
            s[sutun] = ""
    birincil = uyeler[0]
    for sutun, u in kaynak.items():
        ozgu = sutun in ("scopus_eid", "author_ids_scopus", "index_keywords_scopus", "cited_by_scopus", "references_scopus", "wos_ut", "stage", "pubmed_id") or "_wos" in sutun or sutun.startswith("wos_")
        if u is not birincil and not ozgu and vt_esit(u["veritabani"], birincil["veritabani"]) is False:
            _, tag, wx, sc, ort, _ = next(x for x in S if x[0] == sutun)
            if (tag or ort) and (sc or ort):
                tamam.setdefault(vt_kisa(u["veritabani"]), []).append(sutun)
    dbs = list(dict.fromkeys(vt_kisa(u["veritabani"]) for u in sorted(uyeler, key=lambda u: (vt_kisa(u["veritabani"]) != "WoS", vt_kisa(u["veritabani"])))))
    s["record_id"], s["source_db"] = r["kayit_no"], "+".join(dbs)
    n = [f"{' ve '.join(dbs) if len(dbs) < 3 else ', '.join(dbs)} kayıtları birleştirildi ({vt_kisa(birincil['veritabani'])} öncelikli)" if len(dbs) > 1 else f"Yalnızca {dbs[0]} kaydı"]
    if len(uyeler) > 1:
        n.append("ayıklanan mükerrer: " + ", ".join(u["kayit_no"] for u in uyeler if u is not r))
    n += [f"{vt}'tan tamamlanan: {', '.join(a)}" if vt == "Scopus" else f"{vt} kaydından tamamlanan: {', '.join(a)}" for vt, a in tamam.items()]
    for u in uyeler[1:]:
        h, h0 = ham.get(u["kayit_no"], {}), ham.get(birincil["kayit_no"], {})
        y1, y2 = deger("year", birincil, h0), deger("year", u, h)
        if y1 and y2 and y1 != y2:
            n.append(f"yıl farkı {vt_kisa(birincil['veritabani'])} {y1} / {vt_kisa(u['veritabani'])} {y2} ({vt_kisa(birincil['veritabani'])} kullanıldı)")
        t1, t2 = deger("doc_type", birincil, h0), deger("doc_type", u, h)
        if t1 and t2 and t1 != t2:
            n.append(f"belge türü farkı {vt_kisa(birincil['veritabani'])} \"{t1}\" / {vt_kisa(u['veritabani'])} \"{t2}\"")
    if s["abstract"] and telif_ayikla(temiz(kaynak["abstract"].get("ilk_degerler", {}).get("ozet")))[1]:
        n.append("özetten yayıncı telif ifadesi ayıklandı")
    if not s["abstract"]:
        n.append("özet yok")
    s["merge_note"], s["inclusion_decision"], s["exclusion_reason"] = "; ".join(n), "Dahil", ""
    yz = du.yz.get((r["kayit_no"], "tam_metin")) or du.yz.get((r["kayit_no"], "baslik_ozet")) or {}
    ins = [x for a in ("tam_metin", "baslik_ozet") for x in du._ins.get((r["kayit_no"], a), []) if x["tur"] != "kor"]
    s["screening_note"] = temiz(r["dayanak"] + (f"; YZ ön kararı: {yz['karar']} {yz['haric_kodu']}".rstrip() + f", güven: {yz['guven'] or 'belirtilmedi'}" if yz else "") +
                                (f"; {ins[-1]['not']}" if ins and ins[-1].get("not") else ""))
    return s


def denetle(satirlar, du):
    """Aktarımı durduran hatalar ve yalnız bildirilen uyarılar."""
    hata, uyari = [], []
    ids = [s["record_id"] for s in satirlar]
    if len(set(ids)) != len(ids): hata.append("Yinelenen record_id")
    if len(ids) != du.prisma()["c"]["dahil"]: hata.append(f"Satır sayısı ({len(ids)}) PRISMA'daki dahil sayısına ({du.prisma()['c']['dahil']}) eşit değil")
    ozgun = {no for no in ids if du.by[no].get("mukerrer_insan_karari") == "Özgün"}
    ozgun |= {c["tutulan_kayit"] for c in du.ciftler if c["kayit_no"] in ozgun}
    for alan, f in (("doi", lambda s: s["doi"]), ("başlık", lambda s: baslik_norm(s["title"]))):
        g = {}
        for s in satirlar:
            if f(s): g.setdefault(f(s), []).append(s["record_id"])
        for k, v in g.items():
            if len(v) > 1:
                (uyari if set(v) <= ozgun else hata).append(f"Aynı {alan}: {', '.join(v)}" + (" (insan kararıyla özgün sayılmış)" if set(v) <= ozgun else " – mükerrer kararı gerekli"))
    return hata, uyari


def sozluk_yaz(yol, satirlar, sutunlar, csv_adi):
    import xlsxwriter
    wb = xlsxwriter.Workbook(yol); ws = wb.add_worksheet("alan_sozlugu"); f = {"font_name": "Arial", "font_size": 10}
    n, b, w = wb.add_format(f), wb.add_format({**f, "bold": True, "font_color": "#FFFFFF", "bg_color": "#1F4E79"}), wb.add_format({**f, "text_wrap": True, "valign": "top"})
    y = wb.add_format({**f, "num_format": "0.0%"})
    ws.write_string(0, 0, f"{csv_adi} – alan sözlüğü ({len(satirlar)} dahil çalışma, {len(sutunlar)} sütun, UTF-8 BOM, virgülle ayrılmış)", wb.add_format({**f, "bold": True, "font_size": 12}))
    ws.write_string(1, 0, f"Mükerrer gruplarında öncelikli veri tabanının değeri tutulur, boş alan diğer kayıttan tamamlanır. Üretim tarihi: {date.today().isoformat()}", n)
    for j, (h, g) in enumerate((("sira", 6), ("sutun", 26), ("wos_alani", 34), ("scopus_alani", 30), ("kural_aciklama", 80), ("dolu_kayit", 11), ("doluluk_orani", 14))):
        ws.write_string(3, j, h, b); ws.set_column(j, j, g)
    tanim = {s[0]: s for s in S}
    for i, a in enumerate(sutunlar):
        _, tag, wx, sc, _, k = tanim.get(a, (a, "", "", "", "", "Kullanıcı şablonundaki sütun; kaynak alan eşlenmedi"))
        dolu = sum(1 for s in satirlar if s.get(a))
        ws.write_number(4 + i, 0, i + 1, n); ws.write_string(4 + i, 1, a, n); ws.write_string(4 + i, 2, f"{tag} ({wx})" if tag else "—", n)
        ws.write_string(4 + i, 3, sc or "—", n); ws.write_string(4 + i, 4, k, w); ws.write_number(4 + i, 5, dolu, n)
        ws.write_formula(4 + i, 6, f"=F{5 + i}/{len(satirlar)}", y, dolu / len(satirlar))
    ws.freeze_panes(4, 2); wb.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--calisma-dizini", required=True); ap.add_argument("--protokol", required=True); ap.add_argument("--kararlar")
    ap.add_argument("--onek", default="eleme"); ap.add_argument("--cikti", default="ciktilar"); ap.add_argument("--sablon")
    a = ap.parse_args()
    du = Durum(a.calisma_dizini, protokol_oku(a.protokol), a.kararlar)
    bek = du.bekleyenler()
    if bek:
        print(json.dumps({"hata": "Nihai analiz dosyası üretilmedi: kararı kesinleşmemiş kayıt var.", "bekleyen": len(bek),
                          "kayitlar": [{"kayit_no": r["kayit_no"], "neden": r["bekleyen"]} for r in bek[:100]]}, ensure_ascii=False, indent=1))
        sys.exit(3)
    dahil = du.dahiller()
    if not dahil: dur("Dahil edilen çalışma yok.")
    ham = {h["kayit_no"]: h for h in jsonl_oku(os.path.join(a.calisma_dizini, D_HAM))}
    on, grup = du.ust["oncelik"], {}
    for k in du.kayitlar:
        grup.setdefault(k["tutulan_kayit"] if k["mukerrer_durum"] == "Mükerrer" else k["kayit_no"], []).append(k)
    satirlar = [calisma_satiri(r, sorted(grup[r["kayit_no"]], key=lambda u: (u is not r, vt_sira(u["veritabani"], on), u["kayit_no"])), ham, on, du) for r in dahil]
    hata, uyari = denetle(satirlar, du)
    if hata:
        print(json.dumps({"hata": "Nihai analiz dosyası üretilmedi: denetim geçilemedi.", "sorunlar": hata}, ensure_ascii=False, indent=1)); sys.exit(4)
    sut = SUTUNLAR
    if a.sablon:
        b = dosya_oku(a.sablon).splitlines()[0]
        sut = [temiz(x) for x in next(csv.reader([b], delimiter=";" if b.count(";") > b.count(",") else ","))]
        bil = [x for x in sut if x not in SUTUNLAR]
        if bil: uyari.append("Şablonda olup şemada karşılığı bulunmayan (boş bırakılan) sütunlar: " + ", ".join(bil))
    os.makedirs(a.cikti, exist_ok=True)
    yol = os.path.join(a.cikti, f"{a.onek}_birlesik_veri.csv")
    with open(yol, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, sut, extrasaction="ignore"); w.writeheader()
        w.writerows({k: temiz(s.get(k, "")) for k in sut} for s in satirlar)
    with open(yol, encoding="utf-8-sig", newline="") as f:                    # geri okuma denetimi
        o = csv.DictReader(f); geri = list(o)
        if o.fieldnames != sut or len(geri) != len(satirlar) or ("record_id" in sut and [g["record_id"] for g in geri] != [s["record_id"] for s in satirlar]):
            os.remove(yol); dur("Yazılan CSV geri okunduğunda sütun, satır ya da kimlikler eşleşmedi.")
    syol = os.path.join(a.cikti, f"{a.onek}_birlesik_veri_alan_sozlugu.xlsx")
    sozluk_yaz(syol, satirlar, sut, os.path.basename(yol))
    print(json.dumps({"csv": yol, "alan_sozlugu": syol, "satir": len(satirlar), "sutun": len(sut), "veritabani_kapsami": dict(Counter(s["source_db"] for s in satirlar)),
                      "belge_turu": dict(Counter(s["doc_type"] for s in satirlar)),
                      "doluluk": {k: f"%{round(100 * sum(1 for s in satirlar if s.get(k)) / len(satirlar))}" for k in ("doi", "abstract", "author_keywords", "affiliations", "references_scopus", "references_wos")},
                      "uyarilar": uyari}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
