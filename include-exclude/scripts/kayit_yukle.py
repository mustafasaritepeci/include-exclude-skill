#!/usr/bin/env python3
"""kayit_yukle.py - Aşama 1–3: içe aktarma, mükerrer belirleme, otomatik meta veri filtreleri, tarama paketleri.

Desteklenen biçimler (içerikten tanınır):
  - Web of Science: düz metin (FN/VR/PT … ER), sekmeli .txt ve Excel (.xls/.xlsx)
  - Scopus: CSV, BibTeX, RIS
  - PubMed/MEDLINE: .nbib / .txt
  - RIS (ERIC, EBSCO, ProQuest, Zotero, Mendeley vb.), BibTeX
  - Genel CSV / XLSX (sütun adları sezgisel eşlenir)

Kullanım:
  python kayit_yukle.py --girdi a.txt b.csv --calisma-dizini DIR --protokol protokol.json
                        [--oncelik WoS,Scopus] [--paket-boyutu 40] [--mukerrer-kararlari karar.json]
                        [--yalniz-bekleyen] [--yeniden-aktar]

Aynı çalışma dizininde yeniden çalıştırılabilir: kayıt numaraları (R0001…) değişmez, yeni
dosyaların kayıtları numaralandırmanın devamını alır, daha önce aktarılmış dosya (SHA-256
özetine göre) ikinci kez eklenmez ve insan mükerrer kararları korunur.
"""
import argparse, csv, io, json, os, re, sys, unicodedata
from datetime import date
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ortak import (D_HAM, D_KARAR, D_KAYIT, D_MUKERRER, D_MUK_KARAR, D_OTO, dosya_ozeti, dur, json_oku, json_yaz,
                   jsonl_oku, jsonl_yaz, norm_asama, norm_karar, protokol_oku, temiz, vt_kisa)

ALANLAR = ["kayit_no", "kaynak_dosya", "kaynak_satir", "veritabani", "kaynak_id", "baslik", "yazarlar",
           "ilk_yazar_soyadi", "yil", "kaynak", "doi", "ozet", "anahtar_sozcukler", "dizin_sozcukleri",
           "belge_turu", "dil", "url", "cilt", "sayi", "sayfalar", "eksik_alanlar"]

# ---------------------------------------------------------------- yardımcılar
def dosya_oku(yol):
    ham = open(yol, "rb").read()
    if ham.startswith(b"\xff\xfe") or ham.startswith(b"\xfe\xff"):
        return ham.decode("utf-16")
    for enc in ("utf-8-sig", "utf-8", "cp1254", "latin-1"):
        try:
            return ham.decode(enc)
        except UnicodeDecodeError:
            continue
    return ham.decode("utf-8", errors="replace")

def ascii_yap(s):
    s = (s or "").replace("ı", "i").replace("İ", "I")
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()

def doi_norm(d):
    d = (d or "").strip().lower()
    d = re.sub(r"^(https?://)?(dx\.)?doi\.org/", "", d)
    d = re.sub(r"^doi:\s*", "", d)
    d = re.sub(r"\s*\[doi\]$", "", d)
    d = d.strip().rstrip(".;,")
    m = re.search(r"10\.\d{4,9}/\S+", d)
    return m.group(0) if m else ""

