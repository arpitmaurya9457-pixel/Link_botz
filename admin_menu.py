import aiosqlite
from aiogram import Router, Bot
from aiogram.types import Message
from aiogram.filters import Command
from config import SUPER_OWNER_ID
from database import get_db_path, is_super_or_admin

router = Router()
PENDING_INPUT = {}  # {(bot_id, user_id): mode}

@router.message(Command("stats"))
async def stats_cmd(msg: Message, bot: Bot):
    if not await is_super_or_admin(bot.id, msg.from_user.id):
        return
    async with aiosqlite.connect(get_db_path(bot.id)) as db:
        u = (await (await db.execute("SELECT COUNT(*) FROM users")).fetchone())[0]
        c = (await (await db.execute("SELECT COUNT(*) FROM channels")).fetchone())[0]
        a = (await (await db.execute("SELECT COUNT(*) FROM admins")).fetchone())[0]
        b = (await (await db.execute("SELECT COUNT(*) FROM banned_users")).fetchone())[0]
    await msg.reply(f"📊 Stats\n• Users: {u}\n• Channels: {c}\n• Admins: {a}\n• Banned: {b}")

@router.message(Command("fsub"))
async def fsub_cmd(msg: Message, bot: Bot):
    if not await is_super_or_admin(bot.id, msg.from_user.id, "fsub"):
        return
    parts = msg.text.split()
    if len(parts) < 3:
        return await msg.reply("Use: `/fsub add -100... https://t.me/... [req]` ya `/fsub del -100...`", parse_mode="Markdown")
    action = parts[1].lower()
    cid = int(parts[2])
    async with aiosqlite.connect(get_db_path(bot.id)) as db:
        if action == "del":
            await db.execute("DELETE FROM fsub WHERE chat_id=?", (cid,))
            await db.commit()
            return await msg.reply("🗑 FSub removed.")
        link = parts[3] if len(parts) > 3 else ""
        is_req = 1 if (len(parts) > 4 and parts[4].lower() in ("req", "1", "true")) else 0
        chat = await bot.get_chat(cid)
        await db.execute(
            "INSERT OR REPLACE INTO fsub (chat_id, title, invite_link, is_request) VALUES (?, ?, ?, ?)",
            (cid, chat.title, link, is_req)
        )
        await db.commit()
    await msg.reply(f"✅ FSub saved: **{chat.title}**", parse_mode="Markdown")

@router.message(Command("ban"))
async def ban_cmd(msg: Message, bot: Bot):
    if not await is_super_or_admin(bot.id, msg.from_user.id):
        return
    parts = msg.text.split()
    if len(parts) < 2:
        return await msg.reply("Use: `/ban <user_id>`", parse_mode="Markdown")
    uid = int(parts[1])
    async with aiosqlite.connect(get_db_path(bot.id)) as db:
        await db.execute("INSERT OR IGNORE INTO banned_users (user_id) VALUES (?)", (uid,))
        await db.commit()
    await msg.reply(f"🚫 Banned `{uid}`", parse_mode="Markdown")

@router.message(Command("unban"))
async def unban_cmd(msg: Message, bot: Bot):
    if not await is_super_or_admin(bot.id, msg.from_user.id):
        return
    parts = msg.text.split()
    if len(parts) < 2:
        return await msg.reply("Use: `/unban <user_id>`", parse_mode="Markdown")
    uid = int(parts[1])
    async with aiosqlite.connect(get_db_path(bot.id)) as db:
        await db.execute("DELETE FROM banned_users WHERE user_id=?", (uid,))
        await db.commit()
    await msg.reply(f"✅ Unbanned `{uid}`", parse_mode="Markdown")

@router.message(Command("banned_list"))
async def banned_list_cmd(msg: Message, bot: Bot):
    if not await is_super_or_admin(bot.id, msg.from_user.id):
        return
    async with aiosqlite.connect(get_db_path(bot.id)) as db:
        rows = [r[0] for r in await (await db.execute("SELECT user_id FROM banned_users")).fetchall()]
    await msg.reply("🚫 Banned Users:\n" + ("\n".join(map(str, rows)) if rows else "None"))

