# Boston motor otomatik taslak yolu — deneysel

Bu çalışma, kilitli `motor/boston206*` dosyalarından bağımsızdır. Aynı
Boston görünümünün ayrı kopyasıyla kaynak, senaryo, görsel, Charon, altyazı ve
önizleme üretimini birleştirir. Yayın veya Drive kuyruğu yazmaz. Otomatik kaynak
alıntısı kontrolü, iddiaların doğru olduğunu ya da bir insanın inceleme yaptığını
kanıtlamaz. Üretilen sonuç yalnız taslaktır ve yayın öncesi izlenmelidir.

`--konu` yolunda Wikipedia sayfası getirilir, senaryo yalnız OpenRouter
`:free` modeliyle denenir; alıntılar kaynakta yoksa durur. Ücretsiz kota
biterse yalnız açık seçim ve ücret onayıyla Groq seçilebilir; sessiz ücretli
geçiş yapılmaz. İkinci seçenek
`--plan` ile açık bir editör planı almaktır. Her iki yolda sekiz görsel gerçek
Vision tarafından konuyla değerlendirilir. Puanlanmış orijinal görsel sabitlenir,
sonradan aynı URL tekrar indirilmez. Eksik/alakasız/tekrarlı görselde, kaynakta,
ses hizalamasında ya da sonda aşırı boşlukta çıktı yayınlanmaz. Charon tek
TTS isteğidir; başarısız çağrı otomatik tekrar edilmez. Ücretli olabilecek
sağlayıcılar ancak kullanıcı o iş için açıkça izin verdiyse çağrılır.

Elle tetiklenen workflow `.github/workflows/boston-auto-deneme.yml` izin
verilmeden çalışmaz. **Kod testleri gerçek sağlayıcı ve tam video doğrulamasının
yerine geçmez:** sağlayıcı erişimi, ücretleri, kota, kaynak doğruluğu, ekran
okunabilirliği ve son ürün ayrıca test edilmelidir. Eksik doğrulamayı başarılı
gibi göstermeyin. Canlı test yapılana kadar bu dosyayı deneme olarak tutun.

Bağımlılıklar: numpy, Pillow, soundfile, imageio-ffmpeg, faster-whisper;
çalışma esnasında indirilen Whisper modeli ve ilgili sağlayıcı erişimleri.
Mevcut ses/görsel API'lerinde kota ve ücret koşulları değişebilir. Ücretsiz
OpenRouter modelinin erişimi garanti değildir; 429 veya yoksa iş durur.