def baslik_norm(t):
    t = re.sub(r"<[^>]+>", " ", t or "")
    t = ascii_yap(t).lower()
    t = re.sub(r"[^a-z0-9]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()

def yil_al(s):
    m = re.search(r"(19|20)\d{2}", str(s or ""))
    return m.group(0) if m else ""

def soyad_al(yazarlar):
    if not yazarlar:
        return ""
    ilk = re.split(r";|\s+and\s+", yazarlar)[0].strip()
    virgullu = "," in ilk
    parca = ilk.split(",")[0].strip()
    tok = parca.split()
    if len(tok) > 1 and re.fullmatch(r"([A-Z]\.?-?)+", ascii_yap(tok[-1])):
        soy = " ".join(tok[:-1])          # Scopus: "Smith J."
    elif virgullu:
        soy = parca                       # "Smith, John"
    else:
        soy = tok[-1] if tok else ""      # "John Smith"
    return re.sub(r"[^a-z]", "", ascii_yap(soy).lower())

DIL_KODU = {"eng": "English", "en": "English", "tur": "Turkish", "tr": "Turkish", "ger": "German", "deu": "German",
            "de": "German", "fre": "French", "fra": "French", "fr": "French", "spa": "Spanish", "es": "Spanish",
            "chi": "Chinese", "zho": "Chinese", "zh": "Chinese", "por": "Portuguese", "pt": "Portuguese",
            "ara": "Arabic", "ar": "Arabic", "rus": "Russian", "ru": "Russian", "jpn": "Japanese", "ja": "Japanese",
            "kor": "Korean", "ko": "Korean", "ita": "Italian", "it": "Italian"}

def dil_norm(d):
    parcalar = [p.strip() for p in re.split(r"[;,]", d or "") if p.strip()]
    return "; ".join(DIL_KODU.get(p.lower(), p) for p in parcalar)

def bos_kayit(ham=None):
    k = {a: "" for a in ALANLAR}
    k["_ham"] = ham or {}
    return k

# ---------------------------------------------------------------- ayrıştırıcılar
LISTE_ETIKET = ("AU", "AF", "FAU", "A1", "KW", "OT", "MH", "CR", "C1", "AD")


def etiketli_ayristir(metin, etiket_re, devam_girinti, bitis):
    """WoS düz metin, RIS ve MEDLINE için ortak etiket ayrıştırıcı."""
    kayitlar, gecerli, son = [], {}, None
    for satir in metin.splitlines():
        if bitis(satir):
            if gecerli:
                kayitlar.append(gecerli)
            gecerli, son = {}, None
            continue
        m = etiket_re.match(satir)
        if m:
            et, deg = m.group(1).strip(), m.group(2).strip()
            gecerli.setdefault(et, []).append(deg)
            son = et
        elif son and satir.startswith(devam_girinti) and satir.strip():
            if son in LISTE_ETIKET:
                gecerli[son].append(satir.strip())          # liste alanı: her satır yeni öğe
            else:
                gecerli[son][-1] += " " + satir.strip()     # metin alanı: önceki değere ekle
    if gecerli:
        kayitlar.append(gecerli)
    return kayitlar

def wos_duz(metin):
    kay = etiketli_ayristir(metin, re.compile(r"^([A-Z][A-Z0-9]) (.*)$"), "   ",
                            lambda s: s.strip() == "ER")
    cikti = []
    for r in kay:
        if not set(r) - {"FN", "VR", "EF"}:
            continue
        k = bos_kayit(r); g = lambda t: temiz(" ".join(r.get(t, [])))
        k.update(veritabani="Web of Science", kaynak_id=g("UT"), baslik=g("TI"),
                 yazarlar="; ".join(r.get("AU", [])), yil=yil_al(g("PY") or g("EA")),
                 kaynak=g("SO"), doi=g("DI"), ozet=g("AB"),
                 anahtar_sozcukler=g("DE"), dizin_sozcukleri=g("ID"),
                 belge_turu=g("DT"), dil=g("LA"), cilt=g("VL"), sayi=g("IS"),
                 sayfalar="-".join(x for x in [g("BP"), g("EP")] if x) or g("AR"))
        cikti.append(k)
    return cikti

RIS_TUR = {"JOUR": "Journal Article", "JFULL": "Journal Article", "EJOUR": "Journal Article", "CONF": "Conference Paper",
           "CPAPER": "Conference Paper", "CHAP": "Book Chapter", "BOOK": "Book", "EBOOK": "Book", "THES": "Thesis",
           "RPRT": "Report", "GEN": "Generic", "MGZN": "Magazine Article", "NEWS": "Newspaper Article"}

def ris(metin, vt="RIS"):
    kay = etiketli_ayristir(metin, re.compile(r"^([A-Z][A-Z0-9])  -\s?(.*)$"), "      ",
                            lambda s: s.startswith("ER  -"))
    cikti = []
    for r in kay:
        g = lambda *ts: next((temiz(" ".join(r[t])) for t in ts if t in r), "")
        if not set(r) - {"TY"}:
            continue
        k = bos_kayit(r)
        vtt = g("DB") or vt
        if "scopus" in vtt.lower(): vtt = "Scopus"
        k.update(veritabani=vtt, kaynak_id=g("AN", "ID"), baslik=g("TI", "T1"),
                 yazarlar="; ".join(r.get("AU", []) or r.get("A1", [])),
                 yil=yil_al(g("PY", "Y1", "DA")), kaynak=g("T2", "JO", "JF", "J2"),
                 doi=g("DO"), ozet=g("AB", "N2"), anahtar_sozcukler="; ".join(r.get("KW", [])),
                 belge_turu=g("M3") or RIS_TUR.get(g("TY").upper(), g("TY")), dil=g("LA"), url=g("UR"), cilt=g("VL"), sayi=g("IS"),
                 sayfalar="-".join(x for x in [g("SP"), g("EP")] if x))
        if not k["doi"]:
            k["doi"] = doi_norm(g("UR") + " " + g("N1"))
        eid = re.search(r"eid=(2-s2\.0-\d+)", g("UR"))
        if eid and not k["kaynak_id"]:
            k["kaynak_id"] = eid.group(1)
        cikti.append(k)
    return cikti

def medline(metin):
    kay = etiketli_ayristir(metin, re.compile(r"^([A-Z]{2,4})\s*- (.*)$"), "      ",
                            lambda s: s.strip() == "")
    cikti = []
    for r in kay:
        if "PMID" not in r:
            continue
        g = lambda t: temiz(" ".join(r.get(t, [])))
        doi = ""
        for v in r.get("LID", []) + r.get("AID", []):
            if "[doi]" in v:
                doi = v; break
        k = bos_kayit(r)
        k.update(veritabani="PubMed", kaynak_id=g("PMID"), baslik=g("TI"),
                 yazarlar="; ".join(r.get("AU", [])), yil=yil_al(g("DP")), kaynak=g("JT") or g("TA"),
                 doi=doi, ozet=g("AB"), anahtar_sozcukler="; ".join(r.get("OT", [])), dizin_sozcukleri="; ".join(r.get("MH", [])),
                 belge_turu="; ".join(r.get("PT", [])), dil=g("LA"), cilt=g("VI"), sayi=g("IP"),
                 sayfalar=g("PG"))
        cikti.append(k)
    return cikti

def bibtex(metin):
    cikti, i, n = [], 0, len(metin)
    while True:
        m = re.compile(r"@(\w+)\s*[{(]").search(metin, i)
        if not m:
            break
        tur = m.group(1).lower(); j = m.end(); derinlik = 1; k0 = j
        while j < n and derinlik:
            if metin[j] == "{": derinlik += 1
            elif metin[j] == "}": derinlik -= 1
            j += 1
        govde = metin[k0:j - 1]; i = j
        if tur in ("comment", "preamble", "string"):
            continue
        alanlar = {}
        p = govde.find(",")
        govde = govde[p + 1:] if p >= 0 else ""
        pos = 0
        while pos < len(govde):
            mm = re.compile(r"\s*([\w\-]+)\s*=\s*").match(govde, pos)
            if not mm:
                break
            ad = mm.group(1).lower(); pos = mm.end()
            if pos < len(govde) and govde[pos] == "{":
                d = 1; s = pos + 1; pos += 1
                while pos < len(govde) and d:
                    if govde[pos] == "{": d += 1
                    elif govde[pos] == "}": d -= 1
                    pos += 1
                deg = govde[s:pos - 1]
            elif pos < len(govde) and govde[pos] == '"':
                s = pos + 1; pos = govde.find('"', s); deg = govde[s:pos]; pos += 1
            else:
                s = pos
                while pos < len(govde) and govde[pos] not in ",\n": pos += 1
                deg = govde[s:pos]
            alanlar[ad] = temiz(deg.replace("{", "").replace("}", ""))
            c = govde.find(",", pos)
            pos = c + 1 if c >= 0 else len(govde)
        k = bos_kayit(alanlar); g = alanlar.get
        vt = g("source", "") or ("Scopus" if "scopus" in (g("url", "") + g("note", "")).lower() else "BibTeX")
        if "scopus" in vt.lower(): vt = "Scopus"
        if "web of science" in vt.lower() or g("unique-id", "").startswith("WOS"): vt = "Web of Science"
        k.update(veritabani=vt, kaynak_id=g("unique-id", "") or g("eid", ""), baslik=g("title", ""),
                 yazarlar="; ".join(a.strip() for a in re.split(r"\s+and\s+", g("author", "")) if a.strip()),
                 yil=yil_al(g("year", "")), kaynak=g("journal", "") or g("booktitle", ""),
                 doi=g("doi", ""), ozet=g("abstract", ""),
                 anahtar_sozcukler=g("author_keywords", "") or g("keywords", ""),
                 dizin_sozcukleri=g("keywords-plus", "") or (g("keywords", "") if g("author_keywords") else ""),
                 belge_turu=g("type", "") or g("document_type", "") or tur, dil=g("language", ""),
                 url=g("url", ""), cilt=g("volume", ""), sayi=g("number", ""), sayfalar=g("pages", ""))
        eid = re.search(r"eid=(2-s2\.0-\d+)", g("url", ""))
        if eid and not k["kaynak_id"]:
            k["kaynak_id"] = eid.group(1)
        cikti.append(k)
    return cikti

ESLEME = {
    "baslik": ["title", "article title", "document title", "baslik", "başlık", "ti"],
    "yazarlar": ["authors", "author", "author full names", "yazarlar", "yazar", "au"],
    "yil": ["year", "publication year", "py", "yil", "yıl", "yayin yili", "date"],
    "kaynak": ["source title", "journal", "source", "publication title", "so", "dergi", "dergi adi"],
    "doi": ["doi", "di"],
    "ozet": ["abstract", "ab", "ozet", "özet"],
    "anahtar_sozcukler": ["author keywords", "keywords", "de", "author_keywords", "anahtar kelimeler", "anahtar sozcukler"],
    "belge_turu": ["document type", "dt", "type", "publication type", "belge turu"],
    "dil": ["language of original document", "language", "la", "dil"],
    "url": ["link", "url"],
    "kaynak_id": ["eid", "ut (unique wos id)", "ut (unique id)", "ut", "accession number", "pmid", "id"],
    "cilt": ["volume", "vl"], "sayi": ["issue", "is"],
}

def tablo_kayitlari(satirlar, vt_varsayilan):
    if not satirlar:
        return []
    basliklar = {h.strip().lower(): h for h in satirlar[0].keys() if h}
    harita = {}
    for alan, adaylar in ESLEME.items():
        for a in adaylar:
            if a in basliklar:
                harita[alan] = basliklar[a]; break
    cikti = []
    for s in satirlar:
        if not any(temiz(v) for v in s.values() if not isinstance(v, list)):
            continue                                              # tümüyle boş satır
        k = bos_kayit({(a or "").strip(): temiz(v) for a, v in s.items() if a and temiz(v)})
        for alan, sut in harita.items():
            k[alan] = temiz(s.get(sut, ""))
        k["yil"] = yil_al(k["yil"])
        bp = temiz(s.get(basliklar.get("page start", ""), "")); ep = temiz(s.get(basliklar.get("page end", ""), ""))
        if bp: k["sayfalar"] = f"{bp}-{ep}" if ep else bp
        k["dizin_sozcukleri"] = temiz(s.get(basliklar.get("index keywords", ""), "")) or temiz(s.get(basliklar.get("keywords plus", ""), ""))
        k["veritabani"] = vt_varsayilan
        cikti.append(k)
    return cikti

def dosya_ayristir(yol):
    uzanti = os.path.splitext(yol)[1].lower()
    if uzanti in (".xlsx", ".xls"):
        import pandas as pd
        df = pd.read_excel(yol, dtype=str, keep_default_na=False).fillna("")
        satirlar = df.to_dict("records")
        vt = "Scopus" if "EID" in df.columns else ("Web of Science" if any(str(c).startswith("UT (Unique") for c in df.columns) else "Diğer")
        return tablo_kayitlari(satirlar, vt), "XLSX"
    metin = dosya_oku(yol)
    bas = metin.lstrip()[:2000]
    if bas.startswith("FN ") or re.search(r"^PT [JBSP]\s*$", bas, re.M) and "\nER" in metin:
        return wos_duz(metin), "WoS düz metin"
    if re.match(r"^PT\t", bas) or ("\tTI\t" in bas.split("\n")[0] and "\tAU\t" in "\t" + bas.split("\n")[0]):
        satirlar = list(csv.DictReader(io.StringIO(metin), delimiter="\t", quoting=csv.QUOTE_NONE))
        cikti = []
        for r in satirlar:
            if not any(temiz(v) for v in r.values() if not isinstance(v, list)):
                continue
            k = bos_kayit({a: temiz(v) for a, v in r.items() if a and temiz(v)}); g = lambda t: temiz(r.get(t, ""))
            k.update(veritabani="Web of Science", kaynak_id=g("UT"), baslik=g("TI"), yazarlar=g("AU"),
                     yil=yil_al(g("PY") or g("EA")), kaynak=g("SO"), doi=g("DI"), ozet=g("AB"),
                     anahtar_sozcukler=g("DE"), dizin_sozcukleri=g("ID"), belge_turu=g("DT"),
                     dil=g("LA"), cilt=g("VL"), sayi=g("IS"),
                     sayfalar="-".join(x for x in [g("BP"), g("EP")] if x) or g("AR"))
            cikti.append(k)
        return cikti, "WoS sekmeli"
    if re.search(r"^PMID- ", bas, re.M):
        return medline(metin), "PubMed/MEDLINE"
    if re.search(r"^TY  - ", bas, re.M):
        return ris(metin), "RIS"
    if re.search(r"^\s*@\w+\s*[{(]", bas, re.M):
        return bibtex(metin), "BibTeX"
    # CSV
    ayirac = ";" if bas.split("\n")[0].count(";") > bas.split("\n")[0].count(",") else ","
    satirlar = list(csv.DictReader(io.StringIO(metin), delimiter=ayirac))
    ilk = bas.split("\n")[0]
    vt = "Scopus" if "EID" in ilk or "Source title" in ilk else ("Web of Science" if "UT (Unique" in ilk else "Diğer")
    return tablo_kayitlari(satirlar, vt), "CSV"

# ---------------------------------------------------------------- benzerlik
def benzerlik(a, b):
    """Normalleştirilmiş indel benzerliği: 2·LCS / (|a| + |b|). Ek paket gerektirmez; her ortamda aynı sonucu verir."""
    if a == b:
        return 1.0
    if not a or not b:
        return 0.0
    m, maske = len(a), {}
    for i, ch in enumerate(a):
        maske[ch] = maske.get(ch, 0) | (1 << i)
    tam = (1 << m) - 1
    s = tam
    for ch in b:
        u = s & maske.get(ch, 0)
        s = ((s + u) | (s - u)) & tam
    return 2 * (m - bin(s).count("1")) / (m + len(b))

BENZERLIK_YONTEMI = "normalleştirilmiş indel benzerliği (2·LCS/(|a|+|b|)), betik sürümü 1.0"

def baslik_bicimleri(t):
    """Başlığın kendisi ve sondaki köşeli ayraçlı çeviri (ör. Scopus: 'Özgün [Translated]') ayrılmış biçimleri."""
    b = [baslik_norm(t)]
    m = re.match(r"^(.{10,}?)\s*\[(.{10,})\]\s*$", t or "")
    if m:
        b += [baslik_norm(m.group(1)), baslik_norm(m.group(2))]
    return [x for x in dict.fromkeys(b) if x]

# ---------------------------------------------------------------- mükerrer
def tur_kumesi(t):
    """Belge türünün sınıfı. WoS'taki çift türler ('Article; Proceedings Paper') iki sınıfa birden girer."""
    t = (t or "").lower(); k = set()
    if not t.strip():
        return k
    if any(x in t for x in ("erratum", "correction", "retract", "corrigendum")): return {"düzeltme"}
    if "conference review" in t: return {"bildiri kitabı"}
    if any(x in t for x in ("conference paper", "proceeding", "bildiri", "cpaper")) or t.strip() in ("conf", "conference"): k.add("bildiri")
    if any(x in t for x in ("review", "derleme")): k.add("derleme")
    if any(x in t for x in ("article", "jour", "makale")): k.add("makale")
    if any(x in t for x in ("chapter", "book", "kitap")): k.add("kitap")
    if any(x in t for x in ("preprint", "ön baskı", "posted")): k.add("ön baskı")
    return k or {t.strip()}

def tur_catisir(a, b):
    return bool(a and b and not a & b)

def tamlik(k):
    return sum(bool(k.get(a)) for a in ("ozet", "doi", "anahtar_sozcukler", "kaynak", "yazarlar", "belge_turu", "dil"))

def vt_sira(vt, oncelik):
    for i, o in enumerate(oncelik):
        if vt_kisa(o).lower() in vt_kisa(vt).lower():
            return i
    return len(oncelik)

class UF:
    def __init__(s, n): s.p = list(range(n))
    def f(s, x):
        while s.p[x] != x:
            s.p[x] = s.p[s.p[x]]; x = s.p[x]
        return x
    def u(s, a, b):
        a, b = s.f(a), s.f(b)
        if a != b: s.p[max(a, b)] = min(a, b)

TAMAMLANAN = ("baslik", "ozet", "doi", "anahtar_sozcukler", "dizin_sozcukleri", "belge_turu", "dil", "kaynak", "yil", "yazarlar",
              "cilt", "sayi", "sayfalar", "url")
SOYAD_ESIGI = 0.80               # başlık ve yıl aynıyken soyadı yazım farkı sayılacak en düşük benzerlik
AYNI_DOI_BASLIK_ESIGI = 0.60     # aynı DOI'de başlıklar bunun altında kalırsa otomatik birleştirme yapılmaz

def mukerrer_bul(kayitlar, oncelik, esik, yil_tol, insan):
    """insan: {kayit_no: {"karar": "Mükerrer"|"Özgün", "tutulan_kayit": …}}. Sonuç girdi sırasından bağımsızdır."""
    n = len(kayitlar); uf = UF(n); yontem = {}; adaylar = {}
    sira_no = {k["kayit_no"]: i for i, k in enumerate(kayitlar)}
    for k in kayitlar:
        k["_doi"] = doi_norm(k["doi"]); k["_bn"] = baslik_norm(k["baslik"]); k["_bb"] = baslik_bicimleri(k["baslik"])
        k["_tur"] = tur_kumesi(k["belge_turu"])
    serbest = {sira_no[no] for no, v in insan.items() if v["karar"] == "Özgün" and no in sira_no}

    def aday(i, j, s, neden):
        a = (min(i, j), max(i, j))
        if a not in adaylar or adaylar[a][0] < s:
            adaylar[a] = (s, neden)

    # Geçiş 1: DOI
    doi = {}
    for i, k in enumerate(kayitlar):
        if k["_doi"] and i not in serbest:
            doi.setdefault(k["_doi"], []).append(i)
    for uyeler in doi.values():
        kok = uyeler[0]
        for i in uyeler[1:]:
            es = next((j for j in uyeler if j < i and (not kayitlar[i]["_bn"] or not kayitlar[j]["_bn"] or
                       max(benzerlik(x, y) for x in kayitlar[i]["_bb"] for y in kayitlar[j]["_bb"]) >= AYNI_DOI_BASLIK_ESIGI)), None)
            if es is None:
                aday(kok, i, 0.0, "DOI aynı, başlıklar farklı")
            else:
                uf.u(es, i); yontem.setdefault(i, "DOI")

    # Geçiş 2: başlık + yıl. Başlığı ve yılı aynı kayıtlar birlikte değerlendirilir; çelişki varsa insana kalır.
    by = {}
    for i, k in enumerate(kayitlar):
        if len(k["_bn"]) >= 10 and i not in serbest:
            by.setdefault(k["_bn"], []).append(i)
    for uyeler in by.values():
        yil = {}
        for i in uyeler:
            yil.setdefault(kayitlar[i]["yil"], []).append(i)
        for y, grup in yil.items():
            if not y or len(grup) < 2:
                continue
            doiler = {kayitlar[i]["_doi"] for i in grup if kayitlar[i]["_doi"]}
            turler = [kayitlar[i]["_tur"] for i in grup if kayitlar[i]["_tur"]]
            soyad = {kayitlar[i]["ilk_yazar_soyadi"] for i in grup if kayitlar[i]["ilk_yazar_soyadi"]}
            tur_c = any(tur_catisir(a, b) for a in turler for b in turler)
            neden = "; ".join(x for x in ("farklı DOI" if len(doiler) > 1 else "", "farklı belge türü" if tur_c else "",
                                          "ilk yazar farklı" if any(benzerlik(x, y) < SOYAD_ESIGI for x in soyad for y in soyad) else "") if x)
            for i in grup[1:]:
                if uf.f(i) == uf.f(grup[0]):
                    continue
                if neden:
                    for j in grup:
                        if j < i and uf.f(i) != uf.f(j):
                            aday(j, i, 1.0, neden)
                else:
                    uf.u(grup[0], i); yontem.setdefault(i, "Başlık+Yıl")
        eksik = yil.get("", [])
        for i in eksik:
            for j in uyeler:
                if j != i and uf.f(i) != uf.f(j) and not (kayitlar[j]["yil"] == "" and j > i):
                    aday(j, i, 1.0, "başlık aynı, yıl eksik")

    # İnsan kararları: onaylanan mükerrer, hedefinin grubuna katılır
    for no, v in insan.items():
        if v["karar"] == "Mükerrer" and no in sira_no and v.get("tutulan_kayit") in sira_no:
            uf.u(sira_no[v["tutulan_kayit"]], sira_no[no]); yontem[sira_no[no]] = "İnsan kararı"

    gruplar = {}
    for i in range(n):
        gruplar.setdefault(uf.f(i), []).append(i)
    ciftler = []; temsil = {}
    # Tutulacak kayıt: veri tabanı önceliği → insanın kopya demediği kayıt → bütünlük → sıra
    kopya = {no for no, v in insan.items() if v["karar"] == "Mükerrer"}
    anahtar = lambda i: (vt_sira(kayitlar[i]["veritabani"], oncelik), kayitlar[i]["kayit_no"] in kopya, -tamlik(kayitlar[i]), i)
    for uyeler in gruplar.values():
        uyeler.sort(key=anahtar)
        tut = uyeler[0]; tk = kayitlar[tut]; notlar = []
        for i in uyeler:
            temsil[i] = tut
        for i in uyeler[1:]:
            k = kayitlar[i]
            k["mukerrer_durum"] = "Mükerrer"; k["tutulan_kayit"] = tk["kayit_no"]; k["mukerrer_grubu"] = tk["kayit_no"]
            k["eslesme_yontemi"] = yontem.get(i) or yontem.get(tut) or "Grup"; k["benzerlik"] = round(benzerlik(k["_bn"], tk["_bn"]), 3)
            for alan in TAMAMLANAN:
                if not tk[alan] and k[alan]:
                    tk[alan] = k[alan]; notlar.append(f"{alan} ← {k['kayit_no']} ({vt_kisa(k['veritabani'])})")
            if tk["yil"] and k["yil"] and tk["yil"] != k["yil"]:
                notlar.append(f"yıl farkı {tk['yil']}/{k['yil']} ({k['kayit_no']})")
            if k["_tur"] and tk["_tur"] and not (k["_tur"] & tk["_tur"]):
                notlar.append(f"belge türü farkı {tk['belge_turu']}/{k['belge_turu']} ({k['kayit_no']})")
            hk = insan.get(k["kayit_no"], {}).get("karar") == "Mükerrer"
            ciftler.append(cift_satiri(tk, k, k["eslesme_yontemi"], k["benzerlik"],
                                       "İnsan kararı: Mükerrer – ayıklandı" if hk else "Kesin mükerrer – ayıklandı"))
        tk["mukerrer_durum"] = "Özgün"; tk["mukerrer_grubu"] = tk["kayit_no"] if len(uyeler) > 1 else ""
        tk["birlestirme_notu"] = "; ".join(notlar)

    # Geçiş 3: bulanık başlık (yalnız özgün temsilciler arasında)
    ozgun = [i for i in range(n) if temsil[i] == i]
    blok = {}
    for i in ozgun:
        k = kayitlar[i]
        if k["_bn"]:
            blok.setdefault(k["ilk_yazar_soyadi"], []).append(i)
    yazarsiz = blok.pop("", [])
    ikililer = [(u[a], u[b], "") for u in blok.values() for a in range(len(u)) for b in range(a + 1, len(u))]
    ikililer += [(i, j, "ilk yazar bilgisi eksik") for i in yazarsiz for j in ozgun if kayitlar[j]["_bn"] and (j not in yazarsiz or j > i)]
    for i, j, ek in ikililer:
        ki, kj = kayitlar[i], kayitlar[j]
        if ki["yil"] and kj["yil"] and abs(int(ki["yil"]) - int(kj["yil"])) > yil_tol:
            continue
        s = max(benzerlik(x, y) for x in ki["_bb"] for y in kj["_bb"])
        if s >= esik:
            ned = [ek] if ek else []
            if ki["_doi"] and kj["_doi"] and ki["_doi"] != kj["_doi"]: ned.append("farklı DOI")
            if tur_catisir(ki["_tur"], kj["_tur"]): ned.append("farklı belge türü")
            if not ki["yil"] or not kj["yil"]: ned.append("yıl eksik")
            aday(i, j, s, "; ".join(ned) or "başlık benzerliği")
    gorulen = set()
    for (i, j), (s, neden) in sorted(adaylar.items(), key=lambda x: (-x[1][0], x[0])):
        i, j = temsil[i], temsil[j]
        if i == j or (min(i, j), max(i, j)) in gorulen:
            continue
        gorulen.add((min(i, j), max(i, j)))
        tut, dus = sorted((i, j), key=anahtar)
        kt, kd = kayitlar[tut], kayitlar[dus]
        if dus in serbest or insan.get(kd["kayit_no"], {}).get("karar") == "Özgün" or insan.get(kt["kayit_no"], {}).get("karar") == "Özgün":
            ciftler.append(cift_satiri(kt, kd, f"Olası ({neden})", round(s, 3), "İnsan kararı: Özgün – tutuldu"))
            continue
        ciftler.append(cift_satiri(kt, kd, f"Olası ({neden})", round(s, 3), "Olası mükerrer – insan kararı bekliyor"))
        if kd["mukerrer_durum"] == "Özgün":
            kd["mukerrer_durum"] = "Olası mükerrer"; kd["tutulan_kayit"] = kt["kayit_no"]
            kd["eslesme_yontemi"] = f"Olası ({neden})"; kd["benzerlik"] = round(s, 3)
    return ciftler

def cift_satiri(tk, k, yontem, s, durum):
    return {"kayit_no": k["kayit_no"], "tutulan_kayit": tk["kayit_no"], "yontem": yontem, "benzerlik": s, "durum": durum,
            "vt_1": tk["veritabani"], "vt_2": k["veritabani"], "yil_1": tk["yil"], "yil_2": k["yil"],
            "tur_1": tk["belge_turu"], "tur_2": k["belge_turu"], "doi_1": tk["doi"], "doi_2": k["doi"],
            "baslik_1": tk["baslik"], "baslik_2": k["baslik"]}

# ---------------------------------------------------------------- otomatik filtre
def otomatik_filtre(kayitlar, protokol):
    if not protokol:
        return []
    olcut = {o["kod"]: o for o in protokol.get("olcutler", [])}
    kodlar = sorted([h for h in protokol.get("haric_kodlari", []) if h.get("otomatik")], key=lambda h: h.get("sira", 99))
    kararlar = []
    for k in kayitlar:
        if k["mukerrer_durum"] == "Mükerrer":
            continue
        for h in kodlar:
            kural = olcut.get(h.get("olcut"), {}).get("kural") or h.get("kural")
            if not kural:
                continue
            alan = kural.get("alan"); deger = str(k.get(alan, "") or "")
            if not deger:
                continue  # meta veri boşsa otomatik hariç tutma yok
            haric = False; neden = ""
            if "izinli" in kural:
                izin = [x.lower() for x in kural["izinli"]]
                if not any(x in deger.lower() for x in izin):
                    haric = True; neden = f"{alan}='{deger}' izinli değerlerde yok"
            if "yasak" in kural and any(x.lower() in deger.lower() for x in kural["yasak"]):
                haric = True; neden = f"{alan}='{deger}' yasak değer içeriyor"
            if "min" in kural or "max" in kural:
                try:
                    v = int(deger)
                    if ("min" in kural and v < int(kural["min"])) or ("max" in kural and v > int(kural["max"])):
                        haric = True; neden = f"{alan}={v} aralık dışında"
                except ValueError:
                    pass
            if haric:
                kararlar.append({"kayit_no": k["kayit_no"], "asama": "otomatik", "karar": "Hariç",
                                 "haric_kodu": h["kod"], "ikincil_kodlar": "",
                                 "olcut_degerlendirme": f"{h.get('olcut','')} ✗ {neden}",
                                 "gerekce": f"{h.get('ad','')}: {neden}", "kanit": "Meta veri", "guven": "Yüksek"})
                break
    return kararlar

# ---------------------------------------------------------------- paketler
def telif_ayikla(o):
    """Özet sonundaki yayıncı telif ifadesini ayırır. ('… text and data mining, AI training …' ifadesi
    'AI' terimini içerdiği için hem arama gürültüsü hem de yanlış kanıt üretir.)"""
    o = (o or "").strip()
    m = re.search(r"\s*(?:©|\(c\)\s*(?:19|20)\d{2}|copyright\s*(?:©|\(c\)|(?:19|20)\d{2}))", o, re.I)
    if m and m.start() == 0:                                        # telif başta: ilk cümleyi at
        kalan = re.sub(r"^(?:©|\(c\)|copyright)[^.]*\.\s*", "", o, flags=re.I)
        return (kalan, True) if len(kalan) > 80 else (o, False)
    if m and len(o) - m.start() <= 1500:
        return o[:m.start()].rstrip(), True
    return o, False

def ozet_al(k):
    o = re.sub(r"^\[?no abstract available\]?\.?$", "", k["ozet"].strip(), flags=re.I)
    return telif_ayikla(o)[0]

def paket_kaydi(k):
    yz = [x.strip() for x in k["yazarlar"].split(";") if x.strip()]
    ek = f" ⚠ Olası mükerrer: {k['tutulan_kayit']}" if k["mukerrer_durum"] == "Olası mükerrer" else ""
    ek += f" ⚠ Eksik alan: {k['eksik_alanlar']}" if k["eksik_alanlar"] else ""
    return (f"## {k['kayit_no']}{ek}\n**Başlık:** {k['baslik'] or '[BAŞLIK YOK]'}\n**Yazarlar:** {'; '.join(yz[:3]) + (' vd.' if len(yz) > 3 else '')}\n"
            f"**Yıl:** {k['yil'] or '?'} | **Kaynak:** {k['kaynak'] or '?'} | **Tür:** {k['belge_turu'] or '?'} | **Dil:** {k['dil'] or '?'}\n"
            f"**Yazar anahtar sözcükleri:** {k['anahtar_sozcukler'] or '—'}\n**Dizin terimleri (veri tabanı):** {k['dizin_sozcukleri'] or '—'}\n"
            f"**Özet:** {ozet_al(k) or '[ÖZET YOK]'}\n")

def paketle(kayitlar, haric_nolar, dizin, boyut, karari_olan=()):
    pdz = os.path.join(dizin, "paketler"); os.makedirs(pdz, exist_ok=True)
    for f in os.listdir(pdz):
        if f.startswith("paket_"): os.remove(os.path.join(pdz, f))
    taranacak = [k for k in kayitlar if k["mukerrer_durum"] != "Mükerrer" and k["kayit_no"] not in haric_nolar]
    yazilacak = [k for k in taranacak if k["kayit_no"] not in karari_olan]
    for p in range(0, len(yazilacak), boyut):
        parca = yazilacak[p:p + boyut]; no = p // boyut + 1
        with open(os.path.join(pdz, f"paket_{no:03d}.md"), "w", encoding="utf-8") as f:
            f.write(f"# Tarama paketi {no:03d} ({len(parca)} kayıt: {parca[0]['kayit_no']}–{parca[-1]['kayit_no']})\n\n" +
                    "\n".join(paket_kaydi(k) for k in parca))
    return len(taranacak), len(yazilacak), (len(yazilacak) + boyut - 1) // boyut

# ---------------------------------------------------------------- ana akış
def insan_normallestir(ham, eski):
    """mukerrer_kararlari.json: {"R0002": "Mükerrer"} ya da {"R0002": {"karar": …, "tutulan_kayit": …, "kodlayici": …, "not": …}}."""
    cikti = {}
    for no, v in (ham or {}).items():
        v = dict(v) if isinstance(v, dict) else {"karar": v}
        v["karar"] = norm_karar(v.get("karar")) or ("Mükerrer" if temiz(v.get("karar")).lower().startswith("m") else "")
        if no not in eski:
            dur(f"Mükerrer kararı tanınmayan kayda ait: {no}")
        if v["karar"] not in ("Mükerrer", "Özgün"):
            dur(f"{no} için mükerrer kararı 'Mükerrer' ya da 'Özgün' olmalı")
        if v["karar"] == "Mükerrer":
            v["tutulan_kayit"] = temiz(v.get("tutulan_kayit")) or eski[no].get("tutulan_kayit", "")
            if v["tutulan_kayit"] not in eski or v["tutulan_kayit"] == no:
                dur(f"{no} mükerrer sayılmış ama geçerli bir tutulan_kayit yok")
        v.setdefault("onceki", eski[no].get("mukerrer_durum") or "")
        cikti[no] = v
    return cikti

def yeniden_kur(dizin, protokol, girdi=(), kararlar_dosyasi=None, oncelik=None, esik=None, tol=None, boyut=40,
                yeniden_aktar=False, yalniz_bekleyen=False):
    os.makedirs(dizin, exist_ok=True)
    y = lambda ad: os.path.join(dizin, ad)
    mk = protokol.get("mukerrer", {})
    p_on = [temiz(x) for x in mk.get("oncelik", [])]
    k_on = [temiz(x) for x in (oncelik or "").split(",") if temiz(x)]
    if p_on and k_on and [vt_kisa(x) for x in p_on] != [vt_kisa(x) for x in k_on]:
        dur(f"Veri tabanı önceliği çelişiyor: protokol = {', '.join(p_on)}; komut satırı = {', '.join(k_on)}. Birini düzeltip yeniden çalıştırın.")
    d = json_oku(y(D_KAYIT), {}) or {}
    kayitlar, dosyalar = d.get("kayitlar", []), d.get("dosyalar", [])
    on = p_on or k_on or d.get("oncelik") or ["Scopus", "Web of Science", "PubMed", "ERIC"]
    esik = esik or mk.get("bulanik_esik", 0.93)
    tol = tol if tol is not None else mk.get("yil_toleransi", 1)
    ham = {h["kayit_no"]: h for h in jsonl_oku(y(D_HAM))}

    eski = {k["kayit_no"]: k for k in kayitlar}
    insan = json_oku(y(D_MUK_KARAR), {})
    if kararlar_dosyasi:
        yeni = json_oku(kararlar_dosyasi)
        if yeni is None:
            dur(f"Dosya yok: {kararlar_dosyasi}")
        insan.update(yeni)
    insan = insan_normallestir(insan, eski)

    son_no = max([int(k["kayit_no"][1:]) for k in kayitlar] or [0]); rapor = []
    for yol in girdi:
        if not os.path.exists(yol):
            dur(f"Girdi dosyası yok: {yol}")
        oz = dosya_ozeti(yol)
        if any(x.get("sha256") == oz for x in dosyalar) and not yeniden_aktar:
            rapor.append({"dosya": os.path.basename(yol), "durum": "daha önce aktarılmış; atlandı", "kayit": 0})
            continue
        satirlar, bicim = dosya_ayristir(yol)
        if not satirlar:
            dur(f"{os.path.basename(yol)}: kayıt okunamadı. Dosya biçimini denetleyin.")
        for s, k in enumerate(satirlar, 1):
            son_no += 1; no = f"R{son_no:04d}"
            k["kayit_no"], k["kaynak_dosya"], k["kaynak_satir"] = no, os.path.basename(yol), s
            ham[no] = {"kayit_no": no, "bicim": bicim, "alanlar": k.pop("_ham")}
            k["ilk_yazar_soyadi"] = soyad_al(k["yazarlar"]); k["doi"] = doi_norm(k["doi"]) or temiz(k["doi"]).lower(); k["dil"] = dil_norm(k["dil"])
            k["_ilk"] = {a: k[a] for a in TAMAMLANAN}
            kayitlar.append(k)
        b = {"dosya": os.path.basename(yol), "bicim": bicim, "kayit": len(satirlar), "veritabani": satirlar[0]["veritabani"],
             "basliksiz": sum(not k["baslik"] for k in satirlar), "ozetsiz": sum(not k["ozet"] for k in satirlar),
             "sha256": oz, "tarih": date.today().isoformat()}
        dosyalar.append(b); rapor.append(b)
    if not kayitlar:
        dur("Çalışma dizininde kayıt yok; --girdi ile dosya verin.")
    for k in kayitlar:
        k.update(k.get("_ilk") or k.get("ilk_degerler") or {})      # tamamlanan alanlar her kurulumda baştan hesaplanır
        if "_ilk" in k:
            k["ilk_degerler"] = k.pop("_ilk")
        k.update({a: "" for a in ("mukerrer_durum", "tutulan_kayit", "eslesme_yontemi", "benzerlik", "mukerrer_grubu",
                                  "birlestirme_notu", "mukerrer_insan_karari", "mukerrer_insan_bilgi")})
    ciftler = mukerrer_bul(kayitlar, on, esik, tol, insan)
    for k in kayitlar:
        k["eksik_alanlar"] = ", ".join(ad for a, ad in (("baslik", "başlık"), ("ozet", "özet"), ("yil", "yıl"), ("yazarlar", "yazar")) if not k[a])
        if k["kayit_no"] in insan:
            k["mukerrer_insan_karari"] = insan[k["kayit_no"]]["karar"]; k["mukerrer_insan_bilgi"] = insan[k["kayit_no"]]
        for a in [a for a in k if a.startswith("_")]:
            del k[a]
    oto = otomatik_filtre(kayitlar, protokol)
    karari_olan = {k["kayit_no"] for k in jsonl_oku(y(D_KARAR)) if norm_asama(k.get("asama")) == "baslik_ozet"} if yalniz_bekleyen else set()
    taranacak, yazilan, paket = paketle(kayitlar, {o["kayit_no"] for o in oto}, dizin, boyut, karari_olan)
    json_yaz(y(D_KAYIT), {"tarih": date.today().isoformat(), "dosyalar": dosyalar, "oncelik": on, "bulanik_esik": esik,
                          "yil_toleransi": tol, "benzerlik_yontemi": BENZERLIK_YONTEMI, "kayitlar": kayitlar})
    jsonl_yaz(y(D_HAM), [ham[k["kayit_no"]] for k in kayitlar if k["kayit_no"] in ham])
    json_yaz(y(D_MUKERRER), ciftler); jsonl_yaz(y(D_OTO), oto)
    if insan:
        json_yaz(y(D_MUK_KARAR), insan)
    say = lambda du: sum(1 for k in kayitlar if k["mukerrer_durum"] == du)
    ol = [c for c in ciftler if c["durum"].startswith("Olası")]
    return {"dosyalar": rapor, "oncelik": on, "toplam_kayit": len(kayitlar), "kesin_mukerrer": say("Mükerrer"),
            "olasi_mukerrer": say("Olası mükerrer"), "ozgun": say("Özgün"), "otomatik_haric": len(oto), "taranacak": taranacak,
            "pakete_yazilan": yazilan, "paket_sayisi": paket, "basliksiz_kayit": [k["kayit_no"] for k in kayitlar if not k["baslik"]],
            "olasi_mukerrer_listesi": [{a: c[a] for a in ("kayit_no", "tutulan_kayit", "yontem", "benzerlik", "baslik_1", "baslik_2")} for c in ol[:50]]}

def main():
    ap = argparse.ArgumentParser(description="Kayıtları içe aktarır, mükerrerleri belirler ve tarama paketlerini üretir.")
    ap.add_argument("--girdi", nargs="*", default=[])
    ap.add_argument("--calisma-dizini", required=True)
    ap.add_argument("--protokol", required=True)
    ap.add_argument("--oncelik", help="ör. WoS,Scopus; protokolde tanımlıysa gerekmez")
    ap.add_argument("--paket-boyutu", type=int, default=40)
    ap.add_argument("--mukerrer-kararlari")
    ap.add_argument("--bulanik-esik", type=float)
    ap.add_argument("--yil-toleransi", type=int)
    ap.add_argument("--yeniden-aktar", action="store_true", help="daha önce aktarılmış dosyayı bilerek yeniden ekler")
    ap.add_argument("--yalniz-bekleyen", action="store_true", help="paketlere yalnız başlık–özet kararı olmayan kayıtları yazar")
    a = ap.parse_args()
    s = yeniden_kur(a.calisma_dizini, protokol_oku(a.protokol), a.girdi, a.mukerrer_kararlari, a.oncelik, a.bulanik_esik,
                    a.yil_toleransi, a.paket_boyutu, a.yeniden_aktar, a.yalniz_bekleyen)
    print(json.dumps(s, ensure_ascii=False, indent=1))

if __name__ == "__main__":
    main()
