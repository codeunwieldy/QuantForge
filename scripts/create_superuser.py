"""Create a superuser for development."""

import asyncio
import sys

from sqlalchemy import select

from app.core.security import hash_password
from app.infrastructure.database import async_session_factory, create_tables
from app.models.user import User


async def main():
    email = sys.argv[1] if len(sys.argv) > 1 else "admin@quantforge.dev"
    password = sys.argv[2] if len(sys.argv) > 2 else "quantforge123"
    display_name = sys.argv[3] if len(sys.argv) > 3 else "Admin"

    await create_tables()

    async with async_session_factory() as session:
        # Check if user exists
        result = await session.execute(select(User).where(User.email == email))
        existing = result.scalar_one_or_none()

        if existing:
            print(f"User {email} already exists (id: {existing.id})")
            return

        user = User(
            email=email,
            password_hash=hash_password(password),
            display_name=display_name,
        )
        session.add(user)
        await session.commit()

        print(f"Created superuser:")
        print(f"  Email: {email}")
        print(f"  Password: {password}")
        print(f"  Display Name: {display_name}")
        print(f"  ID: {user.id}")


if __name__ == "__main__":
    asyncio.run(main())
