# İnsan İncelemesi, Uyum ve Sonlandırma

`karar_isle.py` komutlarının ayrıntısı. Aşama 8'e geçmeden oku.

## 1. Üç ayrı insan işi

| İş | Komut | Kodlayıcı ne görür | Ne işe yarar |
|---|---|---|---|
| **Açık inceleme** | `inceleme`, sonra `isle` | YZ ön kararını, gerekçesini, güvenini | Belirsiz, düşük güvenli, sınırdaki kararları ve olası mükerrerleri kesinleştirir |
| **Rastgele denetim** | `inceleme --denetim N` | Aynı | İncelemeye seçilmeyen yüksek/orta güvenli kararların örneklemle denetimi |
| **Kör kodlama** | `kor`, sonra `isle --tur kor` | Yalnız künye, özet, anahtar sözcükler ve ölçütler | Bağımsız güvenirlik kanıtı |

İlk ikisinin uyum değeri "araştırmacının YZ kararlarını gözden geçirmesi"dir; bağımsız ve kör çift kodlama diye raporlanamaz.

## 2. Çalışma dizinindeki karar dosyaları

| Dosya | İçerik | Kim yazar |
|---|---|---|
| `kararlar.jsonl` | YZ ön kararları | Model |
| `on_kararlar_kilitli.jsonl` | İncelemeye sunulan ilk ön kararlar; uyum bunlarla hesaplanır | Betik |
| `insan_kararlari.jsonl` | Açık inceleme, denetim, kör kodlama ve uzlaşma kararları (kayıt, aşama, tür, kodlayıcı) | Betik, kullanıcının dosyasından |
| `mukerrer_kararlari.json` | İnsan mükerrer/özgün kararları | Betik ya da kullanıcı |
| `kor_orneklem.json`, `denetim_orneklemi.json` | Örneklem, evren, tabakalar, tohum | Betik |
| `toplu_onay.json` | Kim, ne zaman, hangi ön kararları onayladı | Betik |

Bu dosyaları elle düzenleme. Yeniden aktarılan aynı karar ikinci kez eklenmez.

## 3. Kararın kesinleşme sırası

Bir kayıt için geçerli karar şu sırayla belirlenir: uzlaşma kararı → açık inceleme kararı → toplu onaylı YZ ön kararı. Kayıt şu durumlarda kesinleşmez:

- olası mükerrer kararı verilmemiş;
- ön kararı Belirsiz, düşük güvenli, sınırda ya da kural sorunu var ve insan kararı yok;
- insan kararı Belirsiz;
- iki inceleyen farklı karar vermiş ve uzlaşma yok;
- kör kodlayıcının kararı nihai karardan farklı ve uzlaşma yok, ya da kör kodlama tamamlanmamış;
- tam metin bekleniyor;
- toplu onay alınmamış, ya da onaydan sonra ön karar değişmiş.

`karar_isle.py durum` bekleyen kayıtları nedenlerine göre sayar.

## 4. Karar iletme biçimleri

**XLSX:** `inceleme` ya da `kor` komutunun ürettiği dosya doldurulup geri verilir. Boş bırakılan satır "karar verilmedi" sayılır. `inceleyen` sütunu boşsa `--kodlayici` kullanılır.

**Metin listesi:** her satır `kayıt no – karar – hariç kodu – not`.

```
R0006 – Hariç – H5 – YZ yalnız gelecek önerisinde geçiyor
R0008 – Dahil – – Tam metin; s. 4: puanlama derin öğrenme modeliyle yapılmış
R0044 – Mükerrer – R0012 – aynı çalışmanın Scopus kaydı
```

- Not "Tam metin" sözcükleriyle başlarsa kararın dayanağı tam metin olarak kaydedilir.
- İnceleme sırasında kopya olduğu anlaşılan kayıt için karar `Mükerrer`, üçüncü alan kopyası olduğu kayıttır. Kayıt mükerrer sayısına geçer; tarama ve uyum sayımından çıkar.
- Tam metin aşamasının kararları için `--asama tam_metin` kullan (XLSX'teki `tam metin` satırları kendiliğinden tanınır).

**Aynı kişinin kararını değiştirmesi:** betik çelişkiyi hata olarak bildirir. Kullanıcı değişikliği doğrularsa `--guncelle` ile yinele; eski değer değişiklik kaydında kalır.

## 5. Kör kodlama ve uzlaşma

1. `kor --kodlayici K2 --oran 0.10` örneklemi çeker. İki bağımsız kodlayıcı aynı kayıtları kodlayacaksa ikinci dosyayı `--ayni-orneklem` ile üret. `--iptal` örneklemi kaldırır.
2. Kör dosyayı ve kılavuzu yalnız kodlayıcıya ver. Çalışma dizinini, ön raporu ya da inceleme dosyasını paylaşma.
3. Kararları `--tur kor` ile al. `durum` ve `uyusmazliklar` sayfası uyuşmayan kayıtları gösterir.
4. Uzlaşma görüşmesinden sonra yalnız uyuşmayan kayıtlar için `--tur uzlasma` ile karar ve gerekçe gir. Kodlayıcıların ilk kararları değişmez; bildirilen κ uzlaşmadan önceki değerdir.

## 6. Uyum değerlerini okuma ve raporlama

Her karşılaştırma için şunlar verilir: karşılaştırılan/istenen kayıt sayısı, çapraz tablo, yüzde uyum ve Cohen κ.

| Değer | Nasıl hesaplanır |
|---|---|
| Karar | Dahil / Hariç / Belirsiz; Belirsiz ayrı bir kategoridir |
| Yalnız kesin karar çiftleri | İki tarafın da Dahil ya da Hariç dediği kayıtlar; dışarıda kalan sayı yazılır |
| Karar + hariç kodu | Kesin çiftlerde Dahil, H1, H2… kategorileri |
| Hariç kodu | Yalnız iki tarafın da hariç tuttuğu kayıtlar |

κ = (pₒ − pₑ) / (1 − pₑ). İki taraf bütün kayıtlara aynı tek etiketi verdiyse pₑ = 1 olur ve κ **tanımsızdır**; yüzde uyum verilir, κ yerine "tanımsız" yazılır. Ön kararı Belirsiz olan kayıtlar için kesin çift oluşmaz; incelemenin çoğu Belirsiz kayıtlardan oluşuyorsa bu uyum değeri kodlama güvenirliğini göstermez.

Yöntem metninde her değer için hangi iki karar kaynağının karşılaştırıldığını, örneklemin nasıl seçildiğini ve n'yi yaz.
