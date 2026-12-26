# ============================================================
#  БОТ КЛАНА PAYK (Oxide Mobile) — ФИНАЛ v22
#  до 3 фото к задачам + редактирование картинок
# ============================================================

import asyncio
import json
import logging
import os
import psycopg2
from psycopg2.extras import RealDictCursor
from aiohttp import web

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    Message, CallbackQuery,
    InlineKeyboardMarkup, InlineKeyboardButton,
    InputMediaPhoto
)

# ---------------- КОНФИГ ----------------
BOT_TOKEN = "9045606533:AAEVV_OlMv8DrPZxAi4F1YTvF45-DQnWxhQ"
DB_URL = "postgresql://neondb_owner:npg_GT6OeRCMvVU7@ep-round-bread-bow0xuiq-pooler.c-11.us-east-2.aws.neon.tech/neondb?sslmode=require&channel_binding=require"
ADMIN_IDS = [8875219736, 8194562381]

CATEGORIES = ["Фарм", "Разведка", "Крафт", "Билд", "Рейд", "Другое"]
CAT_ICONS = {"Фарм": "🧺", "Разведка": "🔍", "Крафт": "🔧", "Билд": "🏗️", "Рейд": "⚔️", "Другое": "📦"}

logging.basicConfig(level=logging.INFO)
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

# ---------------- БАЗА ----------------
def db_conn():
    return psycopg2.connect(DB_URL, cursor_factory=RealDictCursor)

def init_db():
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("""
            CREATE TABLE IF NOT EXISTS applications (
                id SERIAL PRIMARY KEY,
                tg_id BIGINT NOT NULL,
                username TEXT,
                name TEXT,
                nickname TEXT,
                age INTEGER,
                city TEXT,
                hours_played TEXT,
                donation TEXT,
                strengths TEXT,
                favorite_activity TEXT,
                status TEXT DEFAULT 'pending',
                created_at TIMESTAMP DEFAULT NOW()
            );
            CREATE TABLE IF NOT EXISTS members (
                id SERIAL PRIMARY KEY,
                tg_id BIGINT UNIQUE NOT NULL,
                username TEXT,
                name TEXT,
                nickname TEXT,
                age INTEGER,
                city TEXT,
                hours_played TEXT,
                donation TEXT,
                strengths TEXT,
                favorite_activity TEXT,
                joined_at TIMESTAMP DEFAULT NOW()
            );
            CREATE TABLE IF NOT EXISTS tasks (
                id SERIAL PRIMARY KEY,
                text TEXT NOT NULL,
                target_tg_id BIGINT,
                target_nickname TEXT,
                is_personal BOOLEAN DEFAULT FALSE,
                image_id TEXT,
                image_ids TEXT,
                category TEXT,
                created_at TIMESTAMP DEFAULT NOW(),
                is_done BOOLEAN DEFAULT FALSE
            );
            CREATE TABLE IF NOT EXISTS relations (
                id SERIAL PRIMARY KEY,
                name TEXT NOT NULL,
                kind TEXT NOT NULL,
                description TEXT,
                image_id TEXT,
                created_at TIMESTAMP DEFAULT NOW()
            );
            CREATE TABLE IF NOT EXISTS raids (
                id SERIAL PRIMARY KEY,
                clan_name TEXT NOT NULL,
                coordinates TEXT,
                people_count TEXT,
                force_estimate TEXT,
                raid_role TEXT,
                description TEXT,
                image_id TEXT NOT NULL,
                status TEXT DEFAULT 'pending',
                submitted_by BIGINT,
                created_at TIMESTAMP DEFAULT NOW()
            );
            """)
            cur.execute("ALTER TABLE tasks ADD COLUMN IF NOT EXISTS is_personal BOOLEAN DEFAULT FALSE;")
            cur.execute("ALTER TABLE tasks ADD COLUMN IF NOT EXISTS is_done BOOLEAN DEFAULT FALSE;")
            cur.execute("ALTER TABLE tasks ADD COLUMN IF NOT EXISTS image_id TEXT;")
            cur.execute("ALTER TABLE tasks ADD COLUMN IF NOT EXISTS image_ids TEXT;")
            cur.execute("ALTER TABLE tasks ADD COLUMN IF NOT EXISTS category TEXT;")
            cur.execute("ALTER TABLE raids ADD COLUMN IF NOT EXISTS status TEXT DEFAULT 'pending';")
            cur.execute("ALTER TABLE raids ADD COLUMN IF NOT EXISTS submitted_by BIGINT;")
        conn.commit()

# ---------------- ПРАВИЛА ----------------
RULES_TEXT = (
    "🛡️ <b>ПРАВИЛА КЛАНА PAYK</b>\n\n"
    "<b>Требования:</b>\n"
    "1) Уровень 10+\n"
    "2) Возраст 15+\n"
    "3) Онлайн 2–3 часа в день\n\n"
    "• Обязательный онлайн. Требуется проводить в игре не менее 2 часов в день "
    "(если есть важные мероприятия — желательно предупреждать).\n"
    "• Все ресурсы клана считаются коллективной собственностью.\n"
    "• Запрет на разглашение информации. Строго пресекается распространение "
    "численности и местонахождения клана.\n"
    "• Всякое содействие процветанию клана поощряется, а действия, мешающие "
    "этому, — наказываются.\n\n"
    "<i>Нарушение правил может повлечь за собой различные санкции — "
    "от выговора до исключения из клана.</i>"
)

# ---------------- СОСТОЯНИЯ ----------------
class ApplicationForm(StatesGroup):
    name = State()
    nickname = State()
    age = State()
    city = State()
    hours_played = State()
    donation = State()
    strengths = State()
    favorite_activity = State()

class TaskForm(StatesGroup):
    text = State()
    category = State()
    choose_target = State()
    image = State()

class TaskEditForm(StatesGroup):
    new_text = State()
    new_images = State()

class RelationForm(StatesGroup):
    name = State()
    kind = State()
    description = State()
    image = State()

class RaidForm(StatesGroup):
    clan_name = State()
    coordinates = State()
    people_count = State()
    force_estimate = State()
    raid_role = State()
    description = State()
    image = State()

class BroadcastForm(StatesGroup):
    text = State()
    image = State()

# ---------------- ХЕЛПЕРЫ ----------------
def is_member(tg_id: int) -> bool:
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM members WHERE tg_id = %s", (tg_id,))
            return cur.fetchone() is not None

def back_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="back_main")]
    ])

def main_menu_kb(tg_id: int):
    is_adm = tg_id in ADMIN_IDS
    rows = []
    if is_member(tg_id):
        rows.append([InlineKeyboardButton(text="👤 Мой профиль", callback_data="my_profile")])
        rows.append([InlineKeyboardButton(text="👥 Соклановцы", callback_data="members_list")])
        rows.append([InlineKeyboardButton(text="🎯 Мои задачи", callback_data="my_tasks")])
        rows.append([InlineKeyboardButton(text="🗺️ Разведданные", callback_data="raids_list")])
        rows.append([InlineKeyboardButton(text="📝 Подать разведданные", callback_data="submit_raid")])
        rows.append([InlineKeyboardButton(text="🤝 Альянсы/Враги", callback_data="relations_list")])
    else:
        rows.append([InlineKeyboardButton(text="📝 Подать заявку", callback_data="apply")])
    if is_adm:
        rows.append([InlineKeyboardButton(text="🛠 Админ-панель", callback_data="admin_panel")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def admin_decision_kb(app_id: int):
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="✅ Принять", callback_data=f"accept:{app_id}"),
            InlineKeyboardButton(text="❌ Отклонить", callback_data=f"reject:{app_id}")
        ]
    ])

def raid_decision_kb(raid_id: int):
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="✅ Принять", callback_data=f"raid_accept:{raid_id}"),
            InlineKeyboardButton(text="❌ Отклонить", callback_data=f"raid_reject:{raid_id}")
        ]
    ])

