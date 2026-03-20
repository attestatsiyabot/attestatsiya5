import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes
from telegram.error import TelegramError
import database as db

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# ===================== CONFIG =====================
BOT_TOKEN        = "8696897323:AAHP12YPv5m72K_-r30Ztr-wrFosecsl8cc"
PUBLIC_CHANNEL   = "@attestatsiyaOchiq"
PUBLIC_CHANNEL_LINK = "https://t.me/attestatsiyaOchiq"
PRIVATE_CHANNEL_ID  = -1003797087891
BOT_USERNAME     = "attestatsiyaMukamBot"
REQUIRED_REFERRALS  = 3
# ==================================================


# ---------------------------------------------------------------------------
# Helper: kanalga a'zolikni tekshiradi
# ---------------------------------------------------------------------------
async def is_subscribed(user_id: int, context: ContextTypes.DEFAULT_TYPE) -> bool:
    try:
        member = await context.bot.get_chat_member(PUBLIC_CHANNEL, user_id)
        return member.status in ("member", "administrator", "creator")
    except TelegramError:
        return False


# ---------------------------------------------------------------------------
# /start handler
# ---------------------------------------------------------------------------
async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user     = update.effective_user
    user_id  = user.id
    username = user.username or user.first_name

    ref_code = context.args[0] if context.args else None

    # Yangi foydalanuvchimi?
    is_new = await db.add_user(user_id, username)

    # Referalni faqat yangi user uchun qayta ishlaymiz
    if ref_code and is_new:
        await _process_referral(new_user_id=user_id, ref_code=ref_code, context=context)

    if not await is_subscribed(user_id, context):
        await _send_subscribe_prompt(update)
    else:
        await _send_welcome(update, user_id)


# ---------------------------------------------------------------------------
# Referalni qayta ishlash
# ---------------------------------------------------------------------------
async def _process_referral(
    new_user_id: int,
    ref_code: str,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    inviter_id = await db.get_user_by_referral_code(ref_code)

    # O'z-o'zini taklif qilish yoki noto'g'ri kod
    if not inviter_id or inviter_id == new_user_id:
        return

    # UNIQUE constraint duplikatni bloklaydi — xavfsiz
    await db.add_referral(new_user_id=new_user_id, inviter_id=inviter_id)

    count = await db.get_referral_count(inviter_id)
    logger.info("Referral: inviter=%s count=%s", inviter_id, count)

    if count >= REQUIRED_REFERRALS:
        if not await db.is_added_to_private(inviter_id):
            await _grant_private_access(inviter_id, context)


# ---------------------------------------------------------------------------
# Yopiq kanalga bir martalik invite link yuborish
# ---------------------------------------------------------------------------
async def _grant_private_access(
    user_id: int,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    try:
        invite = await context.bot.create_chat_invite_link(
            chat_id=PRIVATE_CHANNEL_ID,
            member_limit=1,
            name=f"ref_{user_id}",
        )
        await context.bot.send_message(
            chat_id=user_id,
            text=(
                "🎉 *Tabriklaymiz!*\n\n"
                "Siz 3 ta do'stingizni muvaffaqiyatli taklif qildingiz!\n\n"
                "Quyidagi link orqali *yopiq kanalga* kiring:\n\n"
                f"👉 {invite.invite_link}\n\n"
                "⚠️ Bu link faqat *bir marta* ishlatilishi mumkin."
            ),
            parse_mode="Markdown",
        )
        await db.set_added_to_private(user_id)
        logger.info("Private access granted: user=%s", user_id)
    except TelegramError as exc:
        logger.error("Private invite error (user=%s): %s", user_id, exc)


# ---------------------------------------------------------------------------
# Obuna bo'lmagan userlarga chiqadigan xabar
# ---------------------------------------------------------------------------
async def _send_subscribe_prompt(update: Update) -> None:
    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("📢 Kanalga o'tish", url=PUBLIC_CHANNEL_LINK)],
        [InlineKeyboardButton("✅ Tasdiqlash",      callback_data="check_sub")],
    ])
    await update.message.reply_text(
        "⚠️ Botdan foydalanish uchun kanalga obuna bo'ling va "
        "«✅ Tasdiqlash» tugmasini bosing!\n\n"
        "Agar bot ishlamasa /start tugmasini bosing!",
        reply_markup=keyboard,
    )


# ---------------------------------------------------------------------------
# Xush kelibsiz xabari (referral link bilan)
# ---------------------------------------------------------------------------
async def _send_welcome(update: Update, user_id: int) -> None:
    ref_link = f"https://t.me/{BOT_USERNAME}?start={user_id}"
    text = (
        "📚 *Attestatsiya botiga xush kelibsiz!*\n\n"
        "Mana sizning referral havolangiz:\n"
        f"👥 `{ref_link}`\n\n"
        "Bu havolani do'stlaringizga yuboring.\n"
        f"*{REQUIRED_REFERRALS} kishi* shu havola orqali botga kirib, "
        "kanalga obuna bo'lsa — siz *yopiq kanalga* kirish huquqini olasiz! 🎁\n\n"
        "U yerda barcha test materiallari mavjud."
    )
    msg = update.message or (update.callback_query and update.callback_query.message)
    if msg:
        await msg.reply_text(text, parse_mode="Markdown")


# ---------------------------------------------------------------------------
# "Tasdiqlash" tugmasi callback
# ---------------------------------------------------------------------------
async def cb_check_subscription(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query   = update.callback_query
    user_id = query.from_user.id

    # Birinchi answer() — Telegram'ga callback qabul qilindi deyiladi
    await query.answer()

    if not await is_subscribed(user_id, context):
        # show_alert=True — foydalanuvchiga popup ko'rsatadi
        await query.answer(
            "❌ Hali kanalga obuna bo'lmadingiz!\n"
            "Iltimos, avval kanalga obuna bo'ling.",
            show_alert=True,
        )
        return

    # Obuna tasdiqlandi — eski xabarni o'chirib, welcome yuboramiz
    try:
        await query.message.delete()
    except TelegramError:
        pass  # O'chira olmasak ham davom etamiz

    await _send_welcome(update, user_id)


# ---------------------------------------------------------------------------
# Botni ishga tushirish  (run_polling o'zi event loop boshqaradi)
# ---------------------------------------------------------------------------
def main() -> None:
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CallbackQueryHandler(cb_check_subscription, pattern="^check_sub$"))
    logger.info("Bot ishga tushdi...")
    # stop_signals=None — Railway signal to'xtatishlarini PTB'ga bermaydi
    # (konteyner o'zi to'xtatadi)
    app.run_polling(allowed_updates=Update.ALL_TYPES, stop_signals=None)
