import asyncio
import database as db
from main import main

# DB ni alohida async loop da init qilamiz
asyncio.run(db.init_db())

# run_polling o'zi event loop boshqaradi — to'g'ridan chaqiramiz
main()
