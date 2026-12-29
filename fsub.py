import aiosqlite
from aiogram import Router, Bot
from aiogram.types import ChatJoinRequest, InlineKeyboardMarkup, InlineKeyboardButton
from database import get_db_path

router = Router()

@router.chat_join_request()
async def on_join_request(event: ChatJoinRequest, bot: Bot):
    async with aiosqlite.connect(get_db_path(bot.id)) as db:
        await db.execute(
            "INSERT OR IGNORE INTO join_requests (user_id, chat_id) VALUES (?, ?)",
            (event.from_user.id, event.chat.id)
        )
        await db.commit()

async def check_fsub(bot: Bot, user_id: int) -> tuple[bool, InlineKeyboardMarkup | None]:
    async with aiosqlite.connect(get_db_path(bot.id)) as db:
        async with db.execute("SELECT chat_id, title, invite_link, is_request FROM fsub") as cur:
            fsubs = await cur.fetchall()

        missing = []
        for chat_id, title, link, is_req in fsubs:
            try:
                member = await bot.get_chat_member(chat_id, user_id)
                if member.status in ("member", "administrator", "creator"):
                    continue
            except Exception:
                pass
            if is_req:
                async with db.execute(
                    "SELECT 1 FROM join_requests WHERE user_id=? AND chat_id=?",
                    (user_id, chat_id)
                ) as c2:
                    if await c2.fetchone():
                        continue
            missing.append((title or "Join Channel", link))

    if not missing:
        return True, None

    btns = [[InlineKeyboardButton(text=f"📢 {t}", url=l)] for t, l in missing if l]
    btns.append([InlineKeyboardButton(text="✅ Try Again", callback_data="fsub_recheck")])
    return False, InlineKeyboardMarkup(inline_keyboard=btns)
