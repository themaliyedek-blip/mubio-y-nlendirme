import html
import json
import logging
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from telegram import InlineKeyboardButton as Btn, InlineKeyboardMarkup as Markup, Update
from telegram.constants import ParseMode
from telegram.error import BadRequest
from telegram.ext import (Application, CallbackQueryHandler, CommandHandler,
                          ContextTypes, MessageHandler, filters)

logging.basicConfig(format="%(asctime)s %(levelname)s %(name)s: %(message)s", level=logging.INFO)
log = logging.getLogger("mubio")

# ---------- AYARLAR (Railway > Variables) ----------
TOKEN = os.environ["BOT_TOKEN"]
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))  # ticketlar + süper mod
SUPER_IDS = {ADMIN_ID} | {int(x) for x in os.getenv("SUPER_IDS", "").replace(" ", "").split(",") if x.isdigit()}
SUPER_IDS.discard(0)
WEBSITE_URL = os.getenv("WEBSITE_URL", "https://mubio.com")
GROUP_URL = os.getenv("GROUP_URL", "https://t.me/mubio")
SUPPORT_URL = os.getenv("SUPPORT_URL", "https://t.me/mubio_destek")
ANNOUNCE_URL = os.getenv("ANNOUNCE_URL", "https://t.me/mubio_duyuru")
BOTS = os.getenv("BOTS", "MUBIO Ana Bot|https://t.me/mubio_bot")  # "Ad|url;Ad|url" (ilk kurulum)
# Railway'de Volume bağla (/data) ve DATA_DIR=/data yap; yoksa redeploy'da değişiklikler sıfırlanır.
DATA_FILE = Path(os.getenv("DATA_DIR", ".")) / "data.json"
TZ = timezone(timedelta(hours=3))
# Duyuruların da paylaşılacağı grup/konu (isteğe bağlı; asıl yöntem: konu içinde /duyurubagla)
ENV_CHAT_ID = os.getenv("ANNOUNCE_CHAT_ID", "").strip()
ENV_TOPIC_ID = os.getenv("ANNOUNCE_TOPIC_ID", "").strip()

BRAND = "✦ <b>MUBIO</b>"
LINE = "━━━━━━━━━━━━━━"
esc = html.escape

def page(title: str, body: str) -> str:
    return f"{BRAND}\n{LINE}\n<b>{title}</b>\n\n{body}"

# ---------- VERİ ----------
ORDER = ["web", "bots", "group", "support", "ticket", "news", "about", "faq"]

def defaults():
    bots = [{"name": "🤖 " + n.strip(), "url": u.strip()} for n, u in
            (i.split("|", 1) for i in BOTS.split(";") if "|" in i)]
    S = lambda label, text, links=None: {"label": label, "text": text, "links": links or []}
    return {
        "sections": {
            "web": S("🌐 Web Sitemiz", "Resmi web sitemizi ziyaret ederek tüm hizmetlerimizi inceleyebilirsin.",
                     [{"name": "🌐 Siteye Git", "url": WEBSITE_URL}]),
            "bots": S("🤖 Botlarımız", "Resmi botlarımıza aşağıdan ulaşabilirsin.", bots),
            "group": S("👥 Telegram Grubumuz", "Topluluğumuza katıl, duyuruları ve sohbeti kaçırma.",
                       [{"name": "👥 Gruba Katıl", "url": GROUP_URL}]),
            "support": S("🛠 Destek Merkezi", "Sorun mu yaşıyorsun? Destek ekibimize ulaşabilir veya ticket oluşturabilirsin.",
                         [{"name": "💬 Destek Ekibi", "url": SUPPORT_URL}]),
            "ticket": S("🎫 Ticket Oluştur", "Sorununu veya talebini <b>tek mesaj</b> halinde şimdi yaz ve gönder."),
            "news": S("📢 Duyurular", "", [{"name": "📢 Kanala Git", "url": ANNOUNCE_URL}]),
            "about": S("ℹ️ Hakkımızda", "MUBIO; kullanıcılarına hızlı, güvenilir ve modern dijital çözümler sunar."),
            "faq": S("❓ Sıkça Sorulan Sorular", "Bir soru seç:"),
        },
        "announcements": [],
        "tickets": {}, "tick_seq": 0,
        "faq": [
            {"q": "MUBIO nedir?", "a": "Bot, web ve topluluk hizmetlerini tek çatı altında sunan bir platformdur."},
            {"q": "Nasıl destek alırım?", "a": "Destek Merkezi'ne girebilir veya Ticket Oluştur ile talebini iletebilirsin."},
        ],
    }

