# Çerçeveler, Hariç Kodları ve Çalışma Türüne Özgü Kurallar

## İçindekiler
1. Uygunluk çerçeveleri ve seçim kuralı
2. Çalışma türüne özgü kurallar
3. Hazır hariç kodu havuzu
4. Sık karşılaşılan sınır durumları
5. Mükerrer kayıtlarla ilgili özel durumlar

---

## 1. Uygunluk çerçeveleri

| Çerçeve | Bileşenler | Ne zaman |
|---|---|---|
| **PICOS** | Katılımcı, Müdahale, Karşılaştırma, Çıktı, Desen | Etki/etkililik soruları; sistematik derleme ve meta-analiz |
| **PCC** | Katılımcı, Kavram, Bağlam | Kapsam derlemesi; "neler yapılmış, nasıl dağılıyor" soruları |
| **SPIDER** | Örneklem, İlgi olgusu, Desen, Değerlendirme, Araştırma türü | Nitel ve karma yöntemli deneyim/algı soruları |
| **PEO** | Katılımcı, Maruz kalma, Çıktı | İlişki/etken soruları, gözlemsel çalışmalar |
| **Bibliyometrik kapsam** | Konu uygunluğu, Belge türü, Dil, Zaman aralığı, Meta veri bütünlüğü | Performans analizi, bilim haritalama, ortak yazarlık/atıf ağları |

Seçim kuralı: Araştırma sorularının çoğunluğu "etkisi nedir / fark var mı" diyorsa PICOS; "hangi … kullanılmış, nasıl dağılıyor" diyorsa PCC; "nasıl deneyimleniyor / algılanıyor" diyorsa SPIDER; "yayın eğilimi, ağlar, kümeler" diyorsa bibliyometrik kapsam. Karışık sorularda baskın soruyu esas al, diğer bileşenleri ek ölçüt olarak ekle.

## 2. Çalışma türüne özgü kurallar

### Bibliyometrik analiz
- Eleme genellikle meta veri ve başlık–özet düzeyinde biter; `tam_metin_asamasi: false`. Belirsiz kayıtlar tam metinle çözülecekse `"secici"` kullanılır.
- Konu uygunluğu ölçütü kapsayıcıdır: kayıt konunun **ana odağı** değilse ama konuyu esaslı biçimde ele alıyorsa Dahil.
- Ağ analizleri için meta veri bütünlüğü önemlidir: yazar, kurum, kaynakça (CR) alanları boş kayıtlar hariç tutulmaz; doluluk oranı alan sözlüğünde raporlanır.
- Tek veri tabanı (yalnızca WoS ya da yalnızca Scopus) kullanılıyorsa mükerrer aşaması yine çalıştırılır (aynı veri tabanında da mükerrer olabilir).
- WoS ve Scopus birleştirilecekse hangi kaydın tutulacağı protokolde yazılır; atıf sayıları ve kaynakçalar ayrı sütunlarda kalır, tamamlanan alanlar `merge_note`ta izlenir.
- Derleme makaleleri de alanın yayınıdır; belge türü ölçütünde sistematik derlemedeki "derleme → Hariç" kuralı kendiliğinden uygulanmaz.
- Arama gürültüsünün üç yaygın kaynağı vardır; ölçütün Hariç koşulunda bunları açıkça yaz: (1) terim yalnız veri tabanının dizin terimlerinde, (2) terim yalnız yayıncının telif notunda (ör. "AI training"), (3) terim yalnız bağlam, öneri ya da gelecek araştırma cümlesinde.
- Raporlamada PRISMA akışı uyarlanmış biçimde kullanılır; "tam metin" kutuları yerine "meta veri uygunluğu" adı kullanılabilir.

### Sistematik derleme
- İki aşamalı eleme zorunludur (başlık–özet, tam metin).
- Kalite/risk değerlendirmesi elemeden ayrıdır; protokolde açık eşik yoksa hariç tutma nedeni olamaz.
- Tam metin hariç nedenleri PRISMA'da ayrı ayrı sayılarak raporlanır.

### Kapsam derlemesi
- Ölçütler sistematik derlemeden daha geniş tutulur; desen ölçütü çoğu zaman tüm türleri kapsar (gri literatür dahil olabilir).
- Kalite değerlendirmesi genellikle yapılmaz.

### Meta-analiz
- Tam metin sonrası ek kontrol: etki büyüklüğü hesaplanabilirliği (`nicel_veri`).
- Bağımlılık: aynı örneklemden birden fazla yayın `bagimli_kayit` ile bağlanır; hangisinin analize gireceği kuralı protokolde yazılır (en büyük örneklem, en eksiksiz veri vb.).
- Karşılaştırma koşulu zorunluysa (C) ölçüt olarak yazılır ve tek grup ön test–son test desenleri için ayrı karar kuralı belirlenir.
- PRISMA'da "nitel sentezde" ve "nicel sentezde (meta-analiz)" sayıları ayrı verilir.