def admin_panel_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ Добавить общую задачу", callback_data="admin_add_task_global")],
        [InlineKeyboardButton(text="➕ Добавить личную задачу", callback_data="admin_add_task_personal")],
        [InlineKeyboardButton(text="📋 Все задачи (ред/удалить)", callback_data="admin_tasks_all")],
        [InlineKeyboardButton(text="📋 Анкеты (все заявки)", callback_data="admin_apps")],
        [InlineKeyboardButton(text="👥 Удалить участника", callback_data="admin_members_del")],
        [InlineKeyboardButton(text="📢 Рассылка клану", callback_data="admin_broadcast")],
        [InlineKeyboardButton(text="➕ Добавить альянс/врага", callback_data="admin_add_relation")],
        [InlineKeyboardButton(text="🗑 Удалить альянс/врага", callback_data="admin_del_relation")],
        [InlineKeyboardButton(text="📋 Заявки на разведку", callback_data="admin_raids_pending")],
        [InlineKeyboardButton(text="🗑 Удалить разведку", callback_data="admin_raids_del")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="back_main")]
    ])

def category_kb():
    rows = []
    for i in range(0, len(CATEGORIES), 2):
        row = []
        for c in CATEGORIES[i:i+2]:
            row.append(InlineKeyboardButton(text=f"{CAT_ICONS[c]} {c}", callback_data=f"cat:{c}"))
        rows.append(row)
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="back_main")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

# ---------------- /start ----------------
@dp.message(Command("start"))
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(RULES_TEXT, parse_mode="HTML", reply_markup=main_menu_kb(message.from_user.id))

@dp.callback_query(F.data == "back_main")
async def back_main(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await state.clear()
    await callback.message.answer("🏠 Главное меню:", reply_markup=main_menu_kb(callback.from_user.id))

# ---------------- ПОДАЧА ЗАЯВКИ ----------------
@dp.callback_query(F.data == "apply")
async def start_application(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    if is_member(callback.from_user.id):
        await callback.message.answer("Ты уже участник клана PAYK. ✅", reply_markup=back_kb())
        return
    await state.set_state(ApplicationForm.name)
    await callback.message.answer("📝 <b>Анкета</b>\n\n1/8. Как тебя зовут (имя)?", parse_mode="HTML", reply_markup=back_kb())

@dp.message(ApplicationForm.name)
async def form_name(message: Message, state: FSMContext):
    await state.update_data(name=message.text.strip())
    await state.set_state(ApplicationForm.nickname)
    await message.answer("2/8. Твой игровой ник?")

@dp.message(ApplicationForm.nickname)
async def form_nickname(message: Message, state: FSMContext):
    await state.update_data(nickname=message.text.strip())
    await state.set_state(ApplicationForm.age)
    await message.answer("3/8. Сколько тебе лет? (число)")

@dp.message(ApplicationForm.age)
async def form_age(message: Message, state: FSMContext):
    if not message.text.strip().isdigit():
        await message.answer("Нужно число. Введи возраст:")
        return
    await state.update_data(age=int(message.text.strip()))
    await state.set_state(ApplicationForm.city)
    await message.answer("4/8. Из какого ты города?")

@dp.message(ApplicationForm.city)
async def form_city(message: Message, state: FSMContext):
    await state.update_data(city=message.text.strip())
    await state.set_state(ApplicationForm.hours_played)
    await message.answer("5/8. Стаж игры в Oxide — сколько часов?")

@dp.message(ApplicationForm.hours_played)
async def form_hours(message: Message, state: FSMContext):
    await state.update_data(hours_played=message.text.strip())
    await state.set_state(ApplicationForm.donation)
    await message.answer("6/8. Какой есть донат?")

@dp.message(ApplicationForm.donation)
async def form_donation(message: Message, state: FSMContext):
    await state.update_data(donation=message.text.strip())
    await state.set_state(ApplicationForm.strengths)
    await message.answer("7/8. Твои сильные стороны?")

@dp.message(ApplicationForm.strengths)
async def form_strengths(message: Message, state: FSMContext):
    await state.update_data(strengths=message.text.strip())
    await state.set_state(ApplicationForm.favorite_activity)
    await message.answer("8/8. Чем нравится заниматься в Oxide и что хорошо получается?")

@dp.message(ApplicationForm.favorite_activity)
async def form_favorite(message: Message, state: FSMContext):
    await state.update_data(favorite_activity=message.text.strip())
    data = await state.get_data()
    await state.clear()
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                INSERT INTO applications
                (tg_id, username, name, nickname, age, city, hours_played,
                 donation, strengths, favorite_activity)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                RETURNING id
            """, (
                message.from_user.id, message.from_user.username,
                data.get("name"), data.get("nickname"), data.get("age"),
                data.get("city"), data.get("hours_played"), data.get("donation"),
                data.get("strengths"), data.get("favorite_activity")
            ))
            app_id = cur.fetchone()["id"]
        conn.commit()
    await message.answer("✅ Заявка отправлена! Жди решения лидера.", reply_markup=back_kb())
    text = (
        f"🆕 <b>Новая заявка #{app_id}</b>\n\n"
        f"Имя: {data.get('name')}\n"
        f"Ник: {data.get('nickname')}\n"
        f"Возраст: {data.get('age')}\n"
        f"Город: {data.get('city')}\n"
        f"Стаж в Oxide: {data.get('hours_played')}\n"
        f"Донат: {data.get('donation')}\n"
        f"Сильные стороны: {data.get('strengths')}\n"
        f"Любимое занятие: {data.get('favorite_activity')}\n\n"
        f"<i>ID пользователя: {message.from_user.id}</i>"
    )
    for admin_id in ADMIN_IDS:
        try:
            await bot.send_message(admin_id, text, parse_mode="HTML", reply_markup=admin_decision_kb(app_id))
        except Exception:
            pass

# ---------------- ПРИНЯТЬ / ОТКЛОНИТЬ ЗАЯВКУ ----------------
@dp.callback_query(F.data.startswith("accept:"))
async def accept_app(callback: CallbackQuery):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("Нет прав", show_alert=True)
        return
    app_id = int(callback.data.split(":")[1])
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM applications WHERE id = %s", (app_id,))
            app = cur.fetchone()
            if not app:
                await callback.answer("Заявка не найдена", show_alert=True)
                return
            cur.execute("""
                INSERT INTO members
                (tg_id, username, name, nickname, age, city, hours_played,
                 donation, strengths, favorite_activity)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT (tg_id) DO NOTHING
            """, (
                app["tg_id"], app["username"], app["name"], app["nickname"],
                app["age"], app["city"], app["hours_played"], app["donation"],
                app["strengths"], app["favorite_activity"]
            ))
            cur.execute("UPDATE applications SET status = 'accepted' WHERE id = %s", (app_id,))
        conn.commit()
    await callback.message.edit_text(callback.message.text + "\n\n✅ <b>ПРИНЯТ</b>", parse_mode="HTML")
    try:
        await bot.send_message(app["tg_id"], "🎉 Поздравляем! Твоя заявка в клан PAYK принята. Добро пожаловать!\n\nНажми /start, чтобы открыть меню.")
    except Exception:
        pass

@dp.callback_query(F.data.startswith("reject:"))
async def reject_app(callback: CallbackQuery):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("Нет прав", show_alert=True)
        return
    app_id = int(callback.data.split(":")[1])
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM applications WHERE id = %s", (app_id,))
            app = cur.fetchone()
            cur.execute("UPDATE applications SET status = 'rejected' WHERE id = %s", (app_id,))
        conn.commit()
    await callback.message.edit_text(callback.message.text + "\n\n❌ <b>ОТКЛОНЕН</b>", parse_mode="HTML")
    if app:
        try:
            await bot.send_message(app["tg_id"], "😔 К сожалению, твоя заявка в клан PAYK отклонена.")
        except Exception:
            pass

# ---------------- СОКЛАНОВЦЫ ----------------
@dp.callback_query(F.data == "members_list")
async def show_members(callback: CallbackQuery):
    await callback.answer()
    if not is_member(callback.from_user.id):
        await callback.message.answer("Доступно только участникам клана.", reply_markup=back_kb())
        return
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT tg_id, nickname, name FROM members ORDER BY id DESC")
            rows = cur.fetchall()
    if not rows:
        await callback.message.answer("Участников пока нет.", reply_markup=back_kb())
        return
    kb_rows = []
    for m in rows:
        kb_rows.append([InlineKeyboardButton(
            text=f"👤 {m['nickname']} ({m['name']})",
            callback_data=f"member_card:{m['tg_id']}"
        )])
    kb_rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="back_main")])
    await callback.message.answer(
        "👥 <b>Соклановцы</b>\n\nВыбери участника:",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=kb_rows)
    )

@dp.callback_query(F.data.startswith("member_card:"))
async def member_card(callback: CallbackQuery):
    await callback.answer()
    tg_id = int(callback.data.split(":")[1])
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM members WHERE tg_id = %s", (tg_id,))
            m = cur.fetchone()
    if not m:
        await callback.message.answer("Участник не найден.", reply_markup=back_kb())
        return
    txt = (
        f"👤 <b>{m['nickname']}</b> ({m['name']})\n"
        f"Возраст: {m['age']}\nГород: {m['city']}\n"
        f"Стаж: {m['hours_played']}\nДонат: {m['donation']}\n"
        f"Сильные: {m['strengths']}\nЛюбимое: {m['favorite_activity']}"
    )
    btns = [[InlineKeyboardButton(text="💬 Написать", url=f"tg://user?id={m['tg_id']}")]]
    if callback.from_user.id in ADMIN_IDS:
        btns.append([InlineKeyboardButton(text="➕ Дать личную задачу", callback_data=f"assign_to:{m['tg_id']}")])
    btns.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="members_list")])
    await callback.message.answer(txt, parse_mode="HTML", reply_markup=InlineKeyboardMarkup(inline_keyboard=btns))

@dp.callback_query(F.data.startswith("assign_to:"))
async def assign_to(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("Нет прав", show_alert=True)
        return
    target_id = int(callback.data.split(":")[1])
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT nickname FROM members WHERE tg_id = %s", (target_id,))
            row = cur.fetchone()
    target_nick = row["nickname"] if row else "—"
    await state.update_data(global_task=False, target_tg_id=target_id,
                            target_nickname=target_nick, is_personal=True)
    await state.set_state(TaskForm.text)
    await callback.message.answer(
        f"🔹 Личная задача для <b>{target_nick}</b>.\n\nВведи <b>текст задачи</b>:",
        parse_mode="HTML"
    )

# ---------------- МОЙ ПРОФИЛЬ ----------------
@dp.callback_query(F.data == "my_profile")
async def my_profile(callback: CallbackQuery):
    await callback.answer()
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM members WHERE tg_id = %s", (callback.from_user.id,))
            m = cur.fetchone()
    if not m:
        await callback.message.answer("Ты пока не участник клана.", reply_markup=back_kb())
        return
    txt = (
        f"👤 <b>Мой профиль</b>\n\n"
        f"Имя: {m['name']}\nНик: {m['nickname']}\n"
        f"Возраст: {m['age']}\nГород: {m['city']}\n"
        f"Стаж: {m['hours_played']}\nДонат: {m['donation']}\n"
        f"Сильные: {m['strengths']}\nЛюбимое: {m['favorite_activity']}"
    )
    await callback.message.answer(txt, parse_mode="HTML", reply_markup=back_kb())

# ---------------- МОИ ЗАДАЧИ ----------------
@dp.callback_query(F.data == "my_tasks")
async def my_tasks(callback: CallbackQuery):
    await callback.answer()
    if not is_member(callback.from_user.id):
        await callback.message.answer("Доступно только участникам клана.", reply_markup=back_kb())
        return
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT id, text, category, is_done, is_personal
                FROM tasks
                WHERE target_tg_id = %s OR target_tg_id IS NULL
                ORDER BY is_done ASC, id DESC
            """, (callback.from_user.id,))
            rows = cur.fetchall()
    if not rows:
        await callback.message.answer("🎯 У тебя пока нет задач.", reply_markup=back_kb())
        return
    kb_rows = []
    for t in rows:
        cat = CAT_ICONS.get(t.get("category"), "📌")
        status = "✅" if t.get("is_done") else "⏳"
        short = t["text"][:40].replace("\n", " ")
        kb_rows.append([InlineKeyboardButton(
            text=f"{status} {cat} #{t['id']} {short}",
            callback_data=f"task_card:{t['id']}"
        )])
    kb_rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="back_main")])
    await callback.message.answer(
        "🎯 <b>Твои задачи</b>\n\nВыбери задачу:",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=kb_rows)
    )

