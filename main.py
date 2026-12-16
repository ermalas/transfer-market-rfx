
import asyncio
import os
import sqlite3

from aiohttp import web
from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    Message,
    CallbackQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    ReplyKeyboardMarkup,
    KeyboardButton,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder


# =========================
# НАСТРОЙКИ
# =========================

BOT_TOKEN = os.getenv("BOT_TOKEN")
ADMIN_GROUP_ID = int(os.getenv("ADMIN_GROUP_ID", "0"))
PUBLISH_CHANNEL_ID = int(os.getenv("PUBLISH_CHANNEL_ID", "0"))

if not BOT_TOKEN:
    raise RuntimeError("Не задан BOT_TOKEN в переменных Render")

bot = Bot(
    token=BOT_TOKEN,
    default=DefaultBotProperties(parse_mode=ParseMode.HTML)
)

dp = Dispatcher(storage=MemoryStorage())


# =========================
# БАЗА ДАННЫХ
# =========================

db = sqlite3.connect("tm.db")
cursor = db.cursor()

cursor.execute("""
CREATE TABLE IF NOT EXISTS requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    username TEXT,
    category TEXT,
    content TEXT,
    status TEXT DEFAULT 'pending'
)
""")

db.commit()


# =========================
# КАТЕГОРИИ И ПОЛЯ
# =========================

FORMS = {
    "search_players": {
        "name": "⚽ Поиск игроков",
        "fields": ["Название", "P.S."]
    },
    "search_match": {
        "name": "🔎 Поиск товы",
        "fields": ["Название", "P.S."]
    },
    "free_agent": {
        "name": "🆓 Свободный агент",
        "fields": [
            "Roblox nickname",
            "Позиция",
            "Последний клуб"
        ]
    },
    "career_end": {
        "name": "🏁 Завершение карьеры",
        "fields": [
            "Roblox nickname",
            "Причина"
        ]
    },
    "career_return": {
        "name": "🔄 Возвращение карьеры",
        "fields": [
            "Roblox nickname",
            "Последний клуб",
            "Позиция"
        ]
    },
    "club_transfer": {
        "name": "🔁 Переход в клуб",
        "fields": [
            "Roblox nickname",
            "Текущий клуб",
            "Желаемый клуб",
            "Позиция"
        ]
    },
    "position_change": {
        "name": "👟 Смена позиции",
        "fields": [
            "Roblox nickname",
            "Текущая позиция",
            "Новая позиция"
        ]
    },
    "nickname_change": {
        "name": "✏️ Смена никнейма",
        "fields": [
            "Старый никнейм",
            "Новый никнейм"
        ]
    },
    "support": {
        "name": "🛡️ Поддержка",
        "fields": ["Опиши свою проблему"]
    }
}


# =========================
# СОСТОЯНИЯ
# =========================

class Form(StatesGroup):
    filling = State()


# =========================
# КЛАВИАТУРЫ
# =========================

def main_keyboard():
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text="⚽ Поиск игроков"),
                KeyboardButton(text="🔎 Поиск товы")
            ],
            [
                KeyboardButton(text="🆓 Свободный агент"),
                KeyboardButton(text="🏁 Завершение карьеры")
            ],
            [
                KeyboardButton(text="🔄 Возвращение карьеры"),
                KeyboardButton(text="🔁 Переход в клуб")
            ],
            [
                KeyboardButton(text="👟 Смена позиции"),
                KeyboardButton(text="✏️ Смена никнейма")
            ],
            [
                KeyboardButton(text="🛡️ Поддержка")
            ]
        ],
        resize_keyboard=True
    )


def admin_keyboard(request_id):
    builder = InlineKeyboardBuilder()

    builder.row(
        InlineKeyboardButton(
            text="✅ Одобрить",
            callback_data=f"approve:{request_id}"
        ),
        InlineKeyboardButton(
            text="❌ Отклонить",
            callback_data=f"reject:{request_id}"
        )
    )

    return builder.as_markup()


# =========================
# ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ
# =========================

def get_category_by_name(name):
    for key, value in FORMS.items():
        if value["name"] == name:
            return key
    return None


async def start_form(message: Message, state: FSMContext, category: str):
    form = FORMS[category]

    await state.set_state(Form.filling)
    await state.update_data(
        category=category,
        answers=[],
        current_field=0
    )

    first_field = form["fields"][0]

    await message.answer(
        f"<b>{form['name']}</b>\n\n"
        f"Введи: <b>{first_field}</b>\n\n"
        f"Для отмены напиши /cancel"
    )


# =========================
# КОМАНДЫ
# =========================

@dp.message(Command("start"))
async def start(message: Message, state: FSMContext):
    await state.clear()

    await message.answer(
        "👋 <b>Добро пожаловать в FUT TRANSFER MARKET!</b>\n\n"
        "Выбери нужный раздел в меню ниже.",
        reply_markup=main_keyboard()
    )


@dp.message(Command("id"))
async def get_id(message: Message):
    await message.answer(
        f"ID этого чата:\n<code>{message.chat.id}</code>"
    )


@dp.message(Command("cancel"))
async def cancel(message: Message, state: FSMContext):
    await state.clear()

    await message.answer(
        "❌ Заявка отменена.",
        reply_markup=main_keyboard()
    )


# =========================
# НАЧАЛО ЗАЯВКИ
# =========================

@dp.message(F.text)
async def choose_category(message: Message, state: FSMContext):
    category = get_category_by_name(message.text)

    if not category:
        return

    await start_form(message, state, category)


# =========================
# ЗАПОЛНЕНИЕ ЗАЯВКИ
# =========================