## 3. Hazır hariç kodu havuzu

Protokolü kurarken bu havuzdan seç, gerekirse uyarlayıp yeniden numaralandır. Önerilen sıra korunmalıdır.

| Önerilen sıra | Kısa ad | Tipik ölçüt | Otomatik olabilir mi |
|---|---|---|---|
| 1 | Belge türü uygun değil | Belge türü | Evet |
| 2 | Dil uygun değil | Dil | Evet |
| 3 | Tarih aralığı dışında | Yayın yılı | Evet |
| 4 | Geri çekilmiş yayın | Durum | Evet (meta veride belirtilmişse) |
| 5 | Birincil ampirik çalışma değil | Desen | Hayır |
| 6 | Konu/kavram kapsam dışı | Kavram / I | Hayır |
| 7 | Katılımcı/örneklem kapsam dışı | P | Hayır |
| 8 | Bağlam kapsam dışı | Bağlam | Hayır |
| 9 | Çıktı/değişken kapsam dışı | O | Hayır |
| 10 | Karşılaştırma koşulu yok/uygun değil | C | Hayır |
| 11 | Tam metne erişilemedi | — | Hayır (karar: Erişilemedi) |
| 12 | Yetersiz raporlama / nicel veri yetersiz | Veri | Hayır |
| 13 | Aynı örneklemin tekrar raporu | Bağımlılık | Hayır |
| 14 | Kalite eşiğinin altında | Kalite | Hayır (yalnızca protokolde tanımlıysa) |

## 4. Sık karşılaşılan sınır durumları

| Durum | Önerilen kural |
|---|---|
| Özet yok | Başlık + anahtar sözcük açıkça kapsam dışı değilse Belirsiz → tam metin |
| Karma örneklem (ör. lise ve üniversite) | Kapsamdaki alt grubun verisi ayrı raporlanıyorsa Dahil; değilse protokolde eşik yaz (ör. %50'den fazlası kapsamda) |
| Derleme makalesi | Birincil ampirik çalışma arayan derlemede Hariç; bibliyometrikte belge türü ölçütüne göre. Hariç tutulursa kaynakçası geriye doğru tarama (snowballing) için not edilir |
| Protokol / çalışma planı | Birincil veri yoksa Hariç (desen) |
| Aynı veri setinden iki yayın | Mükerrer değil; meta-analizde bağımlı kayıt, derlemede ikisi de dahil olabilir, notla |
| Erken görünüm (early access) | Dergi makalesi sayılır |
| Konferans bildirisi + genişletilmiş dergi sürümü | Kural olarak mükerrer değil; olası mükerrer olarak insana gider. Tek kayıt sayılırsa karar ve gerekçesi değişiklik kaydına yazılır |
| Erratum / düzeltme | Hariç (belge türü) ve ilgili makaleyle ilişkilendirilir |
| Geri çekilmiş makale | Hariç; geri çekilme bildirimi kanıt olarak yazılır |

## 5. Mükerrer kayıtlarla ilgili özel durumlar

- DOI biçim farkları (`10.1000/ABC` ve `https://doi.org/10.1000/abc`) normalleştirmeyle eşleşir.
- Bazı veri tabanları DOI'ye ek karakter ekler (sonda nokta, `[doi]` etiketi); betik bunları temizler.
- Başlıktaki alt başlık ayracı (`:` ya da `—`), HTML etiketleri, büyük/küçük harf ve aksan farkları normalleştirmede yok sayılır.
- Türkçe ve İngilizce başlıklı aynı makale (çift dilli dergiler) DOI ile eşleşir; DOI yoksa olası mükerrer bile çıkmayabilir. Yazar + yıl + dergi aynıysa çifti kullanıcıya bildir; onaylarsa `mukerrer_kararlari.json` ile işle.
- Scopus'un köşeli ayraçta verdiği başlık çevirisi (`Özgün başlık [Çeviri]`) ayrı ayrı da karşılaştırılır; eşleşirse olası mükerrer olur.
- Bir DOI'nin çok sayıda kayda atandığı durumlarda (bildiri kitabı DOI'si) başlıklar farklı olduğu için otomatik birleştirme yapılmaz.
- Aynı yazarların aynı yıldaki benzer başlıklı farklı çalışmaları bulanık eşleşmede yakalanabilir: bu yüzden bulanık eşleşmeler asla otomatik ayıklanmaz.