@dp.callback_query(F.data.startswith("task_card:"))
async def task_card(callback: CallbackQuery):
    await callback.answer()
    tid = int(callback.data.split(":")[1])
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM tasks WHERE id = %s", (tid,))
            t = cur.fetchone()
    if not t:
        await callback.message.answer("Задача не найдена.", reply_markup=back_kb())
        return
    await send_task_card(callback.from_user.id, callback.message, t, back_cb="my_tasks")

def get_task_images(t: dict):
    ids = []
    if t.get("image_ids"):
        try:
            ids = json.loads(t["image_ids"])
        except Exception:
            ids = []
    if not ids and t.get("image_id"):
        ids = [t["image_id"]]
    return ids

async def send_task_card(user_id: int, message: Message, t: dict, back_cb="my_tasks"):
    cat = t.get("category") or "Другое"
    mark = f"🔹 Личная — {t.get('target_nickname')}" if t.get("is_personal") else "🌐 Общая"
    status = "✅ Выполнено" if t.get("is_done") else "⏳ В работе"
    txt = (
        f"📌 <b>Задача #{t['id']}</b>\n"
        f"{CAT_ICONS.get(cat, '📦')} Тип: <b>{cat}</b>\n\n"
        f"{t['text']}\n\n"
        f"<i>{mark}</i> · {status}"
    )
    btns = []
    if not t.get("is_done") and user_id in ADMIN_IDS:
        btns.append([InlineKeyboardButton(text="✅ Выполнено", callback_data=f"task_done:{t['id']}")])
    btns.append([InlineKeyboardButton(text="⬅️ Назад", callback_data=back_cb)])
    kb = InlineKeyboardMarkup(inline_keyboard=btns)
    imgs = get_task_images(t)
    if len(imgs) > 1:
        media = [InputMediaPhoto(media=i) for i in imgs[:3]]
        await message.answer_media_group(media)
        await message.answer(txt, parse_mode="HTML", reply_markup=kb)
    elif len(imgs) == 1:
        await message.answer_photo(imgs[0], caption=txt, parse_mode="HTML", reply_markup=kb)
    else:
        await message.answer(txt, parse_mode="HTML", reply_markup=kb)

@dp.callback_query(F.data.startswith("task_done:"))
async def task_done(callback: CallbackQuery):
    await callback.answer()
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("Нет прав", show_alert=True)
        return
    tid = int(callback.data.split(":")[1])
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("UPDATE tasks SET is_done = TRUE WHERE id = %s", (tid,))
        conn.commit()
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer("✅ Задача отмечена как выполненная!", reply_markup=back_kb())

