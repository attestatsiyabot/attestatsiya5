import aiosqlite
import os

DB_PATH = os.getenv("DB_PATH", "bot_database.db")


async def init_db() -> None:
    """Jadvallarni yaratadi (agar mavjud bo'lmasa)."""
    async with aiosqlite.connect(DB_PATH) as conn:
        await conn.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                user_id          INTEGER PRIMARY KEY,
                username         TEXT,
                referral_code    TEXT UNIQUE,
                added_to_private INTEGER NOT NULL DEFAULT 0,
                created_at       TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS referrals (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                new_user_id  INTEGER NOT NULL,
                inviter_id   INTEGER NOT NULL,
                created_at   TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE (new_user_id, inviter_id)
            );
        """)
        await conn.commit()


async def add_user(user_id: int, username: str) -> bool:
    """
    Yangi foydalanuvchini qo'shadi.
    Qaytadi: True — yangi user, False — allaqachon mavjud.
    """
    async with aiosqlite.connect(DB_PATH) as conn:
        cursor = await conn.execute(
            "SELECT 1 FROM users WHERE user_id = ?", (user_id,)
        )
        if await cursor.fetchone():
            return False   # eski user

        await conn.execute(
            "INSERT INTO users (user_id, username, referral_code) VALUES (?, ?, ?)",
            (user_id, username, str(user_id)),
        )
        await conn.commit()
        return True        # yangi user


async def get_user_by_referral_code(ref_code: str) -> int | None:
    """Referral kod bo'yicha user_id'ni qaytaradi."""
    async with aiosqlite.connect(DB_PATH) as conn:
        cursor = await conn.execute(
            "SELECT user_id FROM users WHERE referral_code = ?", (ref_code,)
        )
        row = await cursor.fetchone()
        return row[0] if row else None


async def add_referral(new_user_id: int, inviter_id: int) -> None:
    """Referalni saqlaydi. Duplikat bo'lsa e'tiborsiz qoldiradi (UNIQUE)."""
    async with aiosqlite.connect(DB_PATH) as conn:
        await conn.execute(
            "INSERT OR IGNORE INTO referrals (new_user_id, inviter_id) VALUES (?, ?)",
            (new_user_id, inviter_id),
        )
        await conn.commit()


async def get_referral_count(user_id: int) -> int:
    """Foydalanuvchi taklif qilgan odamlar sonini qaytaradi."""
    async with aiosqlite.connect(DB_PATH) as conn:
        cursor = await conn.execute(
            "SELECT COUNT(*) FROM referrals WHERE inviter_id = ?", (user_id,)
        )
        row = await cursor.fetchone()
        return row[0] if row else 0


async def is_added_to_private(user_id: int) -> bool:
    """Foydalanuvchi yopiq kanalga qo'shilganmi?"""
    async with aiosqlite.connect(DB_PATH) as conn:
        cursor = await conn.execute(
            "SELECT added_to_private FROM users WHERE user_id = ?", (user_id,)
        )
        row = await cursor.fetchone()
        return bool(row[0]) if row else False


async def set_added_to_private(user_id: int) -> None:
    """Foydalanuvchini yopiq kanalga qo'shilgan deb belgilaydi."""
    async with aiosqlite.connect(DB_PATH) as conn:
        await conn.execute(
            "UPDATE users SET added_to_private = 1 WHERE user_id = ?", (user_id,)
        )
        await conn.commit()