@dp.message(Form.filling)
async def process_form(message: Message, state: FSMContext):
    if not message.text:
        await message.answer("Пожалуйста, отправь текст.")
        return

    data = await state.get_data()

    category = data["category"]
    answers = data["answers"]
    current_field = data["current_field"]

    form = FORMS[category]
    fields = form["fields"]

    answers.append(message.text.strip())
    current_field += 1

    if current_field < len(fields):
        await state.update_data(
            answers=answers,
            current_field=current_field
        )

        await message.answer(
            f"Введи: <b>{fields[current_field]}</b>"
        )
        return

    # Все поля заполнены
    content = f"<b>{form['name']}</b>\n\n"

    for field, answer in zip(fields, answers):
        content += f"<b>{field}:</b> {answer}\n"

    username = (
        f"@{message.from_user.username}"
        if message.from_user.username
        else message.from_user.full_name
    )

    cursor.execute(
        """
        INSERT INTO requests (user_id, username, category, content)
        VALUES (?, ?, ?, ?)
        """,
        (
            message.from_user.id,
            username,
            category,
            content
        )
    )

    db.commit()

    request_id = cursor.lastrowid

    admin_text = (
        f"📩 <b>Новая заявка #{request_id}</b>\n\n"
        f"👤 Отправитель: {username}\n"
        f"🆔 ID: <code>{message.from_user.id}</code>\n\n"
        f"{content}"
    )

    try:
        await bot.send_message(
            ADMIN_GROUP_ID,
            admin_text,
            reply_markup=admin_keyboard(request_id)
        )

        await message.answer(
            "✅ <b>Заявка отправлена администраторам!</b>\n\n"
            "Ожидай решения.",
            reply_markup=main_keyboard()
        )

    except Exception as error:
        print("Ошибка отправки в админ-группу:", error)

        await message.answer(
            "⚠️ Не удалось отправить заявку. "
            "Попробуй позже.",
            reply_markup=main_keyboard()
        )

    await state.clear()


# =========================
# ОДОБРЕНИЕ ЗАЯВКИ
# =========================

@dp.callback_query(F.data.startswith("approve:"))
async def approve_request(callback: CallbackQuery):
    if callback.message.chat.id != ADMIN_GROUP_ID:
        await callback.answer("Нет доступа.", show_alert=True)
        return

    request_id = int(callback.data.split(":")[1])

    cursor.execute(
        "SELECT user_id, content, status FROM requests WHERE id = ?",
        (request_id,)
    )
    request = cursor.fetchone()

    if not request:
        await callback.answer("Заявка не найдена.", show_alert=True)
        return

    user_id, content, status = request

    if status != "pending":
        await callback.answer("Эта заявка уже обработана.")
        return

    cursor.execute(
        "UPDATE requests SET status = 'approved' "
        "WHERE id = ? AND status = 'pending'",
        (request_id,)
    )
    db.commit()

    if cursor.rowcount == 0:
        await callback.answer("Заявка уже обработана.")
        return

    try:
        await bot.send_message(
            PUBLISH_CHANNEL_ID,
            content
        )

        await bot.send_message(
            user_id,
            "✅ <b>Твоя заявка одобрена!</b>\n\n"
            "Она опубликована в канале."
        )

        await callback.message.edit_text(
            callback.message.text + "\n\n✅ <b>ОДОБРЕНО</b>"
        )

        await callback.answer("Заявка одобрена!")

    except Exception as error:
        print("Ошибка публикации:", error)

        cursor.execute(
            "UPDATE requests SET status = 'pending' WHERE id = ?",
            (request_id,)
        )
        db.commit()

        await callback.answer(
            "Ошибка публикации. Проверь права бота в канале.",
            show_alert=True
        )


# =========================
# ОТКЛОНЕНИЕ ЗАЯВКИ
# =========================

@dp.callback_query(F.data.startswith("reject:"))
async def reject_request(callback: CallbackQuery):
    if callback.message.chat.id != ADMIN_GROUP_ID:
        await callback.answer("Нет доступа.", show_alert=True)
        return

    request_id = int(callback.data.split(":")[1])

    cursor.execute(
        "SELECT user_id, status FROM requests WHERE id = ?",
        (request_id,)
    )
    request = cursor.fetchone()

    if not request:
        await callback.answer("Заявка не найдена.", show_alert=True)
        return

    user_id, status = request

    if status != "pending":
        await callback.answer("Эта заявка уже обработана.")
        return

    cursor.execute(
        "UPDATE requests SET status = 'rejected' "
        "WHERE id = ? AND status = 'pending'",
        (request_id,)
    )
    db.commit()

    if cursor.rowcount == 0:
        await callback.answer("Заявка уже обработана.")
        return

    try:
        await bot.send_message(
            user_id,
            "❌ <b>Твоя заявка отклонена администрацией.</b>"
        )
    except Exception as error:
        print("Не удалось уведомить пользователя:", error)

    await callback.message.edit_text(
        callback.message.text + "\n\n❌ <b>ОТКЛОНЕНО</b>"
    )

    await callback.answer("Заявка отклонена.")


# =========================
# ВЕБ-СЕРВЕР ДЛЯ RENDER
# =========================

async def health(request):
    return web.Response(text="FUT TRANSFER MARKET is running!")


async def start_web():
    app = web.Application()
    app.router.add_get("/", health)

    runner = web.AppRunner(app)
    await runner.setup()

    port = int(os.environ.get("PORT", 10000))

    site = web.TCPSite(
        runner,
        "0.0.0.0",
        port
    )

    await site.start()

    return runner


# =========================
# ЗАПУСК
# =========================

async def main():
    runner = await start_web()

    try:
        await dp.start_polling(bot)
    finally:
        await runner.cleanup()
        await bot.session.close()
        db.close()


if __name__ == "__main__":
    asyncio.run(main())
