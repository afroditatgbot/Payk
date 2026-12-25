# ============================================================
#  БОТ КЛАНА PAYK (Oxide Mobile) — ФИНАЛ v4
#  меню: профиль, соклановцы, задачи клана, мои задачи
#  админ: добавление / просмотр / редактирование / удаление задач
# ============================================================

import asyncio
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
    ReplyKeyboardRemove
)

# ---------------- КОНФИГ ----------------
BOT_TOKEN = "9045606533:AAEVV_OlMv8DrPZxAi4F1YTvF45-DQnWxhQ"
DB_URL = "postgresql://neondb_owner:npg_GT6OeRCMvVU7@ep-round-bread-bow0xuiq-pooler.c-11.us-east-2.aws.neon.tech/neondb?sslmode=require&channel_binding=require"
ADMIN_IDS = [8875219736, 8194562381]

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
                created_at TIMESTAMP DEFAULT NOW(),
                is_done BOOLEAN DEFAULT FALSE
            );
            CREATE TABLE IF NOT EXISTS notes (
                id SERIAL PRIMARY KEY,
                text TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT NOW()
            );
            CREATE TABLE IF NOT EXISTS tactics (
                id SERIAL PRIMARY KEY,
                title TEXT NOT NULL,
                text TEXT NOT NULL,
                image_id TEXT,
                created_at TIMESTAMP DEFAULT NOW()
            );
            """)
            cur.execute("ALTER TABLE tasks ADD COLUMN IF NOT EXISTS is_personal BOOLEAN DEFAULT FALSE;")
            cur.execute("ALTER TABLE tasks ADD COLUMN IF NOT EXISTS is_done BOOLEAN DEFAULT FALSE;")
            cur.execute("ALTER TABLE tasks ADD COLUMN IF NOT EXISTS image_id TEXT;")
            cur.execute("ALTER TABLE tactics ADD COLUMN IF NOT EXISTS image_id TEXT;")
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

class TacticForm(StatesGroup):
    title = State()
    text = State()
    image = State()

class TaskForm(StatesGroup):
    text = State()
    choose_target = State()
    image = State()

class TaskEditForm(StatesGroup):
    new_text = State()

class NoteForm(StatesGroup):
    text = State()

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
        rows.append([InlineKeyboardButton(text="📌 Задачи клана", callback_data="tasks_list")])
        rows.append([InlineKeyboardButton(text="🎯 Мои задачи", callback_data="my_tasks")])
    else:
        rows.append([InlineKeyboardButton(text="📝 Подать заявку", callback_data="apply")])
        rows.append([InlineKeyboardButton(text="📌 ТАКТИКА", callback_data="tactics_list")])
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

def admin_panel_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ Добавить общую задачу", callback_data="admin_add_task_global")],
        [InlineKeyboardButton(text="➕ Добавить личную задачу", callback_data="admin_add_task_personal")],
        [InlineKeyboardButton(text="📋 Все задачи (ред/удалить)", callback_data="admin_tasks_all")],
        [InlineKeyboardButton(text="📋 Анкеты (все заявки)", callback_data="admin_apps")],
        [InlineKeyboardButton(text="👥 Удалить участника", callback_data="admin_members_del")],
        [InlineKeyboardButton(text="➕ Добавить тактику", callback_data="admin_add_tactic")],
        [InlineKeyboardButton(text="🗑 Удалить тактику", callback_data="admin_tactics_del")],
        [InlineKeyboardButton(text="📝 Добавить заметку", callback_data="admin_add_note")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="back_main")]
    ])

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

# ---------------- ПРИНЯТЬ / ОТКЛОНИТЬ ----------------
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
            cur.execute("SELECT * FROM members ORDER BY id DESC")
            rows = cur.fetchall()
    if not rows:
        await callback.message.answer("Участников пока нет.", reply_markup=back_kb())
        return
    for m in rows:
        txt = (
            f"👤 <b>{m['nickname']}</b> ({m['name']})\n"
            f"Возраст: {m['age']}\nГород: {m['city']}\n"
            f"Стаж: {m['hours_played']}\nДонат: {m['donation']}\n"
            f"Сильные: {m['strengths']}\nЛюбимое: {m['favorite_activity']}"
        )
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="💬 Написать", url=f"tg://user?id={m['tg_id']}")],
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="back_main")]
        ])
        await callback.message.answer(txt, parse_mode="HTML", reply_markup=kb)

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

# ---------------- ЗАДАЧИ: ОБЩИЙ СПИСОК ----------------
@dp.callback_query(F.data == "tasks_list")
async def show_tasks(callback: CallbackQuery):
    await callback.answer()
    if not is_member(callback.from_user.id):
        await callback.message.answer("Доступно только участникам клана.", reply_markup=back_kb())
        return
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT * FROM tasks
                WHERE target_tg_id IS NULL OR target_tg_id = %s
                ORDER BY is_done ASC, id DESC
            """, (callback.from_user.id,))
            rows = cur.fetchall()
    if not rows:
        await callback.message.answer("📌 Задач пока нет.", reply_markup=back_kb())
        return
    for t in rows:
        await send_task_card(callback.from_user.id, callback.message, t)

