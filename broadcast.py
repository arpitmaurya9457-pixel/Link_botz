import asyncio
import aiosqlite
from aiogram import Router, Bot, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters import Command
from database import get_db_path, is_super_or_admin

router = Router()
BROADCAST_STATE = {}
BROADCAST_QUEUE = {}

def bcast_kb():
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="⏸ Pause/Resume", callback_data="bc_toggle"),
        InlineKeyboardButton(text="❌ Cancel", callback_data="bc_cancel")
    ]])

async def run_broadcast_worker(bot: Bot, chat_id: int, target: Message):
    state = BROADCAST_STATE[bot.id]
    state.update({"paused": False, "cancel": False, "running": True})
    status_msg = await bot.send_message(chat_id, "📢 Broadcast shuru ho raha hai...", reply_markup=bcast_kb())

    async with aiosqlite.connect(get_db_path(bot.id)) as db:
        async with db.execute(
            "SELECT user_id FROM users WHERE user_id NOT IN (SELECT user_id FROM banned_users)"
        ) as cur:
            users = [r[0] for r in await cur.fetchall()]

    sent = failed = 0
    total = len(users)
    for i, uid in enumerate(users, 1):
        while state["paused"] and not state["cancel"]:
            await asyncio.sleep(1)
        if state["cancel"]:
            break
        try:
            await bot.copy_message(
                chat_id=uid,
                from_chat_id=target.chat.id,
                message_id=target.message_id,
                reply_markup=target.reply_markup
            )
            sent += 1
        except Exception:
            failed += 1
        if i % 20 == 0 or i == total:
            await status_msg.edit_text(
                f"📢 Live Broadcast\n✅ {sent} | ❌ {failed} | 📊 {i}/{total}",
                reply_markup=bcast_kb()
            )
        await asyncio.sleep(0.05)

    state["running"] = False
    await status_msg.edit_text(f"✅ Broadcast Done! Sent: {sent} | Failed: {failed}")

    q = BROADCAST_QUEUE.setdefault(bot.id, [])
    if q:
        next_chat, next_target = q.pop(0)
        asyncio.create_task(run_broadcast_worker(bot, next_chat, next_target))

@router.message(Command("broadcast"))
async def start_broadcast(msg: Message, bot: Bot):
    if not await is_super_or_admin(bot.id, msg.from_user.id, "broadcast"):
        return
    if not msg.reply_to_message:
        return await msg.reply("Kisi message ko reply karke `/broadcast` bhejein.", parse_mode="Markdown")

    state = BROADCAST_STATE.setdefault(bot.id, {"paused": False, "cancel": False, "running": False})
    if state["running"]:
        BROADCAST_QUEUE.setdefault(bot.id, []).append((msg.chat.id, msg.reply_to_message))
        return await msg.reply("⏳ Broadcast queue mein add ho gaya.")

    asyncio.create_task(run_broadcast_worker(bot, msg.chat.id, msg.reply_to_message))

@router.callback_query(F.data == "bc_toggle")
async def toggle_bc(cb: CallbackQuery, bot: Bot):
    st = BROADCAST_STATE.get(bot.id)
    if st:
        st["paused"] = not st["paused"]
        await cb.answer("Paused" if st["paused"] else "Resumed")

@router.callback_query(F.data == "bc_cancel")
async def cancel_bc(cb: CallbackQuery, bot: Bot):
    st = BROADCAST_STATE.get(bot.id)
    if st:
        st["cancel"] = True
        await cb.answer("Cancelled")
