# include-exclude

**Yapay zekâ destekli, insan denetimli literatür taraması için bir yapay zekâ becerisi.** [English](README.md)

`include-exclude`, Web of Science, Scopus, PubMed, ERIC ve benzeri veri tabanlarından indirdiğiniz kayıtları yazılı bir eleme protokolünden analize hazır nihai veri setine kadar taşır. Model karar önerir, kararı insan verir, bütün sayımı betikler yapar.

Beceri şu çalışma kapsamında geliştirilmiştir:

> Sarıtepeci, M. (2026). Mapping research on artificial intelligence in blended learning: A bibliometric analysis. *Instructional Technology and Lifelong Learning, 7*, 108–152. https://doi.org/10.52911/itall.2098703

Ürettiği veri dosyası, analiz becerisi [`bibliometric-auto`](https://github.com/mustafasaritepeci/bibliometric-auto-skill) için girdi olarak kullanılabilir.

## Ne yapar?

| Aşama | Kim | Çıktı |
|---|---|---|
| 0. Protokol: araştırma sorularına bağlı ölçütler, sıralı hariç kodları | Model hazırlar, araştırmacı onaylar | `protokol.json` |
| 1–3. İçe aktarma, mükerrer belirleme, meta veri süzgeçleri | Betikler | kalıcı numaralı kayıtlar, tarama paketleri |
| 4–6. Başlık–özet ve tam metin ön kodlaması: ölçüt ölçüt, kanıt ve güven düzeyiyle | Model | `kararlar.jsonl` |
| 7. Ön rapor | Betikler | PRISMA 2020 akış şemalı XLSX + HTML |
| 8. İnsan incelemesi: belirsiz ve düşük güvenli kararlar, olası mükerrerler, rastgele denetim, istenirse kör ikinci kodlayıcı | Araştırmacı(lar) | inceleme ve kör kodlama dosyaları |
| 9. Nihai kararlar, uyum, analiz dosyası | İnsan kararları geldikten sonra betikler | nihai XLSX + HTML, birleşik veri dosyası (CSV), alan sözlüğü |

- YZ ve insan kararları ayrı dosyalarda tutulur.
- Kararı kesinleşmemiş tek bir kayıt varken nihai rapor ve analiz dosyası üretilmez.
- Tek tek incelenmeyen ön kararlar ancak araştırmacının açık onayıyla kesinleşir ve raporda böyle yazar.

## Kurulum

Beceri bir yönerge dosyasından (`SKILL.md`), başvuru belgelerinden ve Python betiklerinden oluşur. ChatGPT, Claude, Gemini ve dosya okuyup kod çalıştırabilen diğer dil modellerinde kullanılabilir.

1. [Son sürümden](../../releases/latest) `include-exclude.skill` dosyasını indirin. Dosya bir ZIP arşividir; platformunuz `.zip` isterse uzantısını değiştirin.
2. Platform beceri (skill) yüklemeyi destekliyorsa dosyayı beceri olarak yükleyin. Desteklemiyorsa dosyayı sohbete ekleyin ve modelden `SKILL.md` içindeki yönergeleri izlemesini isteyin.

Kod çalıştırma açık olmalıdır. Gerekli Python paketleri `include-exclude/requirements.txt` dosyasındadır. Betikler tek başına da çalıştırılabilir (Python 3.9+).

## Kullanım

Modele çalışmanızın başlığını, amacını, araştırma sorularını ve arama dizelerini verin, indirdiğiniz dosyaları ekleyin:

> include-exclude becerisini kullan. Başlık, amaç, araştırma soruları ve arama dizelerim aşağıda. Önce protokolü hazırla; ekteki dosyaları ben onayladıktan sonra tara.

Ortak atıf ya da bibliyografik eşleşme analizi yapacaksanız WoS kayıtlarını *Plain text – Full Record and Cited References* biçiminde indirin.

## Lisans

MIT ([LICENSE](LICENSE)).
