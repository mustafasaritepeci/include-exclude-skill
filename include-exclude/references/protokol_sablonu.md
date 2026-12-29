# Eleme Protokolü Şablonu

Bu dosya Aşama 0'da üretilecek stratejinin hem okunur biçimini hem de `protokol.json` şemasını verir.

## İçindekiler
1. Okunur protokol şablonu (kullanıcıya sunulacak)
2. `protokol.json` şeması
3. Ölçüt yazma kuralları
4. Örnek (kısaltılmış)

---

## 1. Okunur protokol şablonu

Kullanıcıya sohbette aşağıdaki başlıklarla, kısa ve tablo ağırlıklı bir özet sun:

**1. Çalışma kimliği** – başlık, amaç, çalışma türü, raporlama kılavuzu (gerekçesiyle tek cümle).

**2. Arama dizesinin çözümlenmesi** – kavram blokları tablosu:

| Blok | Arama terimleri | Uygunluk bileşeni | Beklenen gürültü / yanlış pozitif |
|---|---|---|---|

**3. Araştırma soruları → ölçüt eşlemesi**

| Araştırma sorusu | Ölçüt(ler) | Bu ölçüt olmazsa ne olur |
|---|---|---|

**4. Dahil etme / hariç tutma ölçütleri**

| Kod | Bileşen | Dahil (✓) | Hariç (✗) | Belirsiz (?) | Sınır örneği | Aşama |
|---|---|---|---|---|---|---|

**5. Hariç nedeni hiyerarşisi** – sıra, kod, kısa ad, otomatik mi, hangi ölçüte karşılık geliyor.

**6. Mükerrer kuralları** – DOI, başlık+yıl, bulanık eşleşme eşiği, veri tabanı önceliği, sürüm farkları (bildiri/makale, ön baskı, erratum) nasıl ele alınacak.

**7. Aşama kuralları** – otomatik filtreler, başlık–özet kuralı (kapsayıcı), tam metin kuralı (katı), meta-analizde nicel veri yeterliliği.

**8. Kalibrasyon ve insan denetimi** – pilot paket büyüklüğü, tamamı insana gidecek kararlar, rastgele denetim örneklemi, kör kodlama oranı ve κ hedefi.

**9. Açık kararlar** – kullanıcının vermesi gereken kararlar (ör. "Konferans bildirileri dahil edilsin mi?"). En fazla 5 madde; her biri için önerilen varsayılanı yaz.

---

## 2. `protokol.json` şeması

```json
{
  "surum": "1.0",
  "tarih": "YYYY-AA-GG",
  "baslik": "…",
  "amac": "…",
  "calisma_turu": "Bibliyometrik | Sistematik derleme | Kapsam derlemesi | Meta-analiz | Diğer: …",
  "raporlama_kilavuzu": "PRISMA 2020 | PRISMA-ScR | …",
  "cerceve": "PICOS | PCC | SPIDER | PEO | Bibliyometrik kapsam",
  "arama": [
    {"veritabani": "Web of Science", "dize": "TS=(…)", "tarih": "YYYY-AA-GG", "alanlar": "TS", "filtreler": "…",
     "bulunan": 1138, "arayuzde_cikarilan": {"İngilizce dışı": 28}}
  ],
  "kavram_bloklari": [
    {"blok": "Teknoloji", "terimler": "…", "bilesen": "I", "gurultu": "…"}
  ],
  "arastirma_sorulari": [
    {"kod": "AS1", "soru": "…", "olcutler": ["D3", "D4"]}
  ],
  "olcutler": [
    {"kod": "D1", "bilesen": "Belge türü", "dahil": "Hakemli dergi makalesi",
     "haric": "Bildiri, kitap bölümü, editöre mektup, derleme",
     "belirsiz": "Belge türü meta veride yok", "sinir_ornegi": "Erken görünüm (early access) makale → Dahil",
     "asama": "otomatik | baslik_ozet | tam_metin",
     "kural": {"alan": "belge_turu", "izinli": ["article", "journal article"]}}
  ],
  "haric_kodlari": [
    {"sira": 1, "kod": "H1", "ad": "Belge türü uygun değil", "olcut": "D1", "otomatik": true}
  ],
  "mukerrer": {
    "bulanik_esik": 0.93,
    "yil_toleransi": 1,
    "oncelik": ["Scopus", "Web of Science"],
    "surum_kurali": "Aynı çalışmanın bildiri ve dergi sürümleri mükerrer sayılmaz; olası mükerrer olarak insana gider"
  },
  "tam_metin_asamasi": true,
  "insan_denetimi": {"zorunlu": "Belirsiz, düşük güvenli, sınırdaki kararlar ve olası mükerrerler", "denetim_orneklemi": 100, "kor_kodlama_orani": 0.10},
  "calistirma": {"model": "…", "tarih": "YYYY-AA-GG"},
  "meta_analiz": false,
  "kalibrasyon": {"pilot_n": 30, "kappa_hedef": 0.80},
  "acik_kararlar": ["…"]
}
```

