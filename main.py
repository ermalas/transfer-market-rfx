
import os
import html
import sqlite3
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
PUBLISH_CHANNEL_ID = os.getenv("PUBLISH_CHANNEL_ID")

if not TOKEN or not ADMIN_GROUP_ID or not PUBLISH_CHANNEL_ID:
    raise RuntimeError(
        "Добавь BOT_TOKEN, ADMIN_GROUP_ID и PUBLISH_CHANNEL_ID в Render"
    )

ADMIN_GROUP_ID = int(ADMIN_GROUP_ID)
PUBLISH_CHANNEL_ID = int(PUBLISH_CHANNEL_ID)

bot = Bot(
    TOKEN,
    default=DefaultBotProperties(parse_mode=ParseMode.HTML)
)
dp = Dispatcher(storage=MemoryStorage())

db = sqlite3.connect("tm.db", check_same_thread=False)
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
    keyboard=[
        [KeyboardButton(text=x) for x in row]
        for row in MENU
    ],
    resize_keyboard=True
)

class Form(StatesGroup):
    filling = State()

FORMS = {
    "⚽ Поиск игроков": [
        "Название:",
        "P.S.:"
    ],
    "🔎 Поиск товы": [
        "Название:",
        "P.S.:"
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
    await message.answer(
        f"ID этого чата: <code>{message.chat.id}</code>"
    )

@dp.message(Command("cancel"))
async def cancel(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "Заявка отменена.",
        reply_markup=keyboard
    )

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
        await message.answer("Отправь ответ текстом.")
        return

    data = await state.get_data()
    answers = data["answers"]
    questions = data["questions"]
    step = data["step"]

    answers.append(message.text.strip())
    step += 1

    if step < len(questions):
        await state.update_data(
            answers=answers,
            step=step
        )
        await message.answer(questions[step])
        return

    category = data["category"]

    content = "\n".join(
        f"<b>{html.escape(q)}</b> {html.escape(a)}"
        for q, a in zip(questions, answers)
    )

    cursor = db.execute(
        """
        INSERT INTO requests (user_id, category, content)
        VALUES (?, ?, ?)
        """,
        (message.from_user.id, category, content)
    )
    db.commit()

    request_id = cursor.lastrowid

    username = (
        f"@{html.escape(message.from_user.username)}"
        if message.from_user.username
        else "Не указан"
    )

    admin_keyboard = InlineKeyboardMarkup(
        inline_keyboard=[[
            InlineKeyboardButton(
                text="✅ Одобрить",
                callback_data=f"approve:{request_id}"
            ),
            InlineKeyboardButton(
                text="❌ Отклонить",
                callback_data=f"reject:{request_id}"
            )
        ]]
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
            "DELETE FROM requests WHERE id = ?",
            (request_id,)
        )
        db.commit()

        await message.answer(
            "Не удалось отправить заявку. "
            "Проверь настройки группы администрации."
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
        await callback.answer(
            "Кнопка доступна только в группе администрации.",
            show_alert=True
        )
        return

    action, request_id = callback.data.split(":")
    request_id = int(request_id)

    row = db.execute(
        "SELECT user_id, category, content, status "
        "FROM requests WHERE id = ?",
        (request_id,)
    ).fetchone()

    if not row:
        await callback.answer(
            "Заявка не найдена.",
            show_alert=True
        )
        return

    user_id, category, content, status = row

    if status != "pending":
        await callback.answer(
            "Заявка уже обработана.",
            show_alert=True
        )
        return

    if action == "approve":

        # Сначала публикуем заявку в канале
        publication = (
            f"⚽ <b>FUT TRANSFER MARKET</b>\n\n"
            f"📌 <b>{html.escape(category)}</b>\n\n"
            f"{content}\n\n"
            f"━━━━━━━━━━━━━━\n"
            f"🛡️ <b>FUT TRANSFER MARKET | RFX</b>"
        )

        try:
            await bot.send_message(
                PUBLISH_CHANNEL_ID,
                publication
            )
        except Exception as error:
            await callback.answer(
                "Не удалось опубликовать. Проверь права бота в канале.",
                show_alert=True
            )
            return

        new_status = "approved"
        result = "✅ ОДОБРЕНА И ОПУБЛИКОВАНА"
        user_text = (
            f"✅ Твоя заявка #{request_id} одобрена "
            "и опубликована в канале ТМ!"
        )

    else:
        new_status = "rejected"
        result = "❌ ОТКЛОНЕНА"
        user_text = (
            f"❌ Твоя заявка #{request_id} отклонена администрацией ТМ."
        )

    cursor = db.execute(
        """
        UPDATE requests
        SET status = ?
        WHERE id = ? AND status = 'pending'
        """,
        (new_status, request_id)
    )
    db.commit()

    if cursor.rowcount == 0:
        await callback.answer(
            "Заявка уже обработана.",
            show_alert=True
        )
        return

    try:
        await bot.send_message(user_id, user_text)
    except Exception:
        pass

    await callback.message.edit_reply_markup(
        reply_markup=None
    )

    await callback.message.answer(
        f"Заявка #{request_id}: <b>{result}</b>\n"
        f"Решение принял: "
        f"{html.escape(callback.from_user.full_name)}"
    )

    await callback.answer("Решение сохранено!")


async def main():
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