# ---------------- СОЗДАНИЕ ЗАДАЧ ----------------
@dp.callback_query(F.data == "admin_add_task_global")
async def admin_add_task_global(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("Нет прав", show_alert=True)
        return
    await callback.answer()
    await state.set_state(TaskForm.text)
    await state.update_data(global_task=True, images=[])
    await callback.message.answer("🌐 Введи <b>текст общей задачи</b> (для всех):", parse_mode="HTML")

@dp.callback_query(F.data == "admin_add_task_personal")
async def admin_add_task_personal(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("Нет прав", show_alert=True)
        return
    await callback.answer()
    await state.set_state(TaskForm.text)
    await state.update_data(global_task=False, images=[])
    await callback.message.answer("🔹 Введи <b>текст личной задачи</b>:", parse_mode="HTML")

@dp.message(TaskForm.text)
async def task_text(message: Message, state: FSMContext):
    await state.update_data(text=message.text.strip())
    data = await state.get_data()
    if data.get("target_tg_id"):
        await state.set_state(TaskForm.category)
        await message.answer("Выбери <b>тип задачи</b>:", parse_mode="HTML", reply_markup=category_kb())
        return
    if data.get("global_task"):
        await state.set_state(TaskForm.category)
        await message.answer("Выбери <b>тип задачи</b>:", parse_mode="HTML", reply_markup=category_kb())
    else:
        with db_conn() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT tg_id, nickname, name FROM members ORDER BY id DESC")
                rows = cur.fetchall()
        if not rows:
            await state.clear()
            await message.answer("Участников нет — назначить некого.")
            return
        kb_rows = []
        for m in rows:
            kb_rows.append([InlineKeyboardButton(
                text=f"👤 {m['nickname']} ({m['name']})",
                callback_data=f"assign_task:{m['tg_id']}"
            )])
        kb_rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="back_main")])
        await state.set_state(TaskForm.choose_target)
        await message.answer(
            "Кого назначить ответственным? Выбери из списка:",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=kb_rows)
        )

@dp.callback_query(F.data.startswith("assign_task:"))
async def assign_task(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("Нет прав", show_alert=True)
        return
    target_id = int(callback.data.split(":")[1])
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT nickname FROM members WHERE tg_id = %s", (target_id,))
            row = cur.fetchone()
    target_nick = row["nickname"] if row else "—"
    await state.update_data(target_tg_id=target_id, target_nickname=target_nick, is_personal=True)
    await state.set_state(TaskForm.category)
    await callback.message.answer(
        f"👤 Ответственный: <b>{target_nick}</b>\n\nВыбери <b>тип задачи</b>:",
        parse_mode="HTML", reply_markup=category_kb()
    )

@dp.callback_query(F.data.startswith("cat:"))
async def choose_category(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("Нет прав", show_alert=True)
        return
    cat = callback.data.split(":", 1)[1]
    await state.update_data(category=cat, images=[])
    await state.set_state(TaskForm.image)
    await callback.message.answer(
        f"Тип задачи: {CAT_ICONS.get(cat, '📦')} <b>{cat}</b>\n\n"
        f"📷 Пришли <b>до 3 скриншотов</b> (по одному). Когда закончишь — напиши «готово» или «нет»:",
        parse_mode="HTML"
    )

@dp.message(TaskForm.image, F.photo)
async def task_image_photo(message: Message, state: FSMContext):
    data = await state.get_data()
    imgs = data.get("images") or []
    if len(imgs) >= 3:
        await message.answer("Уже 3 фото — больше не надо. Напиши «готово».")
        return
    imgs.append(message.photo[-1].file_id)
    await state.update_data(images=imgs)
    await message.answer(f"📷 Фото {len(imgs)}/3 добавлено. Пришли ещё или напиши «готово».")

@dp.message(TaskForm.image, F.text)
async def task_image_text(message: Message, state: FSMContext):
    data = await state.get_data()
    imgs = data.get("images") or []
    await _save_task_and_finish(message, state, data, imgs)

async def _save_task_and_finish(message: Message, state: FSMContext, data: dict, images: list):
    if not data.get("global_task") and not data.get("target_tg_id"):
        await message.answer("Выбери ответственного ещё раз.")
        return
    image_ids_json = json.dumps(images) if images else None
    first_image = images[0] if images else None
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO tasks (text, target_tg_id, target_nickname, is_personal, image_id, image_ids, category) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id",
                (data.get("text"), data.get("target_tg_id"), data.get("target_nickname"),
                 data.get("is_personal", False), first_image, image_ids_json, data.get("category"))
            )
            task_id = cur.fetchone()["id"]
        conn.commit()
    await state.clear()
    await message.answer("✅ Задача создана!", reply_markup=back_kb())

    cat = data.get("category") or "Другое"
    cat_icon = CAT_ICONS.get(cat, "📦")

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Выполнено", callback_data=f"task_done:{task_id}")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="back_main")]
    ])

    target_id = data.get("target_tg_id")
    if target_id:
        with db_conn() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT nickname FROM members WHERE tg_id = %s", (target_id,))
                row = cur.fetchone()
        nick = row["nickname"] if row else "Соклановец"
        txt = (
            f"👋 Привет, <b>{nick}</b>!\n\n"
            f"📌 У тебя появилась новая задача:\n"
            f"{cat_icon} Тип: <b>{cat}</b>\n\n"
            f"{data.get('text')}\n\n"
            f"<i>От: Тюр</i>"
        )
        try:
            if len(images) > 1:
                await bot.send_media_group(target_id, [InputMediaPhoto(media=i) for i in images[:3]])
                await bot.send_message(target_id, txt, parse_mode="HTML")
            elif len(images) == 1:
                await bot.send_photo(target_id, images[0], caption=txt, parse_mode="HTML")
            else:
                await bot.send_message(target_id, txt, parse_mode="HTML")
        except Exception:
            pass
    else:
        txt = (
            f"📢 <b>Ку, Пауки!</b>\n\n"
            f"У нас появилась новая задача:\n"
            f"{cat_icon} Тип: <b>{cat}</b>\n\n"
            f"{data.get('text')}\n\n"
            f"<i>От: Тюр</i>"
        )
        with db_conn() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT tg_id FROM members")
                members = cur.fetchall()
        for m in members:
            try:
                if len(images) > 1:
                    await bot.send_media_group(m["tg_id"], [InputMediaPhoto(media=i) for i in images[:3]])
                    await bot.send_message(m["tg_id"], txt, parse_mode="HTML")
                elif len(images) == 1:
                    await bot.send_photo(m["tg_id"], images[0], caption=txt, parse_mode="HTML")
                else:
                    await bot.send_message(m["tg_id"], txt, parse_mode="HTML")
            except Exception:
                pass

# ---------------- АДМИН: ВСЕ ЗАДАЧИ ----------------
@dp.callback_query(F.data == "admin_tasks_all")
async def admin_tasks_all(callback: CallbackQuery):
    await callback.answer()
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("Нет прав", show_alert=True)
        return
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id, text, category, is_done, is_personal, target_nickname FROM tasks ORDER BY id DESC")
            rows = cur.fetchall()
    if not rows:
        await callback.message.answer("Задач нет.", reply_markup=back_kb())
        return
    kb_rows = []
    for t in rows:
        cat = CAT_ICONS.get(t.get("category"), "📦")
        status = "✅" if t.get("is_done") else "⏳"
        who = f"🔹{t['target_nickname']}" if t.get("is_personal") else "🌐"
        short = t["text"][:30].replace("\n", " ")
        kb_rows.append([InlineKeyboardButton(
            text=f"{status} {cat} #{t['id']} {who} {short}",
            callback_data=f"admin_task_card:{t['id']}"
        )])
    kb_rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="admin_panel")])
    await callback.message.answer(
        "📋 <b>Все задачи</b>\n\nВыбери задачу:",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=kb_rows)
    )