def load():
    d = defaults()
    try:
        raw = json.loads(DATA_FILE.read_text(encoding="utf-8"))
        for k in ("announcements", "faq", "channel", "tickets", "tick_seq"):
            if k in raw: d[k] = raw[k]
        for k, v in raw.get("sections", {}).items():
            if k in d["sections"]: d["sections"][k].update(v)
    except Exception:
        pass
    return d

DATA = load()

def target():
    """(chat_id, thread_id) — önce /duyurubagla ile kaydedilen, yoksa env."""
    c = DATA.get("channel") or {}
    if c.get("chat_id"):
        return c["chat_id"], c.get("thread_id")
    try:
        return int(ENV_CHAT_ID), (int(ENV_TOPIC_ID) if ENV_TOPIC_ID else None)
    except ValueError:
        return None, None

def save():
    try:
        DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
        DATA_FILE.write_text(json.dumps(DATA, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception:
        log.exception("data.json yazılamadı")

def norm_url(u: str):
    u = u.strip()
    if u.startswith("@"):
        u = "https://t.me/" + u[1:]
    elif "://" not in u and "." in u and " " not in u:
        u = "https://" + u
    return u if u.startswith(("http://", "https://")) and " " not in u else None

def label(k): return DATA["sections"][k]["label"]
def back_row(): return [Btn("🏠 Ana Menü", callback_data="menu")]

# ---------- KULLANICI EKRANLARI ----------
def main_menu(uid=None):
    btns = [Btn(label(k), callback_data=f"p:{k}") for k in ORDER]
    rows = [btns[i:i + 2] for i in range(0, len(btns), 2)]
    if uid in SUPER_IDS:
        rows.append([Btn("🛡 Süper Mod Paneli", callback_data="sm")])
    return Markup(rows)

def welcome(name: str) -> str:
    return page(f"Hoş geldin, {esc(name)}!",
                "MUBIO resmi yönlendirme botuna hoş geldin.\nAşağıdaki menüden ihtiyacın olan bölüme hızlıca ulaşabilirsin 👇")

def get_page(key: str):
    if key.startswith("faq:"):
        f = DATA["faq"][int(key[4:])]
        return page(f"❓ {esc(f['q'])}", esc(f["a"])), Markup([[Btn("⬅️ Sorulara Dön", callback_data="p:faq")], back_row()])
    k = key[2:]
    s = DATA["sections"][k]
    body = esc(s["text"]) if k != "ticket" else s["text"]
    rows = []
    if k == "news":
        items = DATA["announcements"][-5:][::-1]
        body += ("\n\n" if body else "") + "\n\n".join(
            f"📌 {esc(a['text'])}\n✍️ <b>{esc(a['author'])}</b> • {a['date']}" for a in items) or "Henüz duyuru yok."
    if k == "faq":
        rows += [[Btn(f"❓ {f['q'][:50]}", callback_data=f"faq:{i}")] for i, f in enumerate(DATA["faq"])]
    rows += [[Btn(l["name"], url=l["url"])] for l in s["links"]]
    if k == "support":
        rows.append([Btn(label("ticket"), callback_data="p:ticket")])
    rows.append([Btn("❌ İptal", callback_data="cancel")] if k == "ticket" else back_row())
    return page(s["label"], body), Markup(rows)

# ---------- TICKET (grup butonu -> özel sohbet, kapanana kadar karşılıklı) ----------
def open_ticket_of(uid):
    for t in DATA["tickets"].values():
        if t["uid"] == uid and t["open"]:
            return t

def new_ticket(user):
    DATA["tick_seq"] += 1
    t = {"id": DATA["tick_seq"], "uid": user.id, "name": user.full_name or str(user.id),
         "uname": user.username or "", "open": True, "started": False,
         "date": datetime.now(TZ).strftime("%d.%m.%Y %H:%M")}
    DATA["tickets"][str(t["id"])] = t
    closed = [k for k, v in DATA["tickets"].items() if not v["open"]]
    for k in closed[:-200]:
        DATA["tickets"].pop(k, None)
    save()
    return t

def close_btn(tid): return Btn("🔒 Ticketı Kapat", callback_data=f"tk:c:{tid}")

def ticket_screen(t):
    return (page("🎫 Destek Talebi",
                 f"Ticket <b>#{t['id']}</b> açıldı.\n\nSorununu şimdi yaz; mesajların destek ekibine iletilir, "
                 "yanıtlar burada görünür. Fotoğraf, dosya veya ses de gönderebilirsin.\n\n"
                 "Konu çözülünce <b>Ticketı Kapat</b>'a bas."),
            Markup([[close_btn(t["id"])], back_row()]))

async def ack(msg, text="✅ İletildi."):
    try:
        await msg.set_reaction("👍")
    except Exception:
        try: await msg.reply_text(text)
        except Exception: pass

async def relay_to_admins(ctx, t, msg, user):
    first = not t["started"]
    head = (f"🎫 Ticket #{t['id']}{' • YENİ' if first else ''}\n"
            f"👤 {user.full_name} (@{user.username or '-'})\nUID:{user.id}")
    mk = Markup([[close_btn(t["id"])]])
    for aid in SUPER_IDS:
        try:
            if msg.text:
                await ctx.bot.send_message(aid, f"{head}\n\n{msg.text}\n\n↩️ Yanıtlamak için bu mesaja reply yap.", reply_markup=mk)
            else:
                await ctx.bot.copy_message(aid, msg.chat_id, msg.message_id,
                                           caption=(head + "\n\n" + (msg.caption or ""))[:1024], reply_markup=mk)
        except Exception:
            log.exception("Ticket yöneticiye iletilemedi")
    if first:
        t["started"] = True; save()
        await msg.reply_text(page("✅ Ticket Alındı", f"Talebin <b>#{t['id']}</b> numarasıyla iletildi. "
                                  "Yanıtlar burada görünecek, yazmaya devam edebilirsin."),
                             parse_mode=ParseMode.HTML, reply_markup=Markup([[close_btn(t["id"])]]))
    else:
        await ack(msg)

async def ticket_panel(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """Süper mod, grupta Ticket konusunda /ticketpanel yazınca sabit buton mesajı atılır."""
    msg = update.message
    if update.effective_user.id not in SUPER_IDS:
        return
    thread = msg.message_thread_id if msg.is_topic_message else None
    url = f"https://t.me/{ctx.bot.username}?start=ticket"
    sent = await ctx.bot.send_message(
        msg.chat_id,
        page("🎫 Destek Merkezi", "Bir sorunun veya talebin mi var?\nAşağıdaki butona bas; bot seninle <b>özel sohbette</b> "
             "ilgilenir ve konuşma ticket kapanana kadar orada devam eder."),
        parse_mode=ParseMode.HTML, message_thread_id=thread, reply_markup=Markup([[Btn("🎫 Ticket Aç", url=url)]]))
    try: await ctx.bot.pin_chat_message(msg.chat_id, sent.message_id, disable_notification=True)
    except Exception: pass
    try: await msg.delete()
    except Exception: pass

async def post_to_topic(ctx, text: str, author: str, date: str):
    """Duyuruyu grubun Duyurular konusuna bot olarak paylaşır. (ok, not) döner."""
    chat_id, thread = target()
    if not chat_id:
        return False, "⚠️ Duyuru grubu bağlı değil. Grupta <b>Duyurular</b> konusuna gidip /duyurubagla yaz."
    try:
        await ctx.bot.send_message(chat_id, page("📢 Duyuru", f"{esc(text)}\n\n✍️ <b>{esc(author)}</b> • {date}"),
                                   parse_mode=ParseMode.HTML, message_thread_id=thread,
                                   disable_web_page_preview=True)
        return True, "✅ Duyuru gruptaki Duyurular konusunda da paylaşıldı."
    except Exception as e:
        log.exception("Konuya duyuru gönderilemedi")
        return False, f"⚠️ Gruba gönderilemedi: {esc(str(e))}\nBotun yönetici olduğunu ve konu yönetme yetkisi olduğunu kontrol et."

async def bind_topic(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """Süper mod, Duyurular konusunda /duyurubagla yazınca hedef kaydedilir."""
    msg = update.message
    if update.effective_user.id not in SUPER_IDS:
        return
    thread = msg.message_thread_id if msg.is_topic_message else None
    DATA["channel"] = {"chat_id": msg.chat_id, "thread_id": thread}
    save()
    await msg.reply_text("✅ Bu konu duyuru hedefi olarak kaydedildi. Bot duyuruları artık buraya da paylaşacak.",
                         message_thread_id=thread)

# ---------- SÜPER MOD PANELİ ----------
SM = [Btn("🛡 Panel", callback_data="sm")]
CANCEL = Markup([[Btn("❌ İptal", callback_data="sm")]])
PROMPTS = {
    "sl": "Yeni <b>buton adını</b> yaz (emoji kullanabilirsin).",
    "st": "Bölümün yeni <b>metnini</b> yaz.",
    "la": "Eklenecek linkin <b>buton adını</b> yaz.",
    "ln": "Linkin yeni <b>adını</b> yaz.",
    "lu": "Yeni <b>linki</b> yaz (https://… veya @kullanici).",
    "an": "<b>Duyuru metnini</b> yaz. Paylaşan olarak senin adın görünür.",
    "fa": "<b>Soruyu</b> yaz.",
}

def _del_list(kind):
    items = DATA["announcements"] if kind == "a" else DATA["faq"]
    names = [(a["text"] if kind == "a" else a["q"])[:30] for a in items]
    rows = [[Btn(f"🗑 {n}", callback_data=f"sm:delc:{kind}:{i}")] for i, n in enumerate(names)]
    return rows

def sm_page(key: str):
    p = key.split(":")
    T = lambda body, title="🛡 Süper Mod Paneli": (page(title, body), None)
    def R(body, rows, title="🛡 Süper Mod Paneli"): return page(title, body), Markup(rows)
    secs = DATA["sections"]
    if key == "sm":
        return R(f"Yönetmek istediğin alanı seç.", [
            [Btn("🔘 Butonlar & Linkler", callback_data="sm:s")],
            [Btn("📢 Duyuru Yönetimi", callback_data="sm:a"), Btn("❓ SSS Yönetimi", callback_data="sm:f")],
            back_row()])
    c = p[1]
    if c == "s":
        if len(p) == 2:
            return R("Düzenlenecek butonu seç:", [[Btn(s["label"], callback_data=f"sm:s:{k}")] for k, s in secs.items()] + [SM], "🔘 Butonlar")
        k = p[2]; s = secs[k]
        return R(f"<b>{esc(s['label'])}</b>\n\n📝 {esc(s['text'][:200]) or '-'}\n🔗 Link sayısı: {len(s['links'])}", [
            [Btn("✏️ Buton Adı", callback_data=f"sm:sl:{k}"), Btn("📝 Metin", callback_data=f"sm:st:{k}")],
            [Btn("➕ Link Ekle", callback_data=f"sm:la:{k}"), Btn("🔗 Linkleri Düzenle", callback_data=f"sm:l:{k}")],
            [Btn("⬅️ Geri", callback_data="sm:s")]], "🔘 Buton Ayarı")
    if c in PROMPTS:
        return T(PROMPTS[c], "✍️ Giriş")[0], CANCEL
    if c == "l":
        k = p[2]
        rows = [[Btn(f"🔗 {l['name']}", callback_data=f"sm:li:{k}:{i}")] for i, l in enumerate(secs[k]["links"])]
        return R("Bir link seç:" if rows else "Bu butonda link yok.", rows + [[Btn("⬅️ Geri", callback_data=f"sm:s:{k}")]], "🔗 Linkler")
    if c in ("li", "ld", "ldy"):
        k, i = p[2], int(p[3])
        L = secs[k]["links"]
        if i >= len(L): return sm_page(f"sm:l:{k}")
        if c == "li":
            return R(f"<b>{esc(L[i]['name'])}</b>\n{esc(L[i]['url'])}", [
                [Btn("✏️ Ad", callback_data=f"sm:ln:{k}:{i}"), Btn("🔗 Link", callback_data=f"sm:lu:{k}:{i}")],
                [Btn("🗑 Sil", callback_data=f"sm:ld:{k}:{i}")], [Btn("⬅️ Geri", callback_data=f"sm:l:{k}")]], "🔗 Link")
        if c == "ld":
            return R(f"<b>{esc(L[i]['name'])}</b> silinsin mi?", [[
                Btn("✅ Evet", callback_data=f"sm:ldy:{k}:{i}"), Btn("❌ Vazgeç", callback_data=f"sm:l:{k}")]], "🗑 Sil")
        L.pop(i); save()
        return sm_page(f"sm:l:{k}")
    if c in ("a", "f"):
        n = len(DATA["announcements"] if c == "a" else DATA["faq"])
        add = ("➕ Yeni Duyuru", "sm:an") if c == "a" else ("➕ Soru Ekle", "sm:fa")
        title = "📢 Duyurular" if c == "a" else "❓ SSS"
        extra = ""
        if c == "a":
            extra = "\nGrup konusu: " + ("✅ bağlı" if target()[0] else "⚠️ bağlı değil (/duyurubagla)")
        return R(f"Kayıt sayısı: <b>{n}</b>{extra}", [[Btn(add[0], callback_data=add[1]), Btn("🗑 Sil", callback_data=f"sm:del:{c}")], SM], title)
    if c in ("del", "delc", "dely"):
        kind = p[2]
        items = DATA["announcements"] if kind == "a" else DATA["faq"]
        if c == "del":
            return R("Silinecek kaydı seç:" if items else "Kayıt yok.", _del_list(kind) + [[Btn("⬅️ Geri", callback_data=f"sm:{kind}")]], "🗑 Sil")
        i = int(p[3])
        if i >= len(items): return sm_page(f"sm:del:{kind}")
        if c == "delc":
            return R("Bu kayıt silinsin mi?", [[Btn("✅ Evet", callback_data=f"sm:dely:{kind}:{i}"),
                                              Btn("❌ Vazgeç", callback_data=f"sm:del:{kind}")]], "🗑 Sil")
        items.pop(i); save()
        return sm_page(f"sm:del:{kind}")
    return sm_page("sm")

STATE_CMDS = {"sl", "st", "la", "ln", "lu", "an", "fa"}

async def sm_input(update: Update, ctx: ContextTypes.DEFAULT_TYPE, state, text: str):
    msg = update.message
    chat_id, mid = ctx.user_data.get("panel", (msg.chat_id, None))
    try:
        await msg.delete()
    except Exception:
        pass

    async def show(t, m):
        try:
            await ctx.bot.edit_message_text(t, chat_id=chat_id, message_id=mid, parse_mode=ParseMode.HTML,
                                            reply_markup=m, disable_web_page_preview=True)
        except BadRequest as e:
            if "not modified" not in str(e).lower(): raise

    async def done(key):
        ctx.user_data.pop("await", None)
        await show(*sm_page(key))

    kind, text = state[0], text.strip()
    if not text: return
    S = DATA["sections"]
    if kind == "sl":
        S[state[1]]["label"] = text[:30]; save(); await done(f"sm:s:{state[1]}")
    elif kind == "st":
        S[state[1]]["text"] = text[:700]; save(); await done(f"sm:s:{state[1]}")
    elif kind == "la":
        ctx.user_data["await"] = ("la2", state[1], text[:40])
        await show(page("➕ Link Ekle", f"<b>{esc(text[:40])}</b> için <b>linki</b> yaz (https://… veya @kullanici)."), CANCEL)
    elif kind in ("la2", "lu"):
        url = norm_url(text)
        if not url:
            await show(page("⚠️ Hata", "Geçersiz link. Tekrar dene (https://… veya @kullanici)."), CANCEL); return
        if kind == "la2":
            S[state[1]]["links"].append({"name": state[2], "url": url})
        else:
            S[state[1]]["links"][state[2]]["url"] = url
        save(); await done(f"sm:l:{state[1]}")
    elif kind == "ln":
        S[state[1]]["links"][state[2]]["name"] = text[:40]; save(); await done(f"sm:l:{state[1]}")
    elif kind == "an":
        u = update.effective_user
        a = {"text": text[:600], "author": u.full_name or str(u.id),
             "author_id": u.id, "date": datetime.now(TZ).strftime("%d.%m.%Y %H:%M")}
        DATA["announcements"].append(a); save()
        ok, note = await post_to_topic(ctx, a["text"], a["author"], a["date"])
        ctx.user_data.pop("await", None)
        t, m = sm_page("sm:a")
        await show(t + "\n\n" + note, m)
    elif kind == "fq":
        ctx.user_data["await"] = ("fq2", text[:100])
        await show(page("❓ SSS", f"<b>{esc(text[:100])}</b>\n\nŞimdi <b>cevabı</b> yaz."), CANCEL)
    elif kind == "fq2":
        DATA["faq"].append({"q": state[1], "a": text[:600]}); save(); await done("sm:f")

# ---------- HANDLERS ----------
async def edit(q, text, markup):
    try:
        await q.edit_message_text(text, parse_mode=ParseMode.HTML, reply_markup=markup, disable_web_page_preview=True)
    except BadRequest as e:
        if "not modified" not in str(e).lower():
            raise

async def start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    ctx.user_data.pop("await", None)
    if ctx.args and ctx.args[0] == "ticket":
        u = update.effective_user
        t = open_ticket_of(u.id) or new_ticket(u)
        text, mk = ticket_screen(t)
        await update.message.reply_text(text, parse_mode=ParseMode.HTML, reply_markup=mk); return
    await update.message.reply_text(welcome(update.effective_user.first_name or "Dostum"),
                                    parse_mode=ParseMode.HTML, reply_markup=main_menu(update.effective_user.id))

async def on_button(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    key, uid = q.data, q.from_user.id
    try:
        if key == "sm" or key.startswith("sm:"):
            if uid not in SUPER_IDS:
                await q.answer("Yetkin yok.", show_alert=True); return
            ctx.user_data.pop("ticket", None)
            ctx.user_data["panel"] = (q.message.chat_id, q.message.message_id)
            ctx.user_data.pop("await", None)
            p = key.split(":")
            if len(p) > 1 and p[1] in STATE_CMDS:
                args = [int(x) if x.isdigit() else x for x in p[2:]]
                ctx.user_data["await"] = ("fq" if p[1] == "fa" else p[1], *args)
            await edit(q, *sm_page(key)); return
        if key.startswith("tk:c:"):
            t = DATA["tickets"].get(key[5:])
            if not t or (uid != t["uid"] and uid not in SUPER_IDS):
                await q.answer("Yetkin yok.", show_alert=True); return
            if not t["open"]:
                await q.answer("Bu ticket zaten kapalı.", show_alert=True); return
            t["open"] = False; save()
            if uid == t["uid"]:
                await edit(q, page("🔒 Ticket Kapandı", f"Ticket <b>#{t['id']}</b> kapatıldı. Yeni talep için tekrar ticket açabilirsin."),
                           Markup([back_row()]))
                if t["started"]:
                    for aid in SUPER_IDS:
                        try: await ctx.bot.send_message(aid, f"🔒 Ticket #{t['id']} kullanıcı tarafından kapatıldı.")
                        except Exception: pass
            else:
                try: await q.edit_message_reply_markup(reply_markup=None)
                except Exception: pass
                await ctx.bot.send_message(q.message.chat_id, f"🔒 Ticket #{t['id']} kapatıldı.")
                try:
                    await ctx.bot.send_message(t["uid"], page("🔒 Ticket Kapandı", f"Ticket <b>#{t['id']}</b> destek ekibi tarafından kapatıldı. "
                                               "Yeni bir talebin olursa tekrar ticket açabilirsin."),
                                               parse_mode=ParseMode.HTML, reply_markup=Markup([back_row()]))
                except Exception: pass
            return
        ctx.user_data.pop("await", None)
        if key in ("menu", "cancel"):
            await edit(q, welcome(q.from_user.first_name or "Dostum"), main_menu(uid)); return
        if key == "p:ticket":
            await edit(q, *ticket_screen(open_ticket_of(uid) or new_ticket(q.from_user))); return
        await edit(q, *get_page(key))
    except (KeyError, IndexError, ValueError):
        await edit(q, welcome(q.from_user.first_name or "Dostum"), main_menu(uid))

async def on_msg(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    msg, user = update.message, update.effective_user
    state = ctx.user_data.get("await")
    if state and user.id in SUPER_IDS and msg.text:
        try:
            await sm_input(update, ctx, state, msg.text)
        except (KeyError, IndexError):
            ctx.user_data.pop("await", None)
        return
    if user.id in SUPER_IDS and msg.reply_to_message:
        src = msg.reply_to_message.text or msg.reply_to_message.caption or ""
        m = re.search(r"UID:(\d+)", src)
        if m:
            tm = re.search(r"Ticket #(\d+)", src)
            t = DATA["tickets"].get(tm.group(1)) if tm else None
            if t and not t["open"]:
                await msg.reply_text("⚠️ Bu ticket kapalı."); return
            try:
                if msg.text:
                    await ctx.bot.send_message(int(m.group(1)), page("🎫 Destek Yanıtı", esc(msg.text)), parse_mode=ParseMode.HTML,
                                               reply_markup=Markup([[close_btn(t["id"])]]) if t else None)
                else:
                    await ctx.bot.copy_message(int(m.group(1)), msg.chat_id, msg.message_id)
                await ack(msg, "✅ Yanıt iletildi.")
            except Exception as e:
                await msg.reply_text(f"⚠️ Gönderilemedi: {e}")
            return
    t = open_ticket_of(user.id)
    if t:
        if not SUPER_IDS:
            await msg.reply_text("⚠️ Destek ekibine şu an ulaşılamıyor."); return
        await relay_to_admins(ctx, t, msg, user); return
    if msg.text:
        await msg.reply_text(welcome(user.first_name or "Dostum"), parse_mode=ParseMode.HTML, reply_markup=main_menu(user.id))

async def on_error(update, ctx: ContextTypes.DEFAULT_TYPE):
    log.error("Hata:", exc_info=ctx.error)

def main():
    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler(["start", "super"], start, filters=filters.ChatType.PRIVATE))
    app.add_handler(CommandHandler("ticketpanel", ticket_panel, filters=filters.ChatType.GROUPS))
    app.add_handler(CommandHandler("duyurubagla", bind_topic, filters=filters.ChatType.GROUPS))
    app.add_handler(CallbackQueryHandler(on_button))
    media = filters.PHOTO | filters.Document.ALL | filters.VOICE | filters.VIDEO | filters.AUDIO
    app.add_handler(MessageHandler((filters.TEXT | media) & ~filters.COMMAND & filters.ChatType.PRIVATE, on_msg))
    app.add_error_handler(on_error)
    log.info("MUBIO bot başlatıldı.")
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()
