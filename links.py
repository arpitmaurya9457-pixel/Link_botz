import secrets
import aiosqlite
from aiogram import Router, Bot, F
from aiogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters import Command
from database import get_db_path, is_super_or_admin

router = Router()

@router.message(F.text.regexp(r"^https?://\S+"))
async def auto_convert_link(msg: Message, bot: Bot):
    if not await is_super_or_admin(bot.id, msg.from_user.id, "links"):
        return
    code = secrets.token_urlsafe(5)
    url = msg.text.strip()
    me = await bot.get_me()

    async with aiosqlite.connect(get_db_path(bot.id)) as db:
        await db.execute(
            "INSERT INTO links (code, target_url, title, is_channel) VALUES (?, ?, ?, 0)",
            (code, url, "Open Link")
        )
        await db.commit()

    deep_link = f"https://t.me/{me.username}?start=l_{code}"
    await msg.reply(
        f"✅ Deep-Link Ready!\n\n🔗 Bot Link: `{deep_link}`\n🎯 Original: {url}",
        parse_mode="Markdown"
    )

@router.message(Command("lord"))
async def create_lord_link(msg: Message, bot: Bot):
    if not await is_super_or_admin(bot.id, msg.from_user.id, "links"):
        return
    parts = msg.text.split()
    if len(parts) < 2:
        return await msg.reply("Use: `/lord -100xxxxxxxxxx`", parse_mode="Markdown")

    chat_id = int(parts[1])
    code = secrets.token_urlsafe(5)
    me = await bot.get_me()

    try:
        chat = await bot.get_chat(chat_id)
        invite = await bot.create_chat_invite_link(
            chat_id=chat_id,
            creates_join_request=True,
            name=f"lord_{code}"
        )
        async with aiosqlite.connect(get_db_path(bot.id)) as db:
            async with db.execute("SELECT custom_pfp FROM channels WHERE chat_id=?", (chat_id,)) as cur:
                row = await cur.fetchone()
            custom_pfp = row[0] if row and row[0] else None
            pfp_id = custom_pfp or (chat.photo.big_file_id if chat.photo else None)

            await db.execute(
                "INSERT INTO links (code, target_url, title, pfp_file_id, is_channel, chat_id) VALUES (?, ?, ?, ?, 1, ?)",
                (code, invite.invite_link, chat.title, pfp_id, chat_id)
            )
            await db.commit()

        deep_link = f"https://t.me/{me.username}?start=l_{code}"
        kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Open Link", url=deep_link)]])
        caption = f"📢 **{chat.title}**\n🔗 `{deep_link}`"
        if pfp_id:
            await msg.answer_photo(pfp_id, caption=caption, reply_markup=kb, parse_mode="Markdown")
        else:
            await msg.answer(caption, reply_markup=kb, parse_mode="Markdown")
    except Exception as e:
        await msg.reply(f"❌ Error: {e}")

@router.message(Command("refresh_lord"))
async def refresh_lord_link(msg: Message, bot: Bot):
    if not await is_super_or_admin(bot.id, msg.from_user.id, "links"):
        return
    parts = msg.text.split()
    if len(parts) < 2:
        return await msg.reply("Use: `/refresh_lord <code>`", parse_mode="Markdown")
    code = parts[1].strip()

    async with aiosqlite.connect(get_db_path(bot.id)) as db:
        async with db.execute("SELECT chat_id, title FROM links WHERE code=? AND is_channel=1", (code,)) as cur:
            row = await cur.fetchone()
        if not row:
            return await msg.reply("❌ Channel link code nahi mila.")
        chat_id, title = row
        chat = await bot.get_chat(chat_id)
        invite = await bot.create_chat_invite_link(chat_id=chat_id, creates_join_request=True, name=f"lord_{code}")
        async with db.execute("SELECT custom_pfp FROM channels WHERE chat_id=?", (chat_id,)) as c2:
            crow = await c2.fetchone()
        pfp_id = (crow[0] if crow and crow[0] else None) or (chat.photo.big_file_id if chat.photo else None)
        await db.execute("UPDATE links SET target_url=?, pfp_file_id=? WHERE code=?", (invite.invite_link, pfp_id, code))
        await db.commit()

    await msg.reply(f"🔄 Refreshed **{title}** (`{code}`)", parse_mode="Markdown")

@router.message(Command("show_links"))
async def show_links(msg: Message, bot: Bot):
    if not await is_super_or_admin(bot.id, msg.from_user.id, "links"):
        return
    me = await bot.get_me()
    async with aiosqlite.connect(get_db_path(bot.id)) as db:
        async with db.execute("SELECT code, title, is_channel FROM links ORDER BY rowid DESC LIMIT 20") as cur:
            rows = await cur.fetchall()
    if not rows:
        return await msg.reply("Koi saved link nahi hai.")
    lines = [f"• `{code}` — {title} ({'CH' if is_ch else 'URL'}) → https://t.me/{me.username}?start=l_{code}" for code, title, is_ch in rows]
    await msg.reply("\n".join(lines), parse_mode="Markdown")