@dp.callback_query(F.data.startswith("admin_task_card:"))
async def admin_task_card(callback: CallbackQuery):
    await callback.answer()
    tid = int(callback.data.split(":")[1])
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM tasks WHERE id = %s", (tid,))
            t = cur.fetchone()
    if not t:
        await callback.message.answer("Задача не найдена.", reply_markup=back_kb())
        return
    cat = t.get("category") or "Другое"
    mark = f"🔹 Личная — {t.get('target_nickname')}" if t.get("is_personal") else "🌐 Общая"
    status = "✅ Выполнено" if t.get("is_done") else "⏳ В работе"
    txt = (
        f"📌 <b>Задача #{t['id']}</b>\n"
        f"{CAT_ICONS.get(cat, '📦')} Тип: <b>{cat}</b>\n\n"
        f"{t['text']}\n\n"
        f"<i>{mark}</i> · {status}"
    )
    btns = []
    if not t.get("is_done"):
        btns.append([InlineKeyboardButton(text="✅ Выполнено", callback_data=f"task_done:{t['id']}")])
    btns.append([InlineKeyboardButton(text="✏️ Редактировать", callback_data=f"edit_task:{t['id']}")])
    btns.append([InlineKeyboardButton(text="🗑 Удалить", callback_data=f"del_task:{t['id']}")])
    btns.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="admin_tasks_all")])
    kb = InlineKeyboardMarkup(inline_keyboard=btns)
    imgs = get_task_images(t)
    if len(imgs) > 1:
        await callback.message.answer_media_group([InputMediaPhoto(media=i) for i in imgs[:3]])
        await callback.message.answer(txt, parse_mode="HTML", reply_markup=kb)
    elif len(imgs) == 1:
        await callback.message.answer_photo(imgs[0], caption=txt, parse_mode="HTML", reply_markup=kb)
    else:
        await callback.message.answer(txt, parse_mode="HTML", reply_markup=kb)

@dp.callback_query(F.data.startswith("edit_task:"))
async def edit_task(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("Нет прав", show_alert=True)
        return
    tid = int(callback.data.split(":")[1])
    await state.update_data(edit_task_id=tid)
    await state.set_state(TaskEditForm.new_text)
    await callback.message.answer(f"✏️ Введи новый <b>текст</b> для задачи #{tid}:", parse_mode="HTML")

@dp.message(TaskEditForm.new_text)
async def edit_task_text(message: Message, state: FSMContext):
    data = await state.get_data()
    tid = data.get("edit_task_id")
    await state.update_data(new_text_value=message.text.strip(), edit_images=[])
    await state.set_state(TaskEditForm.new_images)
    await message.answer(
        "📷 Пришли новые скриншоты (до 3) или напиши «нет», чтобы оставить старые:",
    )

@dp.message(TaskEditForm.new_images, F.photo)
async def edit_task_images_photo(message: Message, state: FSMContext):
    data = await state.get_data()
    imgs = data.get("edit_images") or []
    if len(imgs) >= 3:
        await message.answer("Уже 3 фото. Напиши «готово».")
        return
    imgs.append(message.photo[-1].file_id)
    await state.update_data(edit_images=imgs)
    await message.answer(f"📷 Фото {len(imgs)}/3 добавлено. Ещё или напиши «готово».")

@dp.message(TaskEditForm.new_images, F.text)
async def edit_task_images_text(message: Message, state: FSMContext):
    data = await state.get_data()
    tid = data.get("edit_task_id")
    new_text = data.get("new_text_value")
    imgs = data.get("edit_images") or []
    old_imgs = None
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT image_ids, image_id FROM tasks WHERE id = %s", (tid,))
            row = cur.fetchone()
            if row:
                if row.get("image_ids"):
                    try:
                        old_imgs = json.loads(row["image_ids"])
                    except Exception:
                        old_imgs = []
                elif row.get("image_id"):
                    old_imgs = [row["image_id"]]
    final_imgs = imgs if imgs else (old_imgs or [])
    image_ids_json = json.dumps(final_imgs) if final_imgs else None
    first_image = final_imgs[0] if final_imgs else None
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE tasks SET text = %s, image_id = %s, image_ids = %s WHERE id = %s",
                (new_text, first_image, image_ids_json, tid)
            )
        conn.commit()
    await state.clear()
    await message.answer("✅ Задача обновлена!", reply_markup=back_kb())

@dp.callback_query(F.data.startswith("del_task:"))
async def del_task(callback: CallbackQuery):
    await callback.answer()
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("Нет прав", show_alert=True)
        return
    tid = int(callback.data.split(":")[1])
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM tasks WHERE id = %s", (tid,))
        conn.commit()
    await callback.message.edit_text(callback.message.text + "\n\n🗑 <b>Задача удалена</b>", parse_mode="HTML")

# ---------------- АДМИН: АНКЕТЫ ----------------
@dp.callback_query(F.data == "admin_apps")
async def admin_apps(callback: CallbackQuery):
    await callback.answer()
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("Нет прав", show_alert=True)
        return
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id, name, nickname, status FROM applications ORDER BY id DESC")
            rows = cur.fetchall()
    if not rows:
        await callback.message.answer("Заявок нет.", reply_markup=back_kb())
        return
    kb_rows = []
    for a in rows:
        kb_rows.append([InlineKeyboardButton(
            text=f"#{a['id']} — {a['nickname']} ({a['name']}) [{a['status']}]",
            callback_data=f"app_card:{a['id']}"
        )])
    kb_rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="admin_panel")])
    await callback.message.answer(
        "📋 <b>Все заявки</b>\n\nВыбери заявку:",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=kb_rows)
    )

@dp.callback_query(F.data.startswith("app_card:"))
async def admin_app_card(callback: CallbackQuery):
    await callback.answer()
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("Нет прав", show_alert=True)
        return
    app_id = int(callback.data.split(":")[1])
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM applications WHERE id = %s", (app_id,))
            a = cur.fetchone()
    if not a:
        await callback.message.answer("Заявка не найдена.", reply_markup=back_kb())
        return
    txt = (
        f"#{a['id']} — <b>{a['status']}</b>\n"
        f"Имя: {a['name']}\nНик: {a['nickname']}\nВозраст: {a['age']}\n"
        f"Город: {a['city']}\nСтаж: {a['hours_played']}\nДонат: {a['donation']}\n"
        f"Сильные: {a['strengths']}\nЛюбимое: {a['favorite_activity']}\n"
        f"ID: {a['tg_id']}"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🗑 Удалить заявку", callback_data=f"del_app:{a['id']}")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="admin_apps")]
    ])
    await callback.message.answer(txt, parse_mode="HTML", reply_markup=kb)

@dp.callback_query(F.data.startswith("del_app:"))
async def del_app(callback: CallbackQuery):
    await callback.answer()
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("Нет прав", show_alert=True)
        return
    app_id = int(callback.data.split(":")[1])
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM applications WHERE id = %s", (app_id,))
        conn.commit()
    await callback.message.edit_text(callback.message.text + "\n\n🗑 <b>Удалено</b>", parse_mode="HTML")

# ---------------- АЛЬЯНСЫ / ВРАГИ ----------------
@dp.callback_query(F.data == "relations_list")
async def relations_list(callback: CallbackQuery):
    await callback.answer()
    if not is_member(callback.from_user.id):
        await callback.message.answer("Доступно только участникам клана.", reply_markup=back_kb())
        return
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id, name, kind FROM relations ORDER BY id DESC")
            rows = cur.fetchall()
    if not rows:
        await callback.message.answer("🤝 Карточек пока нет.", reply_markup=back_kb())
        return
    kb_rows = []
    for r in rows:
        icon = "🤝" if r["kind"] == "alliance" else "⚔️"
        label = "Альянс" if r["kind"] == "alliance" else "Враг"
        kb_rows.append([InlineKeyboardButton(
            text=f"{icon} {r['name']} — {label}",
            callback_data=f"relation_card:{r['id']}"
        )])
    kb_rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="back_main")])
    await callback.message.answer(
        "🤝 <b>Альянсы / Враги</b>\n\nВыбери карточку:",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=kb_rows)
    )

