import logging
import os
import re
from datetime import datetime

from telegram import InlineKeyboardButton as Btn, InlineKeyboardMarkup as Markup, Update
from telegram.constants import ParseMode
from telegram.error import BadRequest
from telegram.ext import (Application, CallbackQueryHandler, CommandHandler,
                          ContextTypes, MessageHandler, filters)

logging.basicConfig(format="%(asctime)s %(levelname)s %(name)s: %(message)s", level=logging.INFO)
log = logging.getLogger("mubio")

# ---------- AYARLAR (Railway > Variables) ----------
TOKEN = os.environ["BOT_TOKEN"]
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))  # ticketların düşeceği Telegram ID
WEBSITE_URL = os.getenv("WEBSITE_URL", "https://mubio.com")
GROUP_URL = os.getenv("GROUP_URL", "https://t.me/mubio")
SUPPORT_URL = os.getenv("SUPPORT_URL", "https://t.me/mubio_destek")
ANNOUNCE_URL = os.getenv("ANNOUNCE_URL", "https://t.me/mubio_duyuru")
# Format: "Bot Adı|https://t.me/bot1;Diğer Bot|https://t.me/bot2"
BOTS = os.getenv("BOTS", "MUBIO Ana Bot|https://t.me/mubio_bot")

BRAND = "✦ <b>MUBIO</b>"
LINE = "━━━━━━━━━━━━━━"

def page(title: str, body: str) -> str:
    return f"{BRAND}\n{LINE}\n<b>{title}</b>\n\n{body}"

FAQ = [
    ("MUBIO nedir?", "MUBIO; bot, web ve topluluk hizmetlerini tek çatı altında sunan bir platformdur."),
    ("Nasıl destek alırım?", "Ana menüden <b>Destek Merkezi</b>'ne girebilir veya <b>Ticket Oluştur</b> ile talebinizi iletebilirsiniz."),
    ("Ticket'a ne zaman dönüş yapılır?", "Talepler sırayla incelenir; yanıt size bu bot üzerinden iletilir."),
    ("Hizmetler ücretli mi?", "Hizmet detayları için web sitemizi ziyaret edebilir veya destek ekibine yazabilirsiniz."),
]

def back_row():
    return [Btn("🏠 Ana Menü", callback_data="menu")]

def main_menu():
    return Markup([
        [Btn("🌐 Web Sitemiz", callback_data="web"), Btn("🤖 Botlarımız", callback_data="bots")],
        [Btn("👥 Telegram Grubumuz", callback_data="group"), Btn("🛠 Destek Merkezi", callback_data="support")],
        [Btn("🎫 Ticket Oluştur", callback_data="ticket"), Btn("📢 Duyurular", callback_data="news")],
        [Btn("ℹ️ Hakkımızda", callback_data="about"), Btn("❓ Sıkça Sorulan Sorular", callback_data="faq")],
    ])

def welcome(name: str) -> str:
    return page(f"Hoş geldin, {name}!",
                "MUBIO resmi yönlendirme botuna hoş geldin.\n"
                "Aşağıdaki menüden ihtiyacın olan bölüme hızlıca ulaşabilirsin 👇")

