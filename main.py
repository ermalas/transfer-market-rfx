
import os
import sqlite3
import html
import asyncio

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import (
    Message, CallbackQuery, ReplyKeyboardMarkup,
    KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton
)
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

TOKEN = os.getenv("BOT_TOKEN")
ADMIN_GROUP_ID = os.getenv("ADMIN_GROUP_ID")

if not TOKEN:
    raise RuntimeError("Не задан BOT_TOKEN")
if not ADMIN_GROUP_ID:
    raise RuntimeError("Не задан ADMIN_GROUP_ID")

ADMIN_GROUP_ID = int(ADMIN_GROUP_ID)

bot = Bot(
    TOKEN,
    default=DefaultBotProperties(parse_mode=ParseMode.HTML)
)
dp = Dispatcher(storage=MemoryStorage())

db = sqlite3.connect("tm.db")
db.execute("""
CREATE TABLE IF NOT EXISTS requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    category TEXT,
    content TEXT,
    status TEXT DEFAULT 'pending'
)
""")
db.commit()

MENU = [
    ["⚽ Поиск игроков", "🔎 Поиск товы"],
    ["🆓 Свободный агент", "🏁 Завершение карьеры"],
    ["🔄 Возвращение карьеры", "🔁 Переход в клуб"],
    ["👟 Смена позиции", "✏️ Смена никнейма"],
    ["🛡️ Поддержка"]
]

keyboard = ReplyKeyboardMarkup(
    keyboard=[[KeyboardButton(text=x) for x in row] for row in MENU],
    resize_keyboard=True
)

class Form(StatesGroup):
    filling = State()

FORMS = {
    "⚽ Поиск игроков": [
        "Название объявления:",
        "P.S.:"
    ],
    "🔎 Поиск товы": [
        "Клуб:",
        "Формат матча (например, 5x5):",
        "Время:"
    ],
    "🆓 Свободный агент": [
        "Твой Roblox никнейм:",
        "Игровая позиция:",
        "Последний клуб:"
    ],
    "🏁 Завершение карьеры": [
        "Твой Roblox никнейм:",
        "Причина завершения карьеры:"
    ],
    "🔄 Возвращение карьеры": [
        "Твой Roblox никнейм:",
        "Последний клуб:",
        "Игровая позиция:"
    ],
    "🔁 Переход в клуб": [
        "Твой Roblox никнейм:",
        "Текущий клуб:",
        "Желаемый клуб:",
        "Игровая позиция:"
    ],
    "👟 Смена позиции": [
        "Твой Roblox никнейм:",
        "Текущая позиция:",
        "Новая позиция:"
    ],
    "✏️ Смена никнейма": [
        "Старый никнейм:",
        "Новый никнейм:"
    ],
    "🛡️ Поддержка": [
        "Опиши своё обращение:"
    ]
}

class Request:
    pass

@dp.message(Command("start"))
async def start(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "⚽ <b>FUT TRANSFER MARKET</b>\n\n"
        "Добро пожаловать в официальный бот ТМ по Roblox RFX!\n\n"
        "Выбери нужный раздел:",
        reply_markup=keyboard
    )

@dp.message(Command("id"))
async def get_id(message: Message):
    await message.answer(f"ID этого чата: <code>{message.chat.id}</code>")

@dp.message(Command("cancel"))
async def cancel(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("Заявка отменена.", reply_markup=keyboard)

@dp.message(F.text.in_(FORMS.keys()))
async def begin_form(message: Message, state: FSMContext):
    category = message.text
    await state.update_data(
        category=category,
        questions=FORMS[category],
        answers=[],
        step=0
    )
    await state.set_state(Form.filling)
    await message.answer(
        f"<b>{html.escape(category)}</b>\n\n"
        f"{FORMS[category][0]}\n\n"
        "Для отмены напиши /cancel"
    )

@dp.message(Form.filling)
async def process_form(message: Message, state: FSMContext):
    if not message.text:
        await message.answer("Пожалуйста, отправь ответ текстом.")
        return

    data = await state.get_data()
    answers = data["answers"]
    questions = data["questions"]
    step = data["step"]

    answers.append(message.text.strip())
    step += 1

    if step < len(questions):
        await state.update_data(answers=answers, step=step)
        await message.answer(questions[step])
        return

    category = data["category"]
    content = "\n".join(
        f"<b>{html.escape(q)}</b> {html.escape(a)}"
        for q, a in zip(questions, answers)
    )

    cursor = db.execute(
        "INSERT INTO requests (user_id, category, content) VALUES (?, ?, ?)",
        (message.from_user.id, category, content)
    )
    db.commit()
    request_id = cursor.lastrowid

    admin_keyboard = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(
            text="✅ Одобрить",
            callback_data=f"approve:{request_id}"
        ),
        InlineKeyboardButton(
            text="❌ Отклонить",
            callback_data=f"reject:{request_id}"
        )
    ]])

    username = (
        f"@{message.from_user.username}"
        if message.from_user.username else "Не указан"
    )

    admin_text = (
        f"📥 <b>НОВАЯ ЗАЯВКА #{request_id}</b>\n\n"
        f"📌 Раздел: {html.escape(category)}\n"
        f"👤 Пользователь: {username}\n"
        f"🆔 ID: <code>{message.from_user.id}</code>\n\n"
        f"{content}"
    )

    try:
        await bot.send_message(
            ADMIN_GROUP_ID,
            admin_text,
            reply_markup=admin_keyboard
        )
    except Exception:
        db.execute(
            "DELETE FROM requests WHERE id = ?", (request_id,)
        )
        db.commit()
        await message.answer(
            "Не удалось отправить заявку администрации. "
            "Проверь, добавлен ли бот в группу и правильно ли указан ID."
        )
        await state.clear()
        return

    await message.answer(
        f"✅ <b>Заявка #{request_id} отправлена!</b>\n\n"
        "Ожидай решения администрации.",
        reply_markup=keyboard
    )
    await state.clear()

@dp.callback_query(F.data.startswith(("approve:", "reject:")))
async def decide_request(callback: CallbackQuery):
    if callback.message.chat.id != ADMIN_GROUP_ID:
        await callback.answer("Эта кнопка доступна только в группе.", show_alert=True)
        return

    action, request_id = callback.data.split(":")
    request_id = int(request_id)

    row = db.execute(
        "SELECT user_id, status FROM requests WHERE id = ?",
        (request_id,)
    ).fetchone()

    if not row:
        await callback.answer("Заявка не найдена.", show_alert=True)
        return

    user_id, status = row

    if status != "pending":
        await callback.answer("Эта заявка уже обработана.", show_alert=True)
        return

    new_status = "approved" if action == "approve" else "rejected"

    db.execute(
        "UPDATE requests SET status = ? WHERE id = ? AND status = 'pending'",
        (new_status, request_id)
    )
    db.commit()

    if action == "approve":
        result = "✅ ОДОБРЕНА"
        user_text = (
            f"✅ Твоя заявка #{request_id} одобрена администрацией ТМ!"
        )
    else:
        result = "❌ ОТКЛОНЕНА"
        user_text = (
            f"❌ Твоя заявка #{request_id} отклонена администрацией ТМ."
        )

    try:
        await bot.send_message(user_id, user_text)
    except Exception:
        pass

    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer(
        f"Заявка #{request_id}: <b>{result}</b>\n"
        f"Решение принял: {html.escape(callback.from_user.full_name)}"
    )
    await callback.answer("Решение сохранено!")

async def main():
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