@dp.callback_query(F.data.startswith("relation_card:"))
async def relation_card(callback: CallbackQuery):
    await callback.answer()
    rid = int(callback.data.split(":")[1])
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM relations WHERE id = %s", (rid,))
            r = cur.fetchone()
    if not r:
        await callback.message.answer("Карточка не найдена.", reply_markup=back_kb())
        return
    icon = "🤝 Альянс" if r["kind"] == "alliance" else "⚔️ Враг"
    caption = f"<b>{r['name']}</b>\nСтатус: <b>{icon}</b>\n\n{r.get('description') or ''}"
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="relations_list")]
    ])
    if r.get("image_id"):
        await callback.message.answer_photo(r["image_id"], caption=caption, parse_mode="HTML", reply_markup=kb)
    else:
        await callback.message.answer(caption, parse_mode="HTML", reply_markup=kb)

@dp.callback_query(F.data == "admin_add_relation")
async def admin_add_relation(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("Нет прав", show_alert=True)
        return
    await state.set_state(RelationForm.name)
    await callback.message.answer("🤝 Введи <b>название клана/ник игрока</b>:", parse_mode="HTML")

@dp.message(RelationForm.name)
async def relation_name(message: Message, state: FSMContext):
    await state.update_data(name=message.text.strip())
    await state.set_state(RelationForm.kind)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🤝 Альянс", callback_data="rel_kind:alliance")],
        [InlineKeyboardButton(text="⚔️ Враг", callback_data="rel_kind:enemy")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="admin_panel")]
    ])
    await message.answer("Выбери статус:", reply_markup=kb)

@dp.callback_query(F.data.startswith("rel_kind:"))
async def relation_kind(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("Нет прав", show_alert=True)
        return
    kind = callback.data.split(":")[1]
    await state.update_data(kind=kind)
    await state.set_state(RelationForm.description)
    await callback.message.answer("Введи <b>описание</b> (или напиши «-»):", parse_mode="HTML")

@dp.message(RelationForm.description)
async def relation_description(message: Message, state: FSMContext):
    desc = message.text.strip()
    await state.update_data(description="" if desc == "-" else desc)
    await state.set_state(RelationForm.image)
    await message.answer("📷 Прикрепи скриншот или напиши «нет»:")

@dp.message(RelationForm.image, F.photo)
async def relation_image_photo(message: Message, state: FSMContext):
    data = await state.get_data()
    await _save_relation_and_finish(message, state, data, message.photo[-1].file_id)

@dp.message(RelationForm.image, F.text)
async def relation_image_text(message: Message, state: FSMContext):
    data = await state.get_data()
    await _save_relation_and_finish(message, state, data, None)

async def _save_relation_and_finish(message: Message, state: FSMContext, data: dict, image_id):
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO relations (name, kind, description, image_id) VALUES (%s,%s,%s,%s)",
                (data.get("name"), data.get("kind"), data.get("description"), image_id)
            )
        conn.commit()
    await state.clear()
    await message.answer("✅ Карточка добавлена!", reply_markup=back_kb())

    if data.get("kind") == "alliance":
        txt = f"🤝 <b>Заключён альянс с {data.get('name')}!</b>\n\nПодробности — в разделе «🤝 Альянсы/Враги»."
    else:
        txt = f"⚔️ <b>Объявлен враг: {data.get('name')}!</b>\n\nПодробности — в разделе «🤝 Альянсы/Враги»."
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT tg_id FROM members")
            members = cur.fetchall()
    for m in members:
        try:
            if image_id:
                await bot.send_photo(m["tg_id"], image_id, caption=txt, parse_mode="HTML")
            else:
                await bot.send_message(m["tg_id"], txt, parse_mode="HTML")
        except Exception:
            pass

@dp.callback_query(F.data == "admin_del_relation")
async def admin_del_relation(callback: CallbackQuery):
    await callback.answer()
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("Нет прав", show_alert=True)
        return
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id, name, kind FROM relations ORDER BY id DESC")
            rows = cur.fetchall()
    if not rows:
        await callback.message.answer("Карточек нет.", reply_markup=back_kb())
        return
    kb_rows = []
    for r in rows:
        icon = "🤝" if r["kind"] == "alliance" else "⚔️"
        kb_rows.append([InlineKeyboardButton(
            text=f"🗑 {icon} {r['name']}",
            callback_data=f"del_relation:{r['id']}"
        )])
    kb_rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="admin_panel")])
    await callback.message.answer(
        "🗑 Выбери карточку для удаления:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=kb_rows)
    )

@dp.callback_query(F.data.startswith("del_relation:"))
async def del_relation(callback: CallbackQuery):
    await callback.answer()
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("Нет прав", show_alert=True)
        return
    rid = int(callback.data.split(":")[1])
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM relations WHERE id = %s", (rid,))
        conn.commit()
    await callback.message.edit_text(callback.message.text + "\n\n🗑 <b>Удалено</b>", parse_mode="HTML")

# ---------------- РАЗВЕДДАННЫЕ: ПОДАЧА ----------------
@dp.callback_query(F.data == "submit_raid")
async def submit_raid(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    if not is_member(callback.from_user.id):
        await callback.message.answer("Доступно только участникам клана.", reply_markup=back_kb())
        return
    await state.set_state(RaidForm.clan_name)
    await callback.message.answer("🗺️ <b>Разведданные</b>\n\n1/7. Введи <b>название клана / кто живёт</b>:", parse_mode="HTML", reply_markup=back_kb())

@dp.message(RaidForm.clan_name)
async def raid_clan_name(message: Message, state: FSMContext):
    await state.update_data(clan_name=message.text.strip())
    await state.set_state(RaidForm.coordinates)
    await message.answer("2/7. Введи <b>координаты</b>:")

@dp.message(RaidForm.coordinates)
async def raid_coordinates(message: Message, state: FSMContext):
    await state.update_data(coordinates=message.text.strip())
    await state.set_state(RaidForm.people_count)
    await message.answer("3/7. Введи <b>численность игроков</b>:")

@dp.message(RaidForm.people_count)
async def raid_people(message: Message, state: FSMContext):
    await state.update_data(people_count=message.text.strip())
    await state.set_state(RaidForm.force_estimate)
    await message.answer("4/7. Введи <b>расчёт СИХ (СИ4 / ракеты / прочее)</b>:")

@dp.message(RaidForm.force_estimate)
async def raid_force(message: Message, state: FSMContext):
    await state.update_data(force_estimate=message.text.strip())
    await state.set_state(RaidForm.raid_role)
    await message.answer("5/7. Введи <b>роль в рейде</b>:")

@dp.message(RaidForm.raid_role)
async def raid_role(message: Message, state: FSMContext):
    await state.update_data(raid_role=message.text.strip())
    await state.set_state(RaidForm.description)
    await message.answer("6/7. Введи <b>прочие разведданные</b> (или «-»):")

@dp.message(RaidForm.description)
async def raid_description(message: Message, state: FSMContext):
    desc = message.text.strip()
    await state.update_data(description="" if desc == "-" else desc)
    await state.set_state(RaidForm.image)
    await message.answer("7/7. 📷 <b>Прикрепи скриншот базы</b> (обязательно!):", parse_mode="HTML")

@dp.message(RaidForm.image, F.photo)
async def raid_image_photo(message: Message, state: FSMContext):
    data = await state.get_data()
    await _save_raid_and_finish(message, state, data, message.photo[-1].file_id)

@dp.message(RaidForm.image, F.text)
async def raid_image_text(message: Message, state: FSMContext):
    await message.answer("⚠️ Скриншот обязателен! Пришли фото базы, пожалуйста.")

async def _save_raid_and_finish(message: Message, state: FSMContext, data: dict, image_id):
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO raids (clan_name, coordinates, people_count, force_estimate, raid_role, description, image_id, submitted_by) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",
                (data.get("clan_name"), data.get("coordinates"), data.get("people_count"),
                 data.get("force_estimate"), data.get("raid_role"), data.get("description"),
                 image_id, message.from_user.id)
            )
            raid_id = cur.fetchone()["id"]
        conn.commit()
    await state.clear()
    await message.answer("✅ Разведданные отправлены! Жди проверки админами.", reply_markup=back_kb())

    caption = (
        f"🆕 <b>Разведданные #{raid_id}</b>\n\n"
        f"🏰 Клан/кто живёт: <b>{data.get('clan_name')}</b>\n"
        f"📍 Координаты: <b>{data.get('coordinates')}</b>\n"
        f"👥 Численность: <b>{data.get('people_count')}</b>\n"
        f"💥 Расчёт СИХ: <b>{data.get('force_estimate')}</b>\n"
        f"🎯 Роль в рейде: <b>{data.get('raid_role')}</b>\n"
        f"📝 Прочее: {data.get('description') or '—'}\n\n"
        f"<i>От: Тюр</i>"
    )
    for admin_id in ADMIN_IDS:
        try:
            await bot.send_photo(admin_id, image_id, caption=caption, parse_mode="HTML",
                                 reply_markup=raid_decision_kb(raid_id))
        except Exception:
            try:
                await bot.send_message(admin_id, caption, parse_mode="HTML",
                                       reply_markup=raid_decision_kb(raid_id))
            except Exception:
                pass

