import asyncio
from app.database import get_session
from sqlalchemy import text

async def migrate():
    async for s in get_session():
        await s.execute(text('ALTER TABLE "user" ADD COLUMN IF NOT EXISTS username VARCHAR;'))
        await s.execute(text('ALTER TABLE "user" ADD COLUMN IF NOT EXISTS hashed_password VARCHAR;'))
        await s.execute(text('ALTER TABLE "user" ADD COLUMN IF NOT EXISTS has_credentials BOOLEAN DEFAULT FALSE;'))
        await s.execute(text('CREATE UNIQUE INDEX IF NOT EXISTS ix_user_username ON "user"(username) WHERE username IS NOT NULL;'))
        await s.commit()
        print('Postgres user table migration successful!')
        break

if __name__ == "__main__":
    asyncio.run(migrate())