**`kural` alanı (yalnızca otomatik ölçütlerde):** `kayit_yukle.py --protokol` ile meta veriden uygulanır. `alan` ortak şemadaki alan adıdır (`belge_turu`, `dil`, `yil`, `kaynak`…). Seçenekler: `izinli` (değer bu ifadelerden birini içermeli; büyük/küçük harf duyarsız), `yasak` (bu ifadelerden birini içeriyorsa hariç), `min` / `max` (sayısal; yıl için). Meta veri boşsa kayıt otomatik hariç tutulmaz. Örnekler: `{"alan":"dil","izinli":["english","turkish"]}`, `{"alan":"yil","min":2020,"max":2026}`, `{"alan":"belge_turu","yasak":["retracted","erratum"]}`. Hazır bir örnek için `references/ornek_protokol.json` dosyasına bak.

**`tam_metin_asamasi`:** `true` → Dahil ve Belirsiz kayıtların tamamı tam metne geçer. `"secici"` → yalnız Belirsiz kayıtlar ile tam metin kararı girilen ya da insan uzmanın "Tam metin" dediği kayıtlar geçer. `false` → tam metin aşaması yoktur, Belirsiz kayıtlar insan kararını bekler.

**`arama[].bulunan` ve `arayuzde_cikarilan`:** isteğe bağlıdır. Verilirse PRISMA'ya arayüz kutusu eklenir ve *bulunan − arayüzde çıkarılan = indirilen* eşitliği denetlenir. Arayüzde uygulanan süzgecin kaydı indirilen dosyada bulunmaz; otomatik ölçütlerde yeniden sayılmaz.

**`mukerrer.oncelik`:** mükerrer grubunda kaydı tutulacak ve alan değerleri önce kullanılacak veri tabanı. Komut satırındaki `--oncelik` ile çelişirse betik durur.

**`surum`:** ölçüt değişince artırılır. `kararlar.jsonl` satırındaki `protokol_surumu` güncel sürümden farklıysa kayıt yeniden değerlendirme için işaretlenir.

**`insan_denetimi` ve `calistirma`:** planı ve kullanılan modeli belgeler. Örneklem büyüklükleri `karar_isle.py inceleme --denetim` ve `kor --oran` seçenekleriyle uygulanır.

---

## 3. Ölçüt yazma kuralları

- **İşlevsel tanım:** "Eğitim bağlamı" değil, "Katılımcılar örgün eğitimdeki K-12 öğrencileri veya bu öğrencilerle uygulama yapan öğretmenler" gibi gözlenebilir yaz.
- **Üç durumlu karar:** Her ölçüt için ✓, ✗ ve ? koşulunu ayrı yaz. ? koşulu yazılmamış ölçüt, başlık–özet aşamasında gereksiz hariç tutmaya yol açar.
- **Tek boyut:** Bir ölçüt tek bir şeyi sınar. "K-12 öğrencileri ve okuma becerisi" iki ölçüttür.
- **Aşamaya uygunluk:** Özetten karar verilemeyecek ölçütleri (ör. ölçme aracının güvenirliği) `tam_metin` aşamasına ata.
- **Hiyerarşi:** Hariç kodlarında sıra; otomatik/nesnel → katılımcı/bağlam → müdahale/kavram → çıktı → desen → (tam metin) veri yeterliliği/kalite. Bu sıra hem tutarlılığı hem de PRISMA'da tekrarsız sayımı sağlar.
- **Sorulara geri bağlama:** Her ölçüt `arastirma_sorulari[].olcutler` içinde en az bir kez geçmeli.
- **Bibliyometrik çalışmada:** Kavramsal ölçütler gevşek tutulur (amaç alanın haritasını çıkarmaktır); asıl ölçütler meta veri bütünlüğü, belge türü, tarih aralığı ve konu uygunluğudur. Tam metin aşaması çoğunlukla yoktur.

---

## 4. Örnek (kısaltılmış)

Başlık: "Üretken yapay zekânın K-12 okuma-yazma eğitiminde kullanımı: sistematik derleme"
Arama: `("generative AI" OR ChatGPT OR "large language model*") AND (reading OR writing OR literacy) AND (K-12 OR "primary school" OR "secondary school" OR "high school")`

| Kod | Bileşen | Dahil (✓) | Hariç (✗) | Belirsiz (?) | Aşama |
|---|---|---|---|---|---|
| D1 | Belge türü | Hakemli dergi makalesi | Bildiri, kitap, tez, derleme | Meta veride yok | otomatik |
| D2 | Dil | İngilizce veya Türkçe | Diğer diller | — | otomatik |
| D3 | Katılımcı (P) | K-12 öğrencileri/öğretmenleri | Yükseköğretim, yetişkin | Düzey belirtilmemiş | baslik_ozet |
| D4 | Müdahale (I) | ÜYZ okuma/yazma amacıyla kullanılmış | ÜYZ dışı yapay zekâ (ör. kural tabanlı ITS) | Aracın türü belirsiz | baslik_ozet |
| D5 | Çıktı (O) | Okuma/yazma performansı, süreci, algısı | Yalnızca kelime edinimi | — | tam_metin |
| D6 | Desen (S) | Birincil ampirik | Kuramsal, görüş, derleme | Desen özette yok | baslik_ozet |

Hariç hiyerarşisi: H1 (D1, otomatik) → H2 (D2, otomatik) → H3 (D6) → H4 (D3) → H5 (D4) → H6 (D5).
Not: D6 (desen) erken sıraya alındı çünkü özetten nesnel olarak belirlenebilir ve görüş yazılarını hızlı ayıklar.