# ---------------- ЗАДАЧИ: МОИ ----------------
@dp.callback_query(F.data == "my_tasks")
async def my_tasks(callback: CallbackQuery):
    await callback.answer()
    if not is_member(callback.from_user.id):
        await callback.message.answer("Доступно только участникам клана.", reply_markup=back_kb())
        return
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT * FROM tasks
                WHERE target_tg_id = %s
                ORDER BY is_done ASC, id DESC
            """, (callback.from_user.id,))
            rows = cur.fetchall()
    if not rows:
        await callback.message.answer("🎯 У тебя пока нет личных задач.", reply_markup=back_kb())
        return
    await callback.message.answer("🎯 <b>Твои задачи</b>", parse_mode="HTML")
    for t in rows:
        await send_task_card(callback.from_user.id, callback.message, t)

async def send_task_card(user_id: int, message: Message, t: dict):
    mark = f"🔹 Личная — {t.get('target_nickname')}" if t.get("is_personal") else "🌐 Общая"
    status = "✅ Выполнено" if t.get("is_done") else "⏳ В работе"
    txt = f"📌 {t['text']}\n\n<i>{mark}</i> · {status}"
    btns = []
    if not t.get("is_done") and (user_id in ADMIN_IDS or t.get("target_tg_id") == user_id):
        btns.append([InlineKeyboardButton(text="✅ Выполнено", callback_data=f"task_done:{t['id']}")])
    btns.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="back_main")])
    kb = InlineKeyboardMarkup(inline_keyboard=btns)
    if t.get("image_id"):
        await message.answer_photo(t["image_id"], caption=txt, parse_mode="HTML", reply_markup=kb)
    else:
        await message.answer(txt, parse_mode="HTML", reply_markup=kb)

@dp.callback_query(F.data.startswith("task_done:"))
async def task_done(callback: CallbackQuery):
    await callback.answer()
    tid = int(callback.data.split(":")[1])
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM tasks WHERE id = %s", (tid,))
            t = cur.fetchone()
            if not t:
                return
            if callback.from_user.id not in ADMIN_IDS and t["target_tg_id"] != callback.from_user.id:
                await callback.answer("Нет прав", show_alert=True)
                return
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
    await state.update_data(global_task=True)
    await callback.message.answer("🌐 Введи <b>текст общей задачи</b> (для всех):", parse_mode="HTML")

@dp.callback_query(F.data == "admin_add_task_personal")
async def admin_add_task_personal(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("Нет прав", show_alert=True)
        return
    await callback.answer()
    await state.set_state(TaskForm.text)
    await state.update_data(global_task=False)
    await callback.message.answer("🔹 Введи <b>текст личной задачи</b>:", parse_mode="HTML")

@dp.message(TaskForm.text)
async def task_text(message: Message, state: FSMContext):
    await state.update_data(text=message.text.strip())
    data = await state.get_data()
    if data.get("global_task"):
        await state.set_state(TaskForm.image)
        await message.answer("📷 Прикрепи картинку к задаче или напиши «нет»:")
    else:
        with db_conn() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT tg_id, nickname, name FROM members ORDER BY id DESC")
                rows = cur.fetchall()
        if not rows:
            await state.clear()
            await message.answer("Участников нет — назначить некого. Сначала прими кого-нибудь в клан.")
            return
        kb_rows = []
        for m in rows:
            kb_rows.append([InlineKeyboardButton(text=f"👤 {m['nickname']} ({m['name']})", callback_data=f"assign_task:{m['tg_id']}")])
        kb_rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="back_main")])
        await state.set_state(TaskForm.choose_target)
        await message.answer("Кого назначить ответственным? Выбери из списка:", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb_rows))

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
    await state.set_state(TaskForm.image)
    await callback.message.answer(f"👤 Ответственный: <b>{target_nick}</b>\n\n📷 Прикрепи картинку к задаче или напиши «нет»:", parse_mode="HTML")

@dp.message(TaskForm.image, F.photo)
async def task_image_photo(message: Message, state: FSMContext):
    data = await state.get_data()
    await _save_task_and_finish(message, state, data, message.photo[-1].file_id)

@dp.message(TaskForm.image, F.text)
async def task_image_text(message: Message, state: FSMContext):
    data = await state.get_data()
    await _save_task_and_finish(message, state, data, None)

async def _save_task_and_finish(message: Message, state: FSMContext, data: dict, image_id):
    if not data.get("global_task") and not data.get("target_tg_id"):
        await message.answer("Выбери ответственного ещё раз.")
        return
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO tasks (text, target_tg_id, target_nickname, is_personal, image_id) VALUES (%s,%s,%s,%s,%s)",
                (data.get("text"), data.get("target_tg_id"), data.get("target_nickname"),
                 data.get("is_personal", False), image_id)
            )
        conn.commit()
    await state.clear()
    await message.answer("✅ Задача создана!", reply_markup=back_kb())

# ---------------- АДМИН: ВСЕ ЗАДАЧИ (ПРОСМОТР + РЕД + УДАЛ) ----------------
@dp.callback_query(F.data == "admin_tasks_all")
async def admin_tasks_all(callback: CallbackQuery):
    await callback.answer()
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("Нет прав", show_alert=True)
        return
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM tasks ORDER BY id DESC")
            rows = cur.fetchall()
    if not rows:
        await callback.message.answer("Задач нет.", reply_markup=back_kb())
        return
    for t in rows:
        mark = f"🔹 Личная — {t.get('target_nickname')}" if t.get("is_personal") else "🌐 Общая"
        status = "✅ Выполнено" if t.get("is_done") else "⏳ В работе"
        txt = f"📌 Задача #{t['id']}\n\n{t['text']}\n\n<i>{mark}</i> · {status}"
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="✏️ Редактировать текст", callback_data=f"edit_task:{t['id']}")],
            [InlineKeyboardButton(text="🗑 Удалить задачу", callback_data=f"del_task:{t['id']}")],
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="admin_panel")]
        ])
        if t.get("image_id"):
            await callback.message.answer_photo(t["image_id"], caption=txt, parse_mode="HTML", reply_markup=kb)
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
    await callback.message.answer(f"✏️ Введи новый текст для задачи #{tid}:")

@dp.message(TaskEditForm.new_text)
async def edit_task_text(message: Message, state: FSMContext):
    data = await state.get_data()
    tid = data.get("edit_task_id")
    await state.clear()
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("UPDATE tasks SET text = %s WHERE id = %s", (message.text.strip(), tid))
        conn.commit()
    await message.answer("✅ Текст задачи обновлён!", reply_markup=back_kb())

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

# ---------------- ТАКТИКА ----------------
@dp.callback_query(F.data == "tactics_list")
async def show_tactics_list(callback: CallbackQuery):
    await callback.answer()
    if not is_member(callback.from_user.id):
        await callback.message.answer("📌 ТАКТИКА доступна только участникам клана PAYK.", reply_markup=back_kb())
        return
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id, title FROM tactics ORDER BY id DESC")
            rows = cur.fetchall()
    if not rows:
        await callback.message.answer("📌 Тактик пока нет.", reply_markup=back_kb())
        return
    kb_rows = [[InlineKeyboardButton(text=r["title"][:60], callback_data=f"tactic:{r['id']}")] for r in rows]
    kb_rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="back_main")])
    kb = InlineKeyboardMarkup(inline_keyboard=kb_rows)
    await callback.message.answer("📌 <b>ТАКТИКА</b>\n\nВыбери:", parse_mode="HTML", reply_markup=kb)

@dp.callback_query(F.data.startswith("tactic:"))
async def show_tactic(callback: CallbackQuery):
    await callback.answer()
    tac_id = int(callback.data.split(":")[1])
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT title, text, image_id FROM tactics WHERE id = %s", (tac_id,))
            row = cur.fetchone()
    if not row:
        await callback.message.answer("Тактика не найдена.", reply_markup=back_kb())
        return
    caption = f"<b>{row['title']}</b>\n\n{row['text']}"
    if row.get("image_id"):
        await callback.message.answer_photo(row["image_id"], caption=caption, parse_mode="HTML", reply_markup=back_kb())
    else:
        await callback.message.answer(caption, parse_mode="HTML", reply_markup=back_kb())

@dp.message(Command("new_tactic"))
async def new_tactic(message: Message, state: FSMContext):
    if message.from_user.id not in ADMIN_IDS:
        return
    await state.set_state(TacticForm.title)
    await message.answer("📌 Введи <b>заголовок</b> тактики:", parse_mode="HTML")

@dp.message(TacticForm.title)
async def tactic_title(message: Message, state: FSMContext):
    await state.update_data(title=message.text.strip())
    await state.set_state(TacticForm.text)
    await message.answer("✍️ Теперь введи <b>текст</b> тактики:", parse_mode="HTML")

@dp.message(TacticForm.text)
async def tactic_text(message: Message, state: FSMContext):
    await state.update_data(text=message.text.strip())
    await state.set_state(TacticForm.image)
    await message.answer("📷 Прикрепи картинку к тактике или напиши «нет»:")

@dp.message(TacticForm.image, F.photo)
async def tactic_image_photo(message: Message, state: FSMContext):
    data = await state.get_data()
    await _save_tactic_and_finish(message, state, data, message.photo[-1].file_id)

@dp.message(TacticForm.image, F.text)
async def tactic_image_text(message: Message, state: FSMContext):
    data = await state.get_data()
    await _save_tactic_and_finish(message, state, data, None)

async def _save_tactic_and_finish(message: Message, state: FSMContext, data: dict, image_id):
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO tactics (title, text, image_id) VALUES (%s, %s, %s)",
                (data["title"], data["text"], image_id)
            )
        conn.commit()
    await state.clear()
    await message.answer("✅ Тактика добавлена!", reply_markup=back_kb())

@dp.callback_query(F.data == "admin_add_tactic")
async def admin_add_tactic(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("Нет прав", show_alert=True)
        return
    await callback.answer()
    await state.set_state(TacticForm.title)
    await callback.message.answer("📌 Введи <b>заголовок</b> тактики:", parse_mode="HTML")

@dp.callback_query(F.data == "admin_add_note")
async def admin_add_note(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("Нет прав", show_alert=True)
        return
    await callback.answer()
    await state.set_state(NoteForm.text)
    await callback.message.answer("📝 Введи текст заметки/объявления:")

# ---------------- ЗАМЕТКИ (служебные, без меню) ----------------
@dp.message(Command("new_note"))
async def new_note(message: Message, state: FSMContext):
    if message.from_user.id not in ADMIN_IDS:
        return
    await state.set_state(NoteForm.text)
    await message.answer("📝 Введи текст заметки/объявления:")

@dp.message(NoteForm.text)
async def note_text(message: Message, state: FSMContext):
    await state.clear()
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("INSERT INTO notes (text) VALUES (%s)", (message.text.strip(),))
        conn.commit()
    await message.answer("✅ Заметка добавлена!", reply_markup=back_kb())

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

@dp.callback_query(F.data == "admin_apps")
async def admin_apps(callback: CallbackQuery):
    await callback.answer()
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("Нет прав", show_alert=True)
        return
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM applications ORDER BY id DESC")
            rows = cur.fetchall()
    if not rows:
        await callback.message.answer("Заявок нет.", reply_markup=back_kb())
        return
    for a in rows:
        txt = (
            f"#{a['id']} — <b>{a['status']}</b>\n"
            f"Имя: {a['name']}\nНик: {a['nickname']}\nВозраст: {a['age']}\n"
            f"Город: {a['city']}\nСтаж: {a['hours_played']}\nДонат: {a['donation']}\n"
            f"Сильные: {a['strengths']}\nЛюбимое: {a['favorite_activity']}\n"
            f"ID: {a['tg_id']}"
        )
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🗑 Удалить заявку", callback_data=f"del_app:{a['id']}")],
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="admin_panel")]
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

@dp.callback_query(F.data == "admin_members_del")
async def admin_members_del(callback: CallbackQuery):
    await callback.answer()
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("Нет прав", show_alert=True)
        return
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM members ORDER BY id DESC")
            rows = cur.fetchall()
    if not rows:
        await callback.message.answer("Участников нет.", reply_markup=back_kb())
        return
    for m in rows:
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text=f"🗑 Удалить {m['nickname']}", callback_data=f"del_member:{m['tg_id']}")],
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="admin_panel")]
        ])
        await callback.message.answer(
            f"👤 {m['nickname']} ({m['name']}) — ID: {m['tg_id']}",
            reply_markup=kb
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

@dp.callback_query(F.data == "admin_tactics_del")
async def admin_tactics_del(callback: CallbackQuery):
    await callback.answer()
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("Нет прав", show_alert=True)
        return
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id, title FROM tactics ORDER BY id DESC")
            rows = cur.fetchall()
    if not rows:
        await callback.message.answer("Тактик нет.", reply_markup=back_kb())
        return
    for t in rows:
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text=f"🗑 Удалить «{t['title'][:40]}»", callback_data=f"del_tactic:{t['id']}")],
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="admin_panel")]
        ])
        await callback.message.answer(f"📌 {t['title']}", reply_markup=kb)

@dp.callback_query(F.data.startswith("del_tactic:"))
async def del_tactic(callback: CallbackQuery):
    await callback.answer()
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("Нет прав", show_alert=True)
        return
    tid = int(callback.data.split(":")[1])
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM tactics WHERE id = %s", (tid,))
        conn.commit()
    await callback.message.edit_text(callback.message.text + "\n\n🗑 <b>Удалено</b>", parse_mode="HTML")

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