# ---------------- РАЗВЕДДАННЫЕ: ПРИНЯТЬ / ОТКЛОНИТЬ ----------------
@dp.callback_query(F.data.startswith("raid_accept:"))
async def raid_accept(callback: CallbackQuery):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("Нет прав", show_alert=True)
        return
    raid_id = int(callback.data.split(":")[1])
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM raids WHERE id = %s", (raid_id,))
            r = cur.fetchone()
            if not r:
                await callback.answer("Не найдено", show_alert=True)
                return
            cur.execute("UPDATE raids SET status = 'accepted' WHERE id = %s", (raid_id,))
        conn.commit()
    await callback.message.edit_caption(caption=(callback.message.caption or "") + "\n\n✅ <b>ПРИНЯТО</b>", parse_mode="HTML")
    if r.get("submitted_by"):
        try:
            await bot.send_message(r["submitted_by"], f"✅ Твои разведданные #{raid_id} приняты! Спасибо.")
        except Exception:
            pass

    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT tg_id FROM members")
            members = cur.fetchall()
    txt = (
        f"🗺️ <b>Новые разведданные!</b>\n\n"
        f"🏰 Клан: <b>{r['clan_name']}</b>\n"
        f"📍 Координаты: <b>{r.get('coordinates') or '—'}</b>\n"
        f"👥 Численность: <b>{r.get('people_count') or '—'}</b>\n"
        f"💥 Расчёт СИХ: <b>{r.get('force_estimate') or '—'}</b>\n"
        f"🎯 Роль в рейде: <b>{r.get('raid_role') or '—'}</b>\n\n"
        f"Подробнее — в разделе «🗺️ Разведданные»."
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Открыть карточку", callback_data=f"raid_card:{raid_id}")]
    ])
    for m in members:
        try:
            if r.get("image_id"):
                await bot.send_photo(m["tg_id"], r["image_id"], caption=txt, parse_mode="HTML", reply_markup=kb)
            else:
                await bot.send_message(m["tg_id"], txt, parse_mode="HTML", reply_markup=kb)
        except Exception:
            pass

@dp.callback_query(F.data.startswith("raid_reject:"))
async def raid_reject(callback: CallbackQuery):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("Нет прав", show_alert=True)
        return
    raid_id = int(callback.data.split(":")[1])
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM raids WHERE id = %s", (raid_id,))
            r = cur.fetchone()
            cur.execute("UPDATE raids SET status = 'rejected' WHERE id = %s", (raid_id,))
        conn.commit()
    await callback.message.edit_caption(caption=(callback.message.caption or "") + "\n\n❌ <b>ОТКЛОНЕНО</b>", parse_mode="HTML")
    if r and r.get("submitted_by"):
        try:
            await bot.send_message(r["submitted_by"], f"❌ Твои разведданные #{raid_id} отклонены.")
        except Exception:
            pass

# ---------------- РАЗВЕДДАННЫЕ: СПИСОК ----------------
@dp.callback_query(F.data == "raids_list")
async def raids_list(callback: CallbackQuery):
    await callback.answer()
    if not is_member(callback.from_user.id):
        await callback.message.answer("Доступно только участникам клана.", reply_markup=back_kb())
        return
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id, clan_name, coordinates FROM raids WHERE status = 'accepted' ORDER BY id DESC")
            rows = cur.fetchall()
    if not rows:
        await callback.message.answer("🗺️ Принятых разведданных пока нет.", reply_markup=back_kb())
        return
    kb_rows = []
    for r in rows:
        coords = r.get("coordinates") or ""
        kb_rows.append([InlineKeyboardButton(
            text=f"🗺️ {r['clan_name']}" + (f" — {coords}" if coords else ""),
            callback_data=f"raid_card:{r['id']}"
        )])
    kb_rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="back_main")])
    await callback.message.answer(
        "🗺️ <b>Разведданные (принятые)</b>\n\nВыбери карточку:",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=kb_rows)
    )

@dp.callback_query(F.data.startswith("raid_card:"))
async def raid_card(callback: CallbackQuery):
    await callback.answer()
    rid = int(callback.data.split(":")[1])
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM raids WHERE id = %s AND status = 'accepted'", (rid,))
            r = cur.fetchone()
    if not r:
        await callback.message.answer("Карточка не найдена.", reply_markup=back_kb())
        return
    caption = (
        f"🗺️ <b>Рейд: {r['clan_name']}</b>\n\n"
        f"📍 Координаты: <b>{r.get('coordinates') or '—'}</b>\n"
        f"👥 Численность: <b>{r.get('people_count') or '—'}</b>\n"
        f"💥 Расчёт СИХ: <b>{r.get('force_estimate') or '—'}</b>\n"
        f"🎯 Роль в рейде: <b>{r.get('raid_role') or '—'}</b>\n\n"
        f"📝 {r.get('description') or ''}"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="raids_list")]
    ])
    if r.get("image_id"):
        await callback.message.answer_photo(r["image_id"], caption=caption, parse_mode="HTML", reply_markup=kb)
    else:
        await callback.message.answer(caption, parse_mode="HTML", reply_markup=kb)

# ---------------- АДМИН: ЗАЯВКИ НА РАЗВЕДКУ ----------------
@dp.callback_query(F.data == "admin_raids_pending")
async def admin_raids_pending(callback: CallbackQuery):
    await callback.answer()
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("Нет прав", show_alert=True)
        return
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id, clan_name FROM raids WHERE status = 'pending' ORDER BY id DESC")
            rows = cur.fetchall()
    if not rows:
        await callback.message.answer("Заявок на разведку нет.", reply_markup=back_kb())
        return
    kb_rows = []
    for r in rows:
        kb_rows.append([InlineKeyboardButton(
            text=f"🕒 #{r['id']} — {r['clan_name']}",
            callback_data=f"raid_pending_card:{r['id']}"
        )])
    kb_rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="admin_panel")])
    await callback.message.answer(
        "📋 <b>Заявки на разведку</b>\n\nВыбери:",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=kb_rows)
    )