@router.message(Command("set_image"))
async def set_image_cmd(msg: Message, bot: Bot):
    if not await is_super_or_admin(bot.id, msg.from_user.id):
        return
    if msg.reply_to_message and msg.reply_to_message.photo:
        fid = msg.reply_to_message.photo[-1].file_id
        async with aiosqlite.connect(get_db_path(bot.id)) as db:
            await db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('start_img', ?)", (fid,))
            await db.commit()
        return await msg.reply("✅ Start image updated.")
    PENDING_INPUT[(bot.id, msg.from_user.id)] = "start_img"
    await msg.reply("Ab Telegram se start image upload karein.")

@router.message(Command("set_start_msg"))
async def set_start_msg_cmd(msg: Message, bot: Bot):
    if not await is_super_or_admin(bot.id, msg.from_user.id):
        return
    parts = msg.text.split(maxsplit=1)
    if len(parts) > 1:
        text = parts[1]
        async with aiosqlite.connect(get_db_path(bot.id)) as db:
            await db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('start_msg', ?)", (text,))
            await db.commit()
        return await msg.reply("✅ Start message updated.")
    PENDING_INPUT[(bot.id, msg.from_user.id)] = "start_msg"
    await msg.reply("Ab naya start message bhejein.")

@router.message(Command("add_admin"))
async def add_admin_cmd(msg: Message, bot: Bot):
    if msg.from_user.id != SUPER_OWNER_ID:
        return
    parts = msg.text.split()
    if len(parts) < 2:
        return await msg.reply("Use: `/add_admin <user_id> [bcast links fsub post backup]`", parse_mode="Markdown")
    uid = int(parts[1])
    flags = [1, 1, 1, 1, 0] if len(parts) == 2 else [1 if x in parts[2:] else 0 for x in ("bcast", "links", "fsub", "post", "backup")]
    async with aiosqlite.connect(get_db_path(bot.id)) as db:
        await db.execute(
            "INSERT OR REPLACE INTO admins (user_id, can_broadcast, can_links, can_fsub, can_post, can_backup) VALUES (?, ?, ?, ?, ?, ?)",
            (uid, *flags)
        )
        await db.commit()
    await msg.reply(f"👑 Admin added: `{uid}`", parse_mode="Markdown")

@router.message(Command("remove_admin"))
async def remove_admin_cmd(msg: Message, bot: Bot):
    if msg.from_user.id != SUPER_OWNER_ID:
        return
    parts = msg.text.split()
    if len(parts) < 2:
        return await msg.reply("Use: `/remove_admin <user_id>`", parse_mode="Markdown")
    uid = int(parts[1])
    async with aiosqlite.connect(get_db_path(bot.id)) as db:
        await db.execute("DELETE FROM admins WHERE user_id=?", (uid,))
        await db.commit()
    await msg.reply(f"🗑 Admin removed: `{uid}`", parse_mode="Markdown")

@router.message(Command("admin_list"))
async def admin_list_cmd(msg: Message, bot: Bot):
    if not await is_super_or_admin(bot.id, msg.from_user.id):
        return
    async with aiosqlite.connect(get_db_path(bot.id)) as db:
        rows = await (await db.execute("SELECT user_id, can_broadcast, can_links, can_fsub, can_post, can_backup FROM admins")).fetchall()
    if not rows:
        return await msg.reply(f"Owner: `{SUPER_OWNER_ID}` (No extra admins)", parse_mode="Markdown")
    text = "\n".join([f"• `{r[0]}` (BC:{r[1]} L:{r[2]} F:{r[3]} P:{r[4]} BK:{r[5]})" for r in rows])
    await msg.reply(f"👑 Admins:\n{text}", parse_mode="Markdown")
