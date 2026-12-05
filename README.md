# MUBIO Yönlendirme Botu
1. Dosyaları GitHub reposuna yükle.
2. Railway → New Project → Deploy from GitHub repo.
3. Variables sekmesine `.env.example` içindeki değerleri gir (BOT_TOKEN zorunlu, ADMIN_ID ticket için).
4. Start komutu Procfile'dan (`worker: python bot.py`) otomatik alınır. Bot web servisi değil worker'dır, port gerekmez.

## Süper Mod Paneli (verisi data.json)
- `ADMIN_ID` (ve isteğe bağlı `SUPER_IDS=id1,id2`) ana menüde **🛡 Süper Mod Paneli** butonunu görür.
- 🔘 Butonlar & Linkler: 8 butonun adı, metni ve linkleri (ekle/düzenle/sil) — Botlarımız dahil.
- 📢 Duyuru Yönetimi: duyuru ekle/sil; Duyurular sayfasında son 5 duyuru, paylaşan kişi ve tarihle görünür.
- ❓ SSS Yönetimi: soru ekle/sil. Her şey tek mesaj üzerinde düzenlenir.
- Kalıcılık: Railway'de bir **Volume** oluştur, mount path `/data`, değişken `DATA_DIR=/data`. Volume yoksa veriler redeploy'da varsayılana döner.

## Duyuruları grubun "Duyurular" konusunda paylaşma
- Botu grubuna **yönetici** yap (mesaj gönderme + **Konuları yönetme** yetkisi; konu/grup kapalıyken yazabilmesi için gerekli).
- Grupta **Duyurular** konusuna gir ve süper mod olarak `/duyurubagla` yaz. Hedef data.json'a kaydedilir.
- Panelden eklenen her duyuru hem botta görünür hem o konuya bot tarafından paylaşılır; sonuç panelde gösterilir.
- Alternatif: `ANNOUNCE_CHAT_ID` (-100…) ve `ANNOUNCE_TOPIC_ID` değişkenleri.

## Ticket sistemi (grup butonu → özel sohbet)
- Grupta **Ticket** konusuna gir, süper mod olarak `/ticketpanel` yaz: bot sabit (pinli) mesajı **🎫 Ticket Aç** butonuyla atar (botta pin yetkisi olmalı).
- Butona basan kişi botun özel sohbetine düşer, ticket otomatik açılır. Ana menüdeki **Ticket Oluştur** da aynı akışı açar.
- Kullanıcı mesaj/fotoğraf/dosya/ses yazdıkça süper modlara iletilir; süper mod ilgili mesaja **reply** yapınca yanıt kullanıcıya gider. Sohbet ticket kapanana kadar sürer.
- Kapatma: kullanıcı veya süper mod **🔒 Ticketı Kapat** butonuyla; karşı taraf bilgilendirilir. Kapalı ticketa reply atılamaz.
- Süper modlar botun özel sohbetinde en az bir kez /start yapmış olmalı (yoksa bildirim gelmez).
