"""Database migration helper script."""

import asyncio
import sys

from app.config import get_settings
from app.infrastructure.database import create_tables, drop_tables


async def main():
    action = sys.argv[1] if len(sys.argv) > 1 else "create"

    if action == "create":
        print("Creating all database tables...")
        await create_tables()
        print("Done.")
    elif action == "drop":
        confirm = input("Are you sure you want to drop all tables? (yes/no): ")
        if confirm.lower() == "yes":
            print("Dropping all database tables...")
            await drop_tables()
            print("Done.")
        else:
            print("Aborted.")
    elif action == "recreate":
        confirm = input("This will DROP and recreate all tables. Continue? (yes/no): ")
        if confirm.lower() == "yes":
            print("Dropping all tables...")
            await drop_tables()
            print("Creating all tables...")
            await create_tables()
            print("Done.")
        else:
            print("Aborted.")
    else:
        print(f"Unknown action: {action}")
        print("Usage: python migrate.py [create|drop|recreate]")


if __name__ == "__main__":
    asyncio.run(main())
