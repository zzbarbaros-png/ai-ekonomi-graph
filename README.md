# AI–Ekonomi Graph

Ekonomi ve yapay zekâ haberlerini Dünya/Türkiye kapsamıyla gösteren, koyu temalı etkileşimli graph.

## Akış ve güvenli yapılandırma

- Aday başlıklar Google News RSS’den alınır; içerik ve yayın zamanı haber kaynağında kalır, her kart kaynağa bağlanır.
- TypeSafe Jev her adayı uygunluk açısından değerlendirir. Yalnızca `noul` olasılığı en az `0.70` olanlar `news.json` içine yazılır.
- TypeSafe API anahtarı yalnızca GitHub Actions’ın `TYPESAFE_API_KEY` repository secret’ında tutulmalıdır. Anahtarı HTML’e, JSON’a, commit’e veya bu README’ye koymayın.
- Anahtar eksikse veya TypeSafe yanıtı geçersizse iş akışı hata verir ve seçilmemiş başlıkları yayımlamaz.
- Aday haber bulunmadığında boş, zaman damgalı snapshot yazılır; TypeSafe’in çağrıldığı iddia edilmez.

## İlk kurulum

1. GitHub deposunda **Settings → Secrets and variables → Actions → New repository secret** yolundan `TYPESAFE_API_KEY` adında secret oluşturun. Değer alanına TypeSafe API anahtarını doğrudan GitHub’a girin; sohbet veya kaynak koduna yapıştırmayın.
2. **Actions → Refresh and select news → Run workflow** ile ilk yenilemeyi elle başlatın. Çalıştırmanın yeşil tamamlandığını ve `news.json` commit’ini kontrol edin.
3. **Settings → Pages → Build and deployment → Deploy from a branch** seçin; dal `main`, klasör `/` olsun.
4. Zamanlanmış yenileme GitHub Actions tarafından altı saatte bir denenir (`17 */6 * * *`, UTC).

## Doğruluk sınırları

TypeSafe seçimi editoryal uygunluk filtresidir; haberin doğruluğunu bağımsız olarak teyit etmez. Haber başlığı, yayın zamanı ve kaynak bilgisini özgün haberde kontrol edin. Kesişen tema etiketleri başlıklardaki anahtar sözcüklerden çıkarılır; nedensellik veya yatırım tavsiyesi değildir.
