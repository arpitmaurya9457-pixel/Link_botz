import os
import json
import aiosqlite
from config import DB_DIR

os.makedirs(DB_DIR, exist_ok=True)

def get_db_path(bot_id: int) -> str:
    return os.path.join(DB_DIR, f"bot_{bot_id}.db")

async def init_db(bot_id: int):
    async with aiosqlite.connect(get_db_path(bot_id)) as db:
        await db.execute("CREATE TABLE IF NOT EXISTS users (user_id INTEGER PRIMARY KEY)")
        await db.execute("CREATE TABLE IF NOT EXISTS banned_users (user_id INTEGER PRIMARY KEY)")
        await db.execute("""
            CREATE TABLE IF NOT EXISTS admins (
                user_id INTEGER PRIMARY KEY,
                can_broadcast INTEGER DEFAULT 1,
                can_links INTEGER DEFAULT 1,
                can_fsub INTEGER DEFAULT 1,
                can_post INTEGER DEFAULT 1,
                can_backup INTEGER DEFAULT 0
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS channels (
                chat_id INTEGER PRIMARY KEY,
                title TEXT,
                custom_pfp TEXT,
                is_post_target INTEGER DEFAULT 1
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS fsub (
                chat_id INTEGER PRIMARY KEY,
                title TEXT,
                invite_link TEXT,
                is_request INTEGER DEFAULT 0
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS links (
                code TEXT PRIMARY KEY,
                target_url TEXT,
                title TEXT,
                pfp_file_id TEXT,
                is_channel INTEGER DEFAULT 0,
                chat_id INTEGER
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS join_requests (
                user_id INTEGER,
                chat_id INTEGER,
                PRIMARY KEY (user_id, chat_id)
            )
        """)
        await db.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)")
        await db.commit()

async def is_super_or_admin(bot_id: int, user_id: int, perm: str | None = None) -> bool:
    from config import SUPER_OWNER_ID
    if user_id == SUPER_OWNER_ID:
        return True
    async with aiosqlite.connect(get_db_path(bot_id)) as db:
        async with db.execute(
            "SELECT can_broadcast, can_links, can_fsub, can_post, can_backup FROM admins WHERE user_id=?",
            (user_id,)
        ) as cur:
            row = await cur.fetchone()
    if not row:
        return False
    if perm is None:
        return True
    mapping = {
        "broadcast": row[0],
        "links": row[1],
        "fsub": row[2],
        "post": row[3],
        "backup": row[4],
    }
    return bool(mapping.get(perm, 0))

async def export_backup(bot_id: int) -> str:
    data = {}
    async with aiosqlite.connect(get_db_path(bot_id)) as db:
        for table in ["users", "banned_users", "admins", "channels", "fsub", "links", "join_requests", "settings"]:
            async with db.execute(f"SELECT * FROM {table}") as cursor:
                cols = [d[0] for d in cursor.description]
                rows = await cursor.fetchall()
                data[table] = [dict(zip(cols, row)) for row in rows]
    path = os.path.join(DB_DIR, f"backup_{bot_id}.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    return path

async def import_backup(bot_id: int, json_path: str):
    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    async with aiosqlite.connect(get_db_path(bot_id)) as db:
        for table, rows in data.items():
            await db.execute(f"DELETE FROM {table}")
            if not rows:
                continue
            cols = ", ".join(rows[0].keys())
            placeholders = ", ".join(["?"] * len(rows[0]))
            for r in rows:
                await db.execute(f"INSERT INTO {table} ({cols}) VALUES ({placeholders})", tuple(r.values()))
        await db.commit()
