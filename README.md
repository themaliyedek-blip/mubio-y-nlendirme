# MUBIO Yönlendirme Botu
1. Dosyaları GitHub reposuna yükle.
2. Railway → New Project → Deploy from GitHub repo.
3. Variables sekmesine `.env.example` içindeki değerleri gir (BOT_TOKEN zorunlu, ADMIN_ID ticket için).
4. Start komutu Procfile'dan (`worker: python bot.py`) otomatik alınır. Bot web servisi değil worker'dır, port gerekmez.
Ticket yanıtı: admin, bota düşen ticket mesajına reply yapar → kullanıcıya iletilir.
