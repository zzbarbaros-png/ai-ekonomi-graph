# AI–Ekonomi Graph

Ekonomi, yapay zekâ ve turizm haberlerini Dünya/Türkiye kapsamıyla, tamamen Türkçe gösteren, koyu temalı etkileşimli graph.

## Akış ve güvenli yapılandırma

- Aday başlıklar Google News RSS’in Türkçe sürümünden alınır (dünya haberleri de Türkçe kaynaklardan gelir). Turizm haberleri doğrudan turizmlog.com ana sayfasındaki haberlerden okunur; içerik ve yayın zamanı haber kaynağında kalır, her kart kaynağa bağlanır.
- `TYPESAFE_API_KEY` secret'ı varsa TypeSafe Jev her adayı değerlendirir; yalnızca `noul` olasılığı en az `0.70` olanlar `news.json` içine yazılır.
- Secret yoksa basit bir anahtar sözcük filtresi kullanılır (reklam/sponsorlu başlıklar elenir). Böylece site anahtar olmadan da haber gösterir; sayfada seçim yöntemi yazar.
- TypeSafe API anahtarı yalnızca GitHub Actions’ın `TYPESAFE_API_KEY` repository secret’ında tutulmalıdır. Anahtarı HTML’e, JSON’a, commit’e veya bu README’ye koymayın.
- Anahtar tanımlıysa ama TypeSafe yanıtı geçersizse iş akışı hata verir ve eski `news.json` yerinde kalır.
- Aday haber bulunmadığında boş, zaman damgalı snapshot yazılır; TypeSafe’in çağrıldığı iddia edilmez.

## Yayına alma (ilk kez)

1. **Siteyi aç:** GitHub'da depoya git → **Settings → Pages**. *Build and deployment* altında **Source: GitHub Actions** seç. (`Deploy site to GitHub Pages` iş akışı siteyi her güncellemede kendisi yayınlar.)
2. 1–2 dakika bekle. Aynı sayfanın üstünde adres çıkar: `https://zzbarbaros-png.github.io/ai-ekonomi-graph/`
3. **Haberleri ilk kez çek:** **Actions** sekmesi → solda **Refresh and select news** → **Run workflow** → **Run workflow**. Yeşil tik çıkınca `news.json` güncellenir, site birkaç dakika içinde haberleri gösterir.
4. Sonrasında haberler GitHub Actions ile 6 saatte bir kendiliğinden yenilenir (`17 */6 * * *`, UTC).

İsteğe bağlı: TypeSafe ile daha iyi seçim için **Settings → Secrets and variables → Actions → New repository secret** yolundan `TYPESAFE_API_KEY` adında secret ekle. Anahtarı koda, sohbete veya bu README'ye yapıştırma.

## Doğruluk sınırları

TypeSafe seçimi editoryal uygunluk filtresidir; haberin doğruluğunu bağımsız olarak teyit etmez. Haber başlığı, yayın zamanı ve kaynak bilgisini özgün haberde kontrol edin. Kesişen tema etiketleri başlıklardaki anahtar sözcüklerden çıkarılır; nedensellik veya yatırım tavsiyesi değildir.