# ---------- SAYFALAR: callback -> (metin, klavye) ----------
def get_page(key: str):
    if key == "web":
        return page("🌐 Web Sitemiz", "Resmi web sitemizi ziyaret ederek tüm hizmetlerimizi inceleyebilirsin."), \
            Markup([[Btn("🌐 Siteye Git", url=WEBSITE_URL)], back_row()])
    if key == "group":
        return page("👥 Telegram Grubumuz", "Topluluğumuza katıl, duyuruları ve sohbeti kaçırma."), \
            Markup([[Btn("👥 Gruba Katıl", url=GROUP_URL)], back_row()])
    if key == "support":
        return page("🛠 Destek Merkezi", "Sorun mu yaşıyorsun? Destek ekibimize ulaşabilir veya ticket oluşturabilirsin."), \
            Markup([[Btn("💬 Destek Ekibi", url=SUPPORT_URL)],
                    [Btn("🎫 Ticket Oluştur", callback_data="ticket")], back_row()])
    if key == "news":
        return page("📢 Duyurular", "Güncel duyuru ve yenilikler için resmi kanalımızı takip et."), \
            Markup([[Btn("📢 Kanala Git", url=ANNOUNCE_URL)], back_row()])
    if key == "about":
        return page("ℹ️ Hakkımızda",
                    "MUBIO; kullanıcılarına hızlı, güvenilir ve modern dijital çözümler sunar.\n\n"
                    "🔹 Güvenilir altyapı\n🔹 Hızlı destek\n🔹 Aktif topluluk"), Markup([back_row()])
    if key == "bots":
        rows = []
        for item in filter(None, (b.strip() for b in BOTS.split(";"))):
            if "|" in item:
                n, u = item.split("|", 1)
                rows.append([Btn(f"🤖 {n.strip()}", url=u.strip())])
        rows.append(back_row())
        return page("🤖 Botlarımız", "Resmi botlarımıza aşağıdan ulaşabilirsin."), Markup(rows)
    if key == "faq":
        rows = [[Btn(f"❓ {q}", callback_data=f"faq:{i}")] for i, (q, _) in enumerate(FAQ)]
        rows.append(back_row())
        return page("❓ Sıkça Sorulan Sorular", "Bir soru seç:"), Markup(rows)
    if key.startswith("faq:"):
        q, a = FAQ[int(key.split(":")[1])]
        return page(f"❓ {q}", a), Markup([[Btn("⬅️ Sorulara Dön", callback_data="faq")], back_row()])
    if key == "ticket":
        return page("🎫 Ticket Oluştur",
                    "Sorununu veya talebini <b>tek mesaj</b> halinde şimdi yaz ve gönder.\n"
                    "İptal etmek için aşağıdaki butonu kullan."), \
            Markup([[Btn("❌ İptal", callback_data="cancel")]])
    return welcome("Kullanıcı"), main_menu()

# ---------- HANDLERS ----------
async def edit(q, text, markup):
    try:
        await q.edit_message_text(text, parse_mode=ParseMode.HTML, reply_markup=markup,
                                  disable_web_page_preview=True)
    except BadRequest as e:
        if "not modified" not in str(e).lower():
            raise

async def start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    ctx.user_data.pop("ticket", None)
    await update.message.reply_text(welcome(update.effective_user.first_name or "Dostum"),
                                    parse_mode=ParseMode.HTML, reply_markup=main_menu())

async def on_button(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    key = q.data
    if key in ("menu", "cancel"):
        ctx.user_data.pop("ticket", None)
        await edit(q, welcome(q.from_user.first_name or "Dostum"), main_menu())
        return
    if key == "ticket":
        ctx.user_data["ticket"] = True
    else:
        ctx.user_data.pop("ticket", None)
    text, markup = get_page(key)
    await edit(q, text, markup)

async def on_text(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    msg, user = update.message, update.effective_user
    # Admin cevabı: ticket mesajına reply -> kullanıcıya iletilir
    if user.id == ADMIN_ID and msg.reply_to_message:
        m = re.search(r"UID:(\d+)", msg.reply_to_message.text or "")
        if m:
            try:
                await ctx.bot.send_message(int(m.group(1)),
                    page("🎫 Destek Yanıtı", msg.text), parse_mode=ParseMode.HTML)
                await msg.reply_text("✅ Yanıt iletildi.")
            except Exception as e:
                await msg.reply_text(f"⚠️ Gönderilemedi: {e}")
            return
    if ctx.user_data.get("ticket"):
        ctx.user_data.pop("ticket", None)
        tid = datetime.utcnow().strftime("%d%H%M%S")
        if ADMIN_ID:
            uname = f"@{user.username}" if user.username else "-"
            await ctx.bot.send_message(ADMIN_ID,
                f"🎫 Yeni Ticket #{tid}\n👤 {user.full_name} ({uname})\nUID:{user.id}\n\n{msg.text}\n\n"
                "↩️ Yanıtlamak için bu mesaja reply yap.")
        await msg.reply_text(page("✅ Ticket Alındı",
            f"Talebin <b>#{tid}</b> numarasıyla iletildi. En kısa sürede dönüş yapılacak."),
            parse_mode=ParseMode.HTML, reply_markup=Markup([back_row()]))
        return
    await msg.reply_text(welcome(user.first_name or "Dostum"), parse_mode=ParseMode.HTML,
                         reply_markup=main_menu())

async def on_error(update, ctx: ContextTypes.DEFAULT_TYPE):
    log.error("Hata:", exc_info=ctx.error)

def main():
    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(on_button))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND & filters.ChatType.PRIVATE, on_text))
    app.add_error_handler(on_error)
    log.info("MUBIO bot başlatıldı.")
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()
