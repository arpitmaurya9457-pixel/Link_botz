import asyncio
import os
import aiosqlite
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.types import Message, CallbackQuery, BotCommand, InlineKeyboardMarkup, InlineKeyboardButton, FSInputFile
from config import MAIN_BOT_TOKEN, SUPER_OWNER_ID, DB_DIR
from database import init_db, get_db_path, export_backup, import_backup, is_super_or_admin
from handlers import fsub, links, broadcast, post, admin_menu

ACTIVE_CLONES = {}

MENU_COMMANDS = [
    BotCommand(command="start", description="Open the clone bot start menu."),
    BotCommand(command="stats", description="View clone users, channels and admins."),
    BotCommand(command="add_channel", description="Add a managed channel."),
    BotCommand(command="remove_channel", description="Remove a managed channel."),
    BotCommand(command="lord", description="Create a channel link with channel DP."),
    BotCommand(command="refresh_lord", description="Refresh a channel DP link."),
    BotCommand(command="show_links", description="Show all saved channel links."),
    BotCommand(command="broadcast", description="Broadcast a message to clone users."),
    BotCommand(command="fsub", description="Manage clone force-subscription channels."),
    BotCommand(command="ban", description="Ban a user in this clone."),
    BotCommand(command="unban", description="Unban a user in this clone."),
    BotCommand(command="set_image", description="Set the clone start image."),
    BotCommand(command="set_start_msg", description="Set the clone start message."),
    BotCommand(command="add_admin", description="Add a clone admin."),
    BotCommand(command="remove_admin", description="Remove a clone admin."),
    BotCommand(command="admin_list", description="Show clone admins and permissions."),
    BotCommand(command="banned_list", description="Show and refresh banned users."),
    BotCommand(command="postall", description="Send replied post to all channels."),
    BotCommand(command="backup", description="Export clone data backup JSON."),
    BotCommand(command="restore", description="Restore clone data from JSON."),
]

def create_dispatcher() -> Dispatcher:
    dp = Dispatcher()
    dp.include_routers(
        fsub.router,
        admin_menu.router,
        post.router,
        broadcast.router,
        links.router,
    )

    @dp.message(F.photo)
    async def handle_uploaded_photo(msg: Message, bot: Bot):
        key = (bot.id, msg.from_user.id)
        if admin_menu.PENDING_INPUT.get(key) == "start_img":
            fid = msg.photo[-1].file_id
            async with aiosqlite.connect(get_db_path(bot.id)) as db:
                await db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('start_img', ?)", (fid,))
                await db.commit()
            admin_menu.PENDING_INPUT.pop(key, None)
            await msg.reply("✅ Start image saved from Telegram!")

    @dp.message(F.text & ~F.text.startswith("/"))
    async def handle_pending_text(msg: Message, bot: Bot):
        key = (bot.id, msg.from_user.id)
        if admin_menu.PENDING_INPUT.get(key) == "start_msg":
            async with aiosqlite.connect(get_db_path(bot.id)) as db:
                await db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('start_msg', ?)", (msg.text,))
                await db.commit()
            admin_menu.PENDING_INPUT.pop(key, None)
            await msg.reply("✅ Start message saved from Telegram!")

    @dp.callback_query(F.data == "fsub_recheck")
    async def fsub_recheck(cb: CallbackQuery, bot: Bot):
        joined, kb = await fsub.check_fsub(bot, cb.from_user.id)
        if not joined:
            return await cb.answer("Abhi bhi join nahi kiya hai.", show_alert=True)
        await cb.message.delete()
        await cb.message.answer("✅ Verified! Ab /start dubara bhejein.")

    @dp.message(CommandStart())
    async def start_cmd(msg: Message, bot: Bot):
        async with aiosqlite.connect(get_db_path(bot.id)) as db:
            banned = await (await db.execute("SELECT 1 FROM banned_users WHERE user_id=?", (msg.from_user.id,))).fetchone()
            if banned:
                return await msg.reply("🚫 Aap is bot se banned hain.")
            await db.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (msg.from_user.id,))
            await db.commit()

        joined, fsub_kb = await fsub.check_fsub(bot, msg.from_user.id)
        if not joined:
            return await msg.answer("⚠️ Pehle FSub channels join karein:", reply_markup=fsub_kb)

        args = msg.text.split(maxsplit=1)
        if len(args) > 1 and args[1].startswith("l_"):
            code = args[1][2:]
            async with aiosqlite.connect(get_db_path(bot.id)) as db:
                row = await (await db.execute("SELECT target_url, title, pfp_file_id FROM links WHERE code=?", (code,))).fetchone()
            if not row:
                return await msg.answer("❌ Link invalid ya expire ho chuka hai.")
            url, title, pfp = row
            kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=f"🔗 {title}", url=url)]])
            if pfp:
                return await msg.answer_photo(pfp, caption=f"**{title}**", reply_markup=kb, parse_mode="Markdown")
            return await msg.answer(f"**{title}**", reply_markup=kb, parse_mode="Markdown")

        async with aiosqlite.connect(get_db_path(bot.id)) as db:
            m_row = await (await db.execute("SELECT value FROM settings WHERE key='start_msg'")).fetchone()
            i_row = await (await db.execute("SELECT value FROM settings WHERE key='start_img'")).fetchone()
        welcome = m_row[0] if m_row else "👋 Welcome! Link provider & manager bot ready hai."
        if i_row and i_row[0]:
            return await msg.answer_photo(i_row[0], caption=welcome)
        await msg.answer(welcome)

    @dp.message(Command("backup"))
    async def backup_cmd(msg: Message, bot: Bot):
        if not await is_super_or_admin(bot.id, msg.from_user.id, "backup") and msg.from_user.id != SUPER_OWNER_ID:
            return
        path = await export_backup(bot.id)
        await msg.reply_document(FSInputFile(path), caption="💾 Clone Backup JSON")

    @dp.message(Command("restore"))
    async def restore_cmd(msg: Message, bot: Bot):
        if msg.from_user.id != SUPER_OWNER_ID:
            return
        if not msg.reply_to_message or not msg.reply_to_message.document:
            return await msg.reply("Backup `.json` file ko reply karke `/restore` bhejein.", parse_mode="Markdown")
        doc = msg.reply_to_message.document
        save_path = os.path.join(DB_DIR, f"restore_{bot.id}.json")
        await bot.download(doc, destination=save_path)
        await import_backup(bot.id, save_path)
        await msg.reply("✅ Backup restore ho gaya!")

    @dp.message(Command("clone"))
    async def clone_cmd(msg: Message):
        if msg.from_user.id != SUPER_OWNER_ID:
            return
        parts = msg.text.split()
        if len(parts) < 2:
            return await msg.reply("Use: `/clone <BOT_TOKEN>`", parse_mode="Markdown")
        token = parts[1].strip()
        clone_bot = Bot(token=token)
        me = await clone_bot.get_me()
        await init_db(me.id)
        await clone_bot.set_my_commands(MENU_COMMANDS)
        clone_dp = create_dispatcher()
        ACTIVE_CLONES[me.id] = asyncio.create_task(clone_dp.start_polling(clone_bot))
        await msg.reply(f"✅ Clone started: @{me.username} (`{me.id}`)", parse_mode="Markdown")

    return dp

async def main():
    main_bot = Bot(token=MAIN_BOT_TOKEN)
    me = await main_bot.get_me()
    await init_db(me.id)
    await main_bot.set_my_commands(MENU_COMMANDS)
    dp = create_dispatcher()
    print(f"Running @{me.username} ({me.id})")
    await dp.start_polling(main_bot)

if __name__ == "__main__":
    asyncio.run(main())
