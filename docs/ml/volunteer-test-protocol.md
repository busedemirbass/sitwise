# SitWise Gönüllü Test Protokolü (SW-049)

Bu belge, SitWise sisteminin gönüllü kullanıcılarla yapılacak değerlendirme oturumlarının standart akışını tanımlar: **açık rıza**, **kayıt modu (10 dk)**, **serbest kullanım**, **SUS (System Usability Scale) anketi** ve **danışman onay kaydı**.

> [!IMPORTANT]
> **Gizlilik kuralı:** Oturum boyunca kamera kareleri veya video dosyaları diske yazılmaz, sunucuya gönderilmez. Yalnızca sayısal özetler, anonim kişi kodu (`P01`, `P02`, ...) ve anket puanları kaydedilir.

## 1. Katılımcı Profili ve Rıza (Ön Koşul)

1. Katılımcı, bilgisayar başında çalışan gönüllü bir öğrencidir / kullanıcıdır (hedef: en az 5–10 gönüllü).
2. Oturum başlamadan önce [consent-form.md](consent-form.md) katılımcıya okutulur ve imzalatılır.
3. İmzalı kâğıt fiziksel olarak ekipte kalır; repoya yüklenmez.
4. Katılımcıya isim yerine anonim bir kod atanır (ör. `P01`).
5. Katılımcı dilediği anda testi durdurabilir; vazgeçerse o oturuma ait CSV/veritabanı kayıtları silinir.

## 2. Faz 1 — Kayıt Modu (Yaklaşık 10 Dakika)

Bu fazda [protocol.md](protocol.md) (SW-070) akışı uygulanır:

| Adım | Eylem | Süre | Etiket (`label`) |
| --- | --- | --- | --- |
| 1 | Dik oturup ekrana bakma (kalibrasyon) | 5 sn | `kalibrasyon` |
| 2 | Dik oturarak yazma / okuma | 60 sn | `dik` |
| 3 | Başı öne eğme | 45 sn | `one_egik` |
| 4 | Kambur oturma ve omuzları düşürme | 45 sn | `kambur` |
| 5 | Sağa, ardından sola yaslanma | 30 + 30 sn | `yana_yatik` |
| 6 | Cetvelle 40 cm, 60 cm, 80 cm mesafe | 20 + 20 + 20 sn | `mesafe_cm` |
| 7 | Komut olmadan serbest çalışma | 3 dk | `serbest` |

- Çıktı: Yerel `PXX_S01_YYYY-MM-DD.csv` dosyası (görüntü içermez, repoya konmaz).

## 3. Faz 2 — Serbest Kullanım (15–20 Dakika)

Kayıt modundan sonra katılımcıdan SitWise masaüstü uygulamasını açık bırakarak kendi günlük işini (okuma, kodlama, belge inceleme) yapması istenir.

- Uygulama canlı olarak duruş ve göz kırpma durumunu izler.
- Uyarı geldiğinde katılımcı, uyarının gereksiz olduğunu düşünüyorsa **"Yanlış uyarı"** (`POST /api/v1/feedback` / `is_false: true`) düğmesine basar.
- Ölçülen çıktılar:
  - Toplam uyarı sayısı ve yanlış uyarı oranı
  - 3 yanlış uyarı sonrasında öğrenen eşik (`SW-046`) kaymasının tetiklenip tetiklenmediği
  - Günlük özet skoru (`SW-038`)

## 4. Faz 3 — SUS (System Usability Scale) Anketi

Serbest kullanım sonunda katılımcıya 10 soruluk standart SUS anketi (Brooke, 1996) uygulanır. Her madde **1 (Kesinlikle katılmıyorum)** ile **5 (Kesinlikle katılıyorum)** arasında puanlanır:

1. SitWise'ı sık sık kullanmak isteyeceğimi düşünüyorum.
2. Uygulamayı gereksiz yere karmaşık buldum.
3. Uygulamanın kullanımının kolay olduğunu düşündüm.
4. Bu uygulamayı kullanabilmek için teknik bir kişinin desteğine ihtiyaç duyacağımı düşünüyorum.
5. Uygulamadaki çeşitli işlevlerin iyi bütünleştirildiğini gördüm.
6. Uygulamada çok fazla tutarsızlık olduğunu düşündüm.
7. Çoğu insanın bu uygulamayı çok hızlı öğreneceğini hayal ediyorum.
8. Uygulamayı kullanmayı oldukça zahmetli/hantal buldum.
9. Uygulamayı kullanırken kendimi çok güvende hissettim.
10. Bu uygulamaya başlamadan önce çok şey öğrenmem gerekti.

### Puanlama

- Tek numaralı maddeler (1, 3, 5, 7, 9): `puan - 1`
- Çift numaralı maddeler (2, 4, 6, 8, 10): `5 - puan`
- Toplam SUS skoru: `(tüm katkıların toplamı) * 2.5` → `[0, 100]` aralığı (`ml/sus_score.py` ile otomatik hesaplanır).
- Başarı hedefi: Ortalama SUS skoru `>= 68`.

## 5. Danışman Onay Kaydı

| Alan | Değer |
| --- | --- |
| Danışman | Arş. Gör. Dr. Ahmet Cahit Yaşa |
| İncelenen belgeler | `consent-form.md`, `protocol.md`, `volunteer-test-protocol.md` |
| Durum | Onay / revizyon kaydı toplantı notuna işlenir |
