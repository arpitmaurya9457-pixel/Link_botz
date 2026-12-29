import aiosqlite
from aiogram import Router, Bot
from aiogram.types import Message
from aiogram.filters import Command
from database import get_db_path, is_super_or_admin

router = Router()

@router.message(Command("add_channel"))
async def add_channel(msg: Message, bot: Bot):
    if not await is_super_or_admin(bot.id, msg.from_user.id, "post"):
        return
    parts = msg.text.split()
    if len(parts) < 2:
        return await msg.reply("Use: `/add_channel -100xxxxxxxxxx`", parse_mode="Markdown")
    cid = int(parts[1])
    chat = await bot.get_chat(cid)
    pfp = chat.photo.big_file_id if chat.photo else None
    async with aiosqlite.connect(get_db_path(bot.id)) as db:
        await db.execute(
            "INSERT OR REPLACE INTO channels (chat_id, title, custom_pfp, is_post_target) VALUES (?, ?, ?, 1)",
            (cid, chat.title, pfp)
        )
        await db.commit()
    await msg.reply(f"✅ Channel added: **{chat.title}**", parse_mode="Markdown")

@router.message(Command("remove_channel"))
async def remove_channel(msg: Message, bot: Bot):
    if not await is_super_or_admin(bot.id, msg.from_user.id, "post"):
        return
    parts = msg.text.split()
    if len(parts) < 2:
        return await msg.reply("Use: `/remove_channel -100xxxxxxxxxx`", parse_mode="Markdown")
    cid = int(parts[1])
    async with aiosqlite.connect(get_db_path(bot.id)) as db:
        await db.execute("DELETE FROM channels WHERE chat_id=?", (cid,))
        await db.commit()
    await msg.reply(f"🗑 Removed channel `{cid}`", parse_mode="Markdown")

@router.message(Command("postall"))
async def post_to_all_channels(msg: Message, bot: Bot):
    if not await is_super_or_admin(bot.id, msg.from_user.id, "post"):
        return
    if not msg.reply_to_message:
        return await msg.reply("Post ko reply karke `/postall` likhein.", parse_mode="Markdown")

    async with aiosqlite.connect(get_db_path(bot.id)) as db:
        async with db.execute("SELECT chat_id FROM channels WHERE is_post_target=1") as cur:
            channels = [r[0] for r in await cur.fetchall()]

    target = msg.reply_to_message
    ok = fail = 0
    for cid in channels:
        try:
            await bot.copy_message(
                chat_id=cid,
                from_chat_id=target.chat.id,
                message_id=target.message_id,
                reply_markup=target.reply_markup
            )
            ok += 1
        except Exception:
            fail += 1
    await msg.reply(f"🚀 Post Sent! ✅ {ok} | ❌ {fail}")