@dp.callback_query(F.data.startswith("raid_pending_card:"))
async def raid_pending_card(callback: CallbackQuery):
    await callback.answer()
    rid = int(callback.data.split(":")[1])
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM raids WHERE id = %s", (rid,))
            r = cur.fetchone()
    if not r:
        await callback.message.answer("Не найдено.", reply_markup=back_kb())
        return
    caption = (
        f"🕒 <b>Разведданные #{r['id']}</b>\n\n"
        f"🏰 Клан/кто живёт: <b>{r['clan_name']}</b>\n"
        f"📍 Координаты: <b>{r.get('coordinates') or '—'}</b>\n"
        f"👥 Численность: <b>{r.get('people_count') or '—'}</b>\n"
        f"💥 Расчёт СИХ: <b>{r.get('force_estimate') or '—'}</b>\n"
        f"🎯 Роль в рейде: <b>{r.get('raid_role') or '—'}</b>\n"
        f"📝 Прочее: {r.get('description') or '—'}\n"
    )
    kb = raid_decision_kb(rid)
    if r.get("image_id"):
        await callback.message.answer_photo(r["image_id"], caption=caption, parse_mode="HTML", reply_markup=kb)
    else:
        await callback.message.answer(caption, parse_mode="HTML", reply_markup=kb)

# ---------------- АДМИН: УДАЛИТЬ РАЗВЕДКУ ----------------
@dp.callback_query(F.data == "admin_raids_del")
async def admin_raids_del(callback: CallbackQuery):
    await callback.answer()
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("Нет прав", show_alert=True)
        return
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id, clan_name, status FROM raids ORDER BY id DESC")
            rows = cur.fetchall()
    if not rows:
        await callback.message.answer("Разведданных нет.", reply_markup=back_kb())
        return
    kb_rows = []
    for r in rows:
        kb_rows.append([InlineKeyboardButton(
            text=f"🗑 #{r['id']} — {r['clan_name']} [{r['status']}]",
            callback_data=f"del_raid:{r['id']}"
        )])
    kb_rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="admin_panel")])
    await callback.message.answer(
        "🗑 Выбери разведданные для удаления:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=kb_rows)
    )

@dp.callback_query(F.data.startswith("del_raid:"))
async def del_raid(callback: CallbackQuery):
    await callback.answer()
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("Нет прав", show_alert=True)
        return
    rid = int(callback.data.split(":")[1])
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM raids WHERE id = %s", (rid,))
        conn.commit()
    await callback.message.edit_text(callback.message.text + "\n\n🗑 <b>Удалено</b>", parse_mode="HTML")

# ---------------- АДМИН: РАССЫЛКА КЛАНУ ----------------
@dp.callback_query(F.data == "admin_broadcast")
async def admin_broadcast(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("Нет прав", show_alert=True)
        return
    await state.set_state(BroadcastForm.text)
    await callback.message.answer(
        "📢 <b>Рассылка клану</b>\n\nВведи текст сообщения (его получат все участники):",
        parse_mode="HTML"
    )

@dp.message(BroadcastForm.text)
async def broadcast_text(message: Message, state: FSMContext):
    await state.update_data(text=message.text.strip())
    await state.set_state(BroadcastForm.image)
    await message.answer("📷 Прикрепи картинку к рассылке или напиши «нет»:")

@dp.message(BroadcastForm.image, F.photo)
async def broadcast_image_photo(message: Message, state: FSMContext):
    data = await state.get_data()
    await _send_broadcast(message, state, data, message.photo[-1].file_id)

@dp.message(BroadcastForm.image, F.text)
async def broadcast_image_text(message: Message, state: FSMContext):
    data = await state.get_data()
    await _send_broadcast(message, state, data, None)

async def _send_broadcast(message: Message, state: FSMContext, data: dict, image_id):
    txt = (
        f"📢 <b>Сообщение от клана PAYK</b>\n\n"
        f"{data.get('text')}\n\n"
        f"<i>От: Тюр</i>"
    )
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT tg_id FROM members")
            members = cur.fetchall()
    ok = 0
    fail = 0
    for m in members:
        try:
            if image_id:
                await bot.send_photo(m["tg_id"], image_id, caption=txt, parse_mode="HTML")
            else:
                await bot.send_message(m["tg_id"], txt, parse_mode="HTML")
            ok += 1
        except Exception:
            fail += 1
    await state.clear()
    await message.answer(
        f"✅ Рассылка завершена.\nДоставлено: {ok}\nНе доставлено: {fail}",
        reply_markup=back_kb()
    )

# ---------------- КОМАНДЫ АДМИНА ----------------
@dp.message(Command("pending"))
async def cmd_pending(message: Message):
    if message.from_user.id not in ADMIN_IDS:
        return
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM applications WHERE status = 'pending' ORDER BY id DESC")
            rows = cur.fetchall()
    if not rows:
        await message.answer("Заявок на рассмотрении нет.")
        return
    for a in rows:
        txt = (
            f"🆕 Заявка #{a['id']}\n"
            f"Имя: {a['name']}\nНик: {a['nickname']}\nВозраст: {a['age']}\n"
            f"Город: {a['city']}\nСтаж: {a['hours_played']}\nДонат: {a['donation']}\n"
            f"Сильные: {a['strengths']}\nЛюбимое: {a['favorite_activity']}\n"
            f"ID: {a['tg_id']}"
        )
        await message.answer(txt, reply_markup=admin_decision_kb(a["id"]))

@dp.message(Command("members"))
async def cmd_members(message: Message):
    if message.from_user.id not in ADMIN_IDS:
        return
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM members ORDER BY id DESC")
            rows = cur.fetchall()
    if not rows:
        await message.answer("Участников нет.")
        return
    out = "👥 <b>Участники клана PAYK</b>\n\n"
    for m in rows:
        out += f"• {m['nickname']} ({m['name']}), {m['age']} лет — ID: {m['tg_id']}\n"
    await message.answer(out, parse_mode="HTML")

# ---------------- АДМИН-ПАНЕЛЬ ----------------
@dp.callback_query(F.data == "admin_panel")
async def admin_panel(callback: CallbackQuery):
    await callback.answer()
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("Нет прав", show_alert=True)
        return
    await callback.message.answer("🛠 <b>Админ-панель</b>", parse_mode="HTML", reply_markup=admin_panel_kb())

@dp.callback_query(F.data == "admin_members_del")
async def admin_members_del(callback: CallbackQuery):
    await callback.answer()
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("Нет прав", show_alert=True)
        return
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT tg_id, nickname, name FROM members ORDER BY id DESC")
            rows = cur.fetchall()
    if not rows:
        await callback.message.answer("Участников нет.", reply_markup=back_kb())
        return
    kb_rows = []
    for m in rows:
        kb_rows.append([InlineKeyboardButton(
            text=f"🗑 Удалить {m['nickname']} ({m['name']})",
            callback_data=f"del_member:{m['tg_id']}"
        )])
    kb_rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="admin_panel")])
    await callback.message.answer(
        "👥 Выбери участника для удаления:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=kb_rows)
    )

@dp.callback_query(F.data.startswith("del_member:"))
async def del_member(callback: CallbackQuery):
    await callback.answer()
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("Нет прав", show_alert=True)
        return
    tg_id = int(callback.data.split(":")[1])
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM members WHERE tg_id = %s", (tg_id,))
        conn.commit()
    await callback.message.edit_text(callback.message.text + "\n\n🗑 <b>Удалён из клана</b>", parse_mode="HTML")

# ---------------- ВЕБ-СЕРВЕР ----------------
async def health(request):
    return web.Response(text="PAYK bot is alive")

async def start_web():
    app = web.Application()
    app.router.add_get("/", health)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", int(os.environ.get("PORT", 8080)))
    await site.start()

# ---------------- ЗАПУСК ----------------
async def main():
    init_db()
    await start_web()
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
