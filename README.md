# AI–Ekonomi Graph

Ekonomi, yapay zekâ ve turizm haberlerini Dünya/Türkiye kapsamıyla, tamamen Türkçe gösteren, koyu temalı etkileşimli graph.

## Akış ve güvenli yapılandırma

- Aday başlıklar Google News RSS’in Türkçe sürümünden alınır (dünya haberleri de Türkçe kaynaklardan gelir). Turizm haberleri doğrudan turizmlog.com ana sayfasındaki haberlerden okunur; içerik ve yayın zamanı haber kaynağında kalır, her kart kaynağa bağlanır.
- `TYPESAFE_API_KEY` secret'ı varsa TypeSafe Jev her adayı değerlendirir; yalnızca `noul` olasılığı en az `0.70` olanlar `news.json` içine yazılır.
- Secret yoksa basit bir anahtar sözcük filtresi kullanılır (reklam/sponsorlu başlıklar elenir). Böylece site anahtar olmadan da haber gösterir; sayfada seçim yöntemi yazar.
- TypeSafe API anahtarı yalnızca GitHub Actions’ın `TYPESAFE_API_KEY` repository secret’ında tutulmalıdır. Anahtarı HTML’e, JSON’a, commit’e veya bu README’ye koymayın.
- Anahtar tanımlıysa ama TypeSafe yanıtı geçersizse iş akışı hata verir ve eski `news.json` yerinde kalır.
- Aday haber bulunmadığında boş, zaman damgalı snapshot yazılır; TypeSafe’in çağrıldığı iddia edilmez.
- Google News `429` veya geçici bir ağ hatası verirse aynı istek artan aralıklarla yeniden denenir. Denemeler de başarısız olursa betik hata ile çıkar ve eski `news.json` yerinde kalır.
- turizmlog.com yavaşsa makale okuması 120 saniye ile sınırlıdır; o ana kadar okunan turizm haberleri diğer başlıklarla birlikte yazılır.

## Yerelde çalıştırma

Python 3.11 veya üzeri yeter. Üçüncü parti paket yoktur.

```bash
git clone https://github.com/zzbarbaros-png/ai-ekonomi-graph.git
cd ai-ekonomi-graph
python3 -m unittest test_refresh_news.py
python3 refresh_news.py
python3 -m http.server 8000
```

Tarayıcıda `http://127.0.0.1:8000` adresini açın. `refresh_news.py` son 7 günün adaylarını çekip `news.json` dosyasını yeniden yazar. İsteğe bağlı TypeSafe seçimi için `.env.example` dosyasını `.env` yapıp `TYPESAFE_API_KEY` değerini doldurun. Betik `.env` dosyasını okur ve hâlihazırda tanımlı bir ortam değişkeninin üzerine yazmaz. Anahtar yoksa anahtar sözcük filtresi kullanılır. `.env` commit edilmez.

## Yayına alma (ilk kez)

1. **Siteyi aç:** GitHub'da depoya git → **Settings → Pages**. *Build and deployment* altında **Source: GitHub Actions** seç. (`Deploy site to GitHub Pages` iş akışı siteyi her güncellemede kendisi yayınlar.)
2. 1–2 dakika bekle. Aynı sayfanın üstünde adres çıkar: `https://zzbarbaros-png.github.io/ai-ekonomi-graph/`
3. **Haberleri ilk kez çek:** **Actions** sekmesi → solda **Refresh and select news** → **Run workflow** → **Run workflow**. Yeşil tik çıkınca `news.json` güncellenir, site birkaç dakika içinde haberleri gösterir.
4. Sonrasında haberler GitHub Actions ile 6 saatte bir kendiliğinden yenilenir (`17 */6 * * *`, UTC).

İsteğe bağlı: TypeSafe ile daha iyi seçim için **Settings → Secrets and variables → Actions → New repository secret** yolundan `TYPESAFE_API_KEY` adında secret ekle. Anahtarı koda, sohbete veya bu README'ye yapıştırma.

## Doğruluk sınırları

TypeSafe seçimi editoryal uygunluk filtresidir; haberin doğruluğunu bağımsız olarak teyit etmez. Haber başlığı, yayın zamanı ve kaynak bilgisini özgün haberde kontrol edin. Kesişen tema etiketleri başlıklardaki anahtar sözcüklerden çıkarılır; nedensellik veya yatırım tavsiyesi değildir.
