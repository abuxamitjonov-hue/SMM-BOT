from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    InlineKeyboardMarkup, InlineKeyboardButton,
    ReplyKeyboardMarkup, KeyboardButton, ReplyKeyboardRemove,
)
import asyncio
import json
import os
import time
from datetime import datetime
from flask import Flask
from threading import Thread

import requests

# ============================================================
#  SOZLAMALAR — shu qismlarni o'zingizga moslab to'ldiring
# ============================================================

TOKEN = "8911336928:AAFFox6a8v3qSYVq7RzHU3aJ3F5kT0hpSno"          # @BotFather dan olingan token
ADMIN_ID = 8920991064                      # Admin Telegram ID

CARD_NUMBER = "9860 0966 0130 8230"
CARD_OWNER = "Xamitjonov Abdulxamid"

SUPPORT_USERNAME = "Xamidov_xalal"         # Qo'llab-quvvatlash uchun admin username

# SMM panel API (Telegram/Instagram/Youtube xizmatlari uchun, standart v2 format)
SMM_API_URL = "https://6a807d097e3dc.xvest1.ru/api/v2"
SMM_API_KEY = "354dc719c12ed818775acb885f11a9f8"

# Raqam sotib olish API (SaleSeen SMS API)
NUMBER_API_URL = "https://saleseen.uz/api/sms"
NUMBER_API_KEY = "02742b091d31b00d5d86e12d1d4c5c4b"
NUMBER_SERVER = 1              # Standart server raqami
NUMBER_MARKUP_PERCENT = 80     # Raqam narxiga qo'shiladigan foyda foizi

SMM_MARKUP_PERCENT = 100       # Telegram/Instagram/Youtube xizmatlari narxiga qo'shiladigan foyda foizi

# Telegram Premium tariflari
PREMIUM_TARIFFS = {
    "1":  {"months": 1,  "price": 58000,  "label": "1 oylik Premium"},
    "3":  {"months": 3,  "price": 185000, "label": "3 oylik Premium"},
    "6":  {"months": 6,  "price": 245000, "label": "6 oylik Premium"},
    "12": {"months": 12, "price": 405000, "label": "12 oylik Premium"},
}

# Telegram Stars narxlari
STARS_PRICES = {
    "50":   {"stars": 50,   "price": 20000},
    "100":  {"stars": 100,  "price": 32000},
    "150":  {"stars": 150,  "price": 50000},
    "200":  {"stars": 200,  "price": 69000},
    "250":  {"stars": 250,  "price": 79000},
    "300":  {"stars": 300,  "price": 92000},
    "500":  {"stars": 500,  "price": 159000},
    "1000": {"stars": 1000, "price": 290000},
    "2000": {"stars": 2000, "price": 555000},
    "5000": {"stars": 5000, "price": 1499000},
}

RECEIPT_WAIT_SECONDS = 5 * 60  # 5 daqiqa

bot = Bot(token=TOKEN)
dp = Dispatcher(storage=MemoryStorage())


# ============================================================
#  FSM HOLATLARI
# ============================================================

class TopUp(StatesGroup):
    entering_amount = State()


class PremiumFlow(StatesGroup):
    entering_username = State()


class StarsFlow(StatesGroup):
    entering_username = State()


class SmmFlow(StatesGroup):
    entering_link = State()
    entering_quantity = State()


# ============================================================
#  MA'LUMOTLARNI SAQLASH
# ============================================================

USERS_FILE = "users.json"
ORDERS_FILE = "orders.json"
CHANNELS_FILE = "channels.json"
PENDING_FILE = "pending_payments.json"


def _load(path, default):
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return default


def _save(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


users = _load(USERS_FILE, {})              # {"<tg_id>": {...}}
orders = _load(ORDERS_FILE, {})             # {"<order_id>": {...}}
channels = _load(CHANNELS_FILE, [])         # [{"type":, "id":, "url":}]
pending_payments = _load(PENDING_FILE, {})  # {"<tg_id>": {...}}


def save_users():
    _save(USERS_FILE, users)


def save_orders():
    _save(ORDERS_FILE, orders)


def save_channels():
    _save(CHANNELS_FILE, channels)


def save_pending():
    _save(PENDING_FILE, pending_payments)


def next_internal_id():
    if not users:
        return 1001
    return max(u["internal_id"] for u in users.values()) + 1


def next_order_id():
    if not orders:
        return 1
    return max(int(k) for k in orders.keys()) + 1


def get_user(tg_id: int):
    return users.get(str(tg_id))


def find_by_internal_id(internal_id: int):
    for tg_id, u in users.items():
        if u["internal_id"] == internal_id:
            return tg_id, u
    return None, None


def fmt(n) -> str:
    """Sonni 100,000 ko'rinishida formatlaydi."""
    return f"{int(n):,}"


# ============================================================
#  SPONSOR / MAJBURIY OBUNA (kanal, guruh, bot, instagram)
# ============================================================

async def check_subscription(user_id: int) -> bool:
    for item in channels:
        if item["type"] in ("channel", "group"):
            try:
                member = await bot.get_chat_member(chat_id=f"@{item['id']}", user_id=user_id)
                if member.status in ("left", "kicked"):
                    return False
            except Exception:
                return False
    return True


def subscription_keyboard():
    kb = []
    for item in channels:
        kb.append([InlineKeyboardButton(text="🔒 Majburiy obuna", url=item["url"])])
    kb.append([InlineKeyboardButton(text="✅ Tekshirish", callback_data="check_sub")])
    return InlineKeyboardMarkup(inline_keyboard=kb)


# ============================================================
#  ASOSIY MENYULAR
# ============================================================

def contact_keyboard():
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="📱 Telefon raqamni yuborish", request_contact=True)]],
        resize_keyboard=True,
    )


def main_menu_keyboard():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🛍 Xizmatlar"), KeyboardButton(text="📱 Nomer olish")],
            [KeyboardButton(text="💰 Hisobim"), KeyboardButton(text="💳 Hisobni to'ldirish")],
            [KeyboardButton(text="🆘 Qo'llab-quvvatlash"), KeyboardButton(text="📦 Buyurtmalarim")],
        ],
        resize_keyboard=True,
    )


def xizmatlar_keyboard():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="✈️ Telegram xizmatlari"), KeyboardButton(text="📸 Instagram xizmatlari")],
            [KeyboardButton(text="▶️ Youtube xizmatlari")],
            [KeyboardButton(text="💎 Telegram Premium"), KeyboardButton(text="⭐ Telegram Stars")],
            [KeyboardButton(text="🔙 Orqaga")],
        ],
        resize_keyboard=True,
    )


def premium_keyboard():
    kb = []
    for key, t in PREMIUM_TARIFFS.items():
        kb.append([InlineKeyboardButton(
            text=f"{t['label']} - {fmt(t['price'])} so'm",
            callback_data=f"premium_{key}"
        )])
    return InlineKeyboardMarkup(inline_keyboard=kb)


def stars_keyboard():
    kb = []
    row = []
    for key, s in STARS_PRICES.items():
        row.append(InlineKeyboardButton(
            text=f"🎁 {s['stars']} - {fmt(s['price'])} so'm",
            callback_data=f"stars_{key}"
        ))
        if len(row) == 2:
            kb.append(row)
            row = []
    if row:
        kb.append(row)
    return InlineKeyboardMarkup(inline_keyboard=kb)


def payment_method_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🟦 Click", callback_data="pay_click")],
        [InlineKeyboardButton(text="🟢 Payme", callback_data="pay_payme")],
        [InlineKeyboardButton(text="🏦 Hamkorbank", callback_data="pay_hamkorbank")],
        [InlineKeyboardButton(text="💠 G'azna", callback_data="pay_gazna")],
        [InlineKeyboardButton(text="💳 Karta orqali to'lov (Humo/Uzcard)", callback_data="pay_card")],
    ])


PAYMENT_METHOD_NAMES = {
    "pay_click": "Click",
    "pay_payme": "Payme",
    "pay_hamkorbank": "Hamkorbank",
    "pay_gazna": "G'azna",
    "pay_card": "Karta orqali to'lov (Humo/Uzcard)",
}


# ============================================================
#  SMM API (standart v2 format)
# ============================================================

_services_cache = {"data": None, "time": 0}


def _smm_call(params: dict):
    data = {"key": SMM_API_KEY, **params}
    try:
        r = requests.post(SMM_API_URL, data=data, timeout=20)
        return r.json()
    except Exception:
        return None


async def smm_get_services(force: bool = False):
    """Barcha xizmatlar ro'yxatini oladi, 10 daqiqa keshlaydi."""
    now = time.time()
    if not force and _services_cache["data"] is not None and now - _services_cache["time"] < 600:
        return _services_cache["data"]
    result = await asyncio.to_thread(_smm_call, {"action": "services"})
    if isinstance(result, list):
        _services_cache["data"] = result
        _services_cache["time"] = now
        return result
    return _services_cache["data"] or []


async def smm_add_order(service_id, link, quantity):
    return await asyncio.to_thread(
        _smm_call, {"action": "add", "service": service_id, "link": link, "quantity": quantity}
    )


def filter_services(all_services, keyword: str):
    keyword = keyword.lower()
    result = []
    for s in all_services:
        cat = str(s.get("category", "")).lower()
        name = str(s.get("name", "")).lower()
        if keyword in cat or keyword in name:
            result.append(s)
    return result[:15]  # birinchi 15 tasi


def services_keyboard(services, prefix: str):
    kb = []
    for s in services:
        try:
            base_rate = float(s.get("rate", 0))
        except Exception:
            base_rate = 0
        marked_up_rate = base_rate * (1 + SMM_MARKUP_PERCENT / 100)
        title = str(s.get("name", "Xizmat"))[:45]
        kb.append([InlineKeyboardButton(
            text=f"{title} — {fmt(marked_up_rate)} so'm/1000",
            callback_data=f"{prefix}_{s.get('service')}"
        )])
    return InlineKeyboardMarkup(inline_keyboard=kb)


# ============================================================
#  RAQAM SOTIB OLISH API (SaleSeen SMS API)
# ============================================================

def _number_api_call(params: dict):
    query = {"apiKey": NUMBER_API_KEY, **params}
    try:
        r = requests.get(NUMBER_API_URL, params=query, timeout=20)
        return r.json()
    except Exception:
        return None


async def number_get_countries():
    return await asyncio.to_thread(_number_api_call, {"action": "availableCountries"})


async def number_get_price(country: str):
    return await asyncio.to_thread(
        _number_api_call, {"action": "priceNumberFromCountry", "country": country, "server": NUMBER_SERVER}
    )


async def number_buy(country: str):
    return await asyncio.to_thread(
        _number_api_call, {"action": "buyNumber", "country": country, "server": NUMBER_SERVER}
    )


async def number_get_code(hash_code: str):
    return await asyncio.to_thread(_number_api_call, {"action": "getCode", "hash_code": hash_code})


# ============================================================
#  YORDAMCHI: RO'YXATDAN O'TISH VA OBUNA TEKSHIRUVI
# ============================================================

async def ensure_ready(message: types.Message) -> bool:
    """Foydalanuvchi ro'yxatdan o'tganmi va obuna bo'lganmi — tekshiradi.
    Agar tayyor bo'lmasa, kerakli xabarni ko'rsatib False qaytaradi."""
    uid = message.from_user.id
    if get_user(uid) is None:
        await message.answer(
            "Botdan foydalanish uchun avval telefon raqamingizni yuboring:",
            reply_markup=contact_keyboard()
        )
        return False
    if channels and not await check_subscription(uid):
        await message.answer(
            "Botdan foydalanish uchun quyidagilarga obuna bo'ling, so'ng ✅ Tekshirish tugmasini bosing:",
            reply_markup=subscription_keyboard()
        )
        return False
    return True


# ============================================================
#  /start VA RO'YXATDAN O'TISH
# ============================================================

@dp.message(Command("start"))
async def cmd_start(message: types.Message, state: FSMContext):
    await state.clear()
    uid = message.from_user.id
    if get_user(uid) is None:
        await message.answer(
            "Assalomu alaykum! 👋\nSMM xizmatlar botiga xush kelibsiz.\n\n"
            "Davom etish uchun telefon raqamingizni yuboring:",
            reply_markup=contact_keyboard()
        )
        return

    if channels and not await check_subscription(uid):
        await message.answer(
            "Botdan foydalanish uchun quyidagilarga obuna bo'ling, so'ng ✅ Tekshirish tugmasini bosing:",
            reply_markup=subscription_keyboard()
        )
        return

    await message.answer("Bosh menyu 👇", reply_markup=main_menu_keyboard())


@dp.message(F.contact)
async def contact_handler(message: types.Message, state: FSMContext):
    uid = message.from_user.id
    if get_user(uid) is None:
        new_id = next_internal_id()
        users[str(uid)] = {
            "internal_id": new_id,
            "phone": message.contact.phone_number,
            "username": message.from_user.username or "",
            "balance": 0,
        }
        save_users()
        await message.answer(
            f"✅ Ro'yxatdan muvaffaqiyatli o'tdingiz!\nSizning ID raqamingiz: {new_id}",
            reply_markup=ReplyKeyboardRemove()
        )

    if channels and not await check_subscription(uid):
        await message.answer(
            "Botdan foydalanish uchun quyidagilarga obuna bo'ling, so'ng ✅ Tekshirish tugmasini bosing:",
            reply_markup=subscription_keyboard()
        )
        return

    await message.answer("Bosh menyu 👇", reply_markup=main_menu_keyboard())


@dp.callback_query(F.data == "check_sub")
async def check_sub_callback(callback: types.CallbackQuery):
    if await check_subscription(callback.from_user.id):
        await callback.message.edit_text("✅ Obuna tasdiqlandi!")
        await callback.message.answer("Bosh menyu 👇", reply_markup=main_menu_keyboard())
    else:
        await callback.answer("❌ Siz hali hamma joyga obuna bo'lmadingiz!", show_alert=True)


# ============================================================
#  BOSH MENYU: ORQAGA
# ============================================================

@dp.message(F.text == "🔙 Orqaga")
async def go_back(message: types.Message, state: FSMContext):
    await state.clear()
    if not await ensure_ready(message):
        return
    await message.answer("Bosh menyu 👇", reply_markup=main_menu_keyboard())


# ============================================================
#  XIZMATLAR MENYUSI
# ============================================================

@dp.message(F.text == "🛍 Xizmatlar")
async def xizmatlar_menu(message: types.Message, state: FSMContext):
    if not await ensure_ready(message):
        return
    await message.answer("Xizmat turini tanlang 👇", reply_markup=xizmatlar_keyboard())


async def show_platform_services(message: types.Message, keyword: str, prefix: str, platform_title: str):
    if not await ensure_ready(message):
        return
    await message.answer("⏳ Xizmatlar ro'yxati yuklanmoqda...")
    all_services = await smm_get_services()
    if not all_services:
        await message.answer("❌ Hozircha xizmatlar ro'yxatini olishning imkoni bo'lmadi. Birozdan so'ng qayta urinib ko'ring.")
        return
    filtered = filter_services(all_services, keyword)
    if not filtered:
        await message.answer(f"{platform_title} bo'yicha xizmat topilmadi.")
        return
    await message.answer(
        f"{platform_title} xizmatlari 👇\n(narx 1000 dona uchun ko'rsatilgan)",
        reply_markup=services_keyboard(filtered, prefix)
    )


@dp.message(F.text == "✈️ Telegram xizmatlari")
async def telegram_services(message: types.Message, state: FSMContext):
    await show_platform_services(message, "telegram", "svctg", "✈️ Telegram")


@dp.message(F.text == "📸 Instagram xizmatlari")
async def instagram_services(message: types.Message, state: FSMContext):
    await show_platform_services(message, "instagram", "svcig", "📸 Instagram")


@dp.message(F.text == "▶️ Youtube xizmatlari")
async def youtube_services(message: types.Message, state: FSMContext):
    await show_platform_services(message, "youtube", "svcyt", "▶️ Youtube")


@dp.callback_query(F.data.startswith("svctg_") | F.data.startswith("svcig_") | F.data.startswith("svcyt_"))
async def service_selected(callback: types.CallbackQuery, state: FSMContext):
    service_id = callback.data.split("_", 1)[1]
    all_services = await smm_get_services()
    service = next((s for s in all_services if str(s.get("service")) == str(service_id)), None)
    if not service:
        await callback.answer("Xizmat topilmadi, qayta urinib ko'ring.", show_alert=True)
        return
    await state.update_data(service=service)
    await state.set_state(SmmFlow.entering_link)
    await callback.message.answer(
        f"Tanlangan xizmat: {service.get('name')}\n\n"
        "Endi havolani (link) yuboring (kanal, post, profil va h.k.):"
    )
    await callback.answer()


@dp.message(SmmFlow.entering_link)
async def smm_enter_link(message: types.Message, state: FSMContext):
    link = message.text.strip()
    await state.update_data(link=link)
    data = await state.get_data()
    service = data["service"]
    await state.set_state(SmmFlow.entering_quantity)
    await message.answer(
        f"Miqdorni kiriting.\nMin: {service.get('min')}, Max: {service.get('max')}\n"
        "Faqat raqam yuboring, masalan: 100"
    )


@dp.message(SmmFlow.entering_quantity)
async def smm_enter_quantity(message: types.Message, state: FSMContext):
    text = message.text.strip()
    if not text.isdigit():
        await message.answer("Iltimos faqat raqam kiriting, masalan: 100")
        return
    quantity = int(text)
    data = await state.get_data()
    service = data["service"]
    link = data["link"]

    try:
        rate = float(service.get("rate", 0))
    except Exception:
        rate = 0
    rate = rate * (1 + SMM_MARKUP_PERCENT / 100)  # 50% foyda ustamasi

    min_q = int(float(service.get("min", 1)))
    max_q = int(float(service.get("max", 1000000)))
    if quantity < min_q or quantity > max_q:
        await message.answer(f"Miqdor {min_q} dan {max_q} gacha bo'lishi kerak.")
        return

    price = round(rate / 1000 * quantity)
    uid = message.from_user.id
    user = get_user(uid)

    if user["balance"] < price:
        deficit = price - user["balance"]
        await state.clear()
        await message.answer(
            f"❌ Balansingiz yetarli emas.\n\n"
            f"Kerak: {fmt(price)} so'm\n"
            f"Balansingiz: {fmt(user['balance'])} so'm\n"
            f"Yetishmayapti: {fmt(deficit)} so'm\n\n"
            "Hisobni to'ldiring va qaytadan urinib ko'ring.",
            reply_markup=main_menu_keyboard()
        )
        return

    await message.answer("⏳ Buyurtma yuborilmoqda...")
    result = await smm_add_order(service.get("service"), link, quantity)

    provider_order_id = None
    if isinstance(result, dict) and "order" in result:
        provider_order_id = result["order"]
    elif isinstance(result, dict) and "error" in result:
        await state.clear()
        await message.answer(f"❌ Xatolik: {result['error']}\nBalansdan pul yechilmadi.", reply_markup=main_menu_keyboard())
        return

    user["balance"] -= price
    save_users()

    order_id = next_order_id()
    orders[str(order_id)] = {
        "user_tg_id": uid,
        "internal_id": user["internal_id"],
        "type": "smm",
        "service_name": service.get("name"),
        "link": link,
        "quantity": quantity,
        "price": price,
        "provider_order_id": provider_order_id,
        "status": "yuborildi",
        "created": datetime.now().isoformat(),
    }
    save_orders()

    await state.clear()
    await message.answer(
        f"✅ Buyurtma qabul qilindi!\n\n"
        f"Xizmat: {service.get('name')}\n"
        f"Miqdor: {quantity}\n"
        f"Narx: {fmt(price)} so'm\n"
        f"Buyurtma raqami: {order_id}\n\n"
        f"Joriy balans: {fmt(user['balance'])} so'm",
        reply_markup=main_menu_keyboard()
    )


# ============================================================
#  TELEGRAM PREMIUM
# ============================================================

@dp.message(F.text == "💎 Telegram Premium")
async def premium_menu(message: types.Message, state: FSMContext):
    if not await ensure_ready(message):
        return
    await message.answer("Telegram Premium muddatini tanlang 👇", reply_markup=premium_keyboard())


@dp.callback_query(F.data.startswith("premium_"))
async def premium_selected(callback: types.CallbackQuery, state: FSMContext):
    key = callback.data.split("_", 1)[1]
    tariff = PREMIUM_TARIFFS[key]
    uid = callback.from_user.id
    user = get_user(uid)

    if key == "1":
        await callback.message.answer(
            f"💎 {tariff['label']} — {fmt(tariff['price'])} so'm\n\n"
            f"1 oylik Premium shaxsan admin orqali beriladi.\n"
            f"Bog'lanish uchun: @{SUPPORT_USERNAME}"
        )
        await callback.answer()
        return

    if user["balance"] < tariff["price"]:
        deficit = tariff["price"] - user["balance"]
        await callback.message.answer(
            f"❌ Balansingiz yetarli emas.\n\n"
            f"Kerak: {fmt(tariff['price'])} so'm\n"
            f"Balansingiz: {fmt(user['balance'])} so'm\n"
            f"Yetishmayapti: {fmt(deficit)} so'm\n\n"
            "Avval hisobingizni to'ldiring."
        )
        await callback.answer()
        return

    await state.update_data(tariff_key=key)
    await state.set_state(PremiumFlow.entering_username)
    await callback.message.answer(
        f"{tariff['label']} — {fmt(tariff['price'])} so'm\n\n"
        "Premium beriladigan Telegram foydalanuvchi nomini yuboring (masalan: @someuser):"
    )
    await callback.answer()


@dp.message(PremiumFlow.entering_username)
async def premium_username_received(message: types.Message, state: FSMContext):
    target_username = message.text.strip()
    data = await state.get_data()
    tariff = PREMIUM_TARIFFS[data["tariff_key"]]
    uid = message.from_user.id
    user = get_user(uid)

    if user["balance"] < tariff["price"]:
        await state.clear()
        await message.answer("❌ Balansingiz yetarli emas. Buyurtma bekor qilindi.", reply_markup=main_menu_keyboard())
        return

    user["balance"] -= tariff["price"]
    save_users()

    order_id = next_order_id()
    orders[str(order_id)] = {
        "user_tg_id": uid,
        "internal_id": user["internal_id"],
        "type": "premium",
        "months": tariff["months"],
        "price": tariff["price"],
        "target_username": target_username,
        "status": "kutilmoqda",
        "created": datetime.now().isoformat(),
    }
    save_orders()
    await state.clear()

    await message.answer(
        f"✅ Buyurtmangiz qabul qilindi!\n"
        f"{tariff['label']} tez orada {target_username} ga beriladi.\n"
        f"Buyurtma raqami: {order_id}\n\n"
        f"Joriy balans: {fmt(user['balance'])} so'm",
        reply_markup=main_menu_keyboard()
    )

    await bot.send_message(
        ADMIN_ID,
        f"💎 Yangi Premium buyurtma!\n\n"
        f"Buyurtma ID: {order_id}\n"
        f"Foydalanuvchi ID: {user['internal_id']}\n"
        f"Telegram: {message.from_user.id} (@{message.from_user.username or 'username yoq'})\n"
        f"Muddat: {tariff['label']}\n"
        f"Kimga beriladi: {target_username}\n"
        f"Narx: {fmt(tariff['price'])} so'm\n\n"
        f"Bajarilgach: /complete_order {order_id}"
    )


# ============================================================
#  TELEGRAM STARS
# ============================================================

@dp.message(F.text == "⭐ Telegram Stars")
async def stars_menu(message: types.Message, state: FSMContext):
    if not await ensure_ready(message):
        return
    await message.answer("Sotib olmoqchi bo'lgan Stars miqdorini tanlang 👇", reply_markup=stars_keyboard())


@dp.callback_query(F.data.startswith("stars_"))
async def stars_selected(callback: types.CallbackQuery, state: FSMContext):
    key = callback.data.split("_", 1)[1]
    tariff = STARS_PRICES[key]
    uid = callback.from_user.id
    user = get_user(uid)

    if user["balance"] < tariff["price"]:
        deficit = tariff["price"] - user["balance"]
        await callback.message.answer(
            f"❌ Balansingiz yetarli emas.\n\n"
            f"Kerak: {fmt(tariff['price'])} so'm\n"
            f"Balansingiz: {fmt(user['balance'])} so'm\n"
            f"Yetishmayapti: {fmt(deficit)} so'm\n\n"
            "Avval hisobingizni to'ldiring."
        )
        await callback.answer()
        return

    await state.update_data(stars_key=key)
    await state.set_state(StarsFlow.entering_username)
    await callback.message.answer(
        f"🎁 {tariff['stars']} Stars — {fmt(tariff['price'])} so'm\n\n"
        "Stars yuboriladigan Telegram foydalanuvchi nomini yuboring (masalan: @someuser):"
    )
    await callback.answer()


@dp.message(StarsFlow.entering_username)
async def stars_username_received(message: types.Message, state: FSMContext):
    target_username = message.text.strip()
    data = await state.get_data()
    tariff = STARS_PRICES[data["stars_key"]]
    uid = message.from_user.id
    user = get_user(uid)

    if user["balance"] < tariff["price"]:
        await state.clear()
        await message.answer("❌ Balansingiz yetarli emas. Buyurtma bekor qilindi.", reply_markup=main_menu_keyboard())
        return

    user["balance"] -= tariff["price"]
    save_users()

    order_id = next_order_id()
    orders[str(order_id)] = {
        "user_tg_id": uid,
        "internal_id": user["internal_id"],
        "type": "stars",
        "stars": tariff["stars"],
        "price": tariff["price"],
        "target_username": target_username,
        "status": "kutilmoqda",
        "created": datetime.now().isoformat(),
    }
    save_orders()
    await state.clear()

    await message.answer(
        f"✅ Buyurtmangiz qabul qilindi!\n"
        f"{tariff['stars']} Stars tez orada {target_username} ga yuboriladi.\n"
        f"Buyurtma raqami: {order_id}\n\n"
        f"Joriy balans: {fmt(user['balance'])} so'm",
        reply_markup=main_menu_keyboard()
    )

    await bot.send_message(
        ADMIN_ID,
        f"⭐ Yangi Stars buyurtma!\n\n"
        f"Buyurtma ID: {order_id}\n"
        f"Foydalanuvchi ID: {user['internal_id']}\n"
        f"Telegram: {message.from_user.id} (@{message.from_user.username or 'username yoq'})\n"
        f"Miqdor: {tariff['stars']} Stars\n"
        f"Kimga yuboriladi: {target_username}\n"
        f"Narx: {fmt(tariff['price'])} so'm\n\n"
        f"Bajarilgach: /complete_order {order_id}"
    )


# ============================================================
#  NOMER OLISH (SaleSeen SMS API)
# ============================================================

@dp.message(F.text == "📱 Nomer olish")
async def numbers_menu(message: types.Message, state: FSMContext):
    if not await ensure_ready(message):
        return
    await message.answer("⏳ Mamlakatlar ro'yxati yuklanmoqda...")
    data = await number_get_countries()
    if not data or not data.get("success"):
        await message.answer("❌ Hozircha mamlakatlar ro'yxatini olishning imkoni bo'lmadi. Birozdan so'ng qayta urinib ko'ring.")
        return

    countries = data.get("result", {}).get("countries", {}).get(str(NUMBER_SERVER), {})
    if not countries:
        await message.answer("Hozircha mavjud mamlakat yo'q.")
        return

    kb = []
    row = []
    for code in countries.keys():
        row.append(InlineKeyboardButton(text=f"🌍 {code}", callback_data=f"numcountry_{code}"))
        if len(row) == 3:
            kb.append(row)
            row = []
    if row:
        kb.append(row)

    await message.answer("Nomer olmoqchi bo'lgan mamlakatni tanlang 👇", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))


@dp.callback_query(F.data.startswith("numcountry_"))
async def number_country_selected(callback: types.CallbackQuery, state: FSMContext):
    country = callback.data.split("_", 1)[1]
    await callback.message.answer("⏳ Narx aniqlanmoqda...")
    data = await number_get_price(country)

    if not data or not data.get("success"):
        await callback.message.answer("❌ Bu mamlakat uchun narxni olishning imkoni bo'lmadi.")
        await callback.answer()
        return

    try:
        price_uzs = round(float(data["result"]["prices"]["UZS"]))
    except Exception:
        await callback.message.answer("❌ Narxni aniqlab bo'lmadi.")
        await callback.answer()
        return

    price_uzs = round(price_uzs * (1 + NUMBER_MARKUP_PERCENT / 100))

    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text=f"✅ Sotib olish — {fmt(price_uzs)} so'm", callback_data=f"numbuy_{country}_{price_uzs}")
    ]])
    await callback.message.answer(
        f"🌍 Mamlakat: {country}\n💰 Narxi: {fmt(price_uzs)} so'm\n\nSotib olish uchun tugmani bosing:",
        reply_markup=kb
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("numbuy_"))
async def number_buy_confirmed(callback: types.CallbackQuery, state: FSMContext):
    _, country, price_str = callback.data.split("_")
    price = int(price_str)
    uid = callback.from_user.id
    user = get_user(uid)

    if user["balance"] < price:
        deficit = price - user["balance"]
        await callback.message.answer(
            f"❌ Balansingiz yetarli emas.\n\n"
            f"Kerak: {fmt(price)} so'm\n"
            f"Balansingiz: {fmt(user['balance'])} so'm\n"
            f"Yetishmayapti: {fmt(deficit)} so'm"
        )
        await callback.answer()
        return

    await callback.message.answer("⏳ Nomer sotib olinmoqda...")
    data = await number_buy(country)

    if not data or not data.get("success"):
        msg = data.get("message") if data else "Noma'lum xatolik"
        await callback.message.answer(f"❌ Xatolik: {msg}\nBalansdan pul yechilmadi.")
        await callback.answer()
        return

    number = data["result"]["number"]
    hash_code = data["result"]["hash_code"]

    user["balance"] -= price
    save_users()

    order_id = next_order_id()
    orders[str(order_id)] = {
        "user_tg_id": uid,
        "internal_id": user["internal_id"],
        "type": "number",
        "country": country,
        "number": number,
        "hash_code": hash_code,
        "price": price,
        "status": "kutilmoqda",
        "created": datetime.now().isoformat(),
    }
    save_orders()

    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="📩 Kodni olish", callback_data=f"numcode_{hash_code}")
    ]])
    await callback.message.answer(
        f"✅ Nomer sotib olindi!\n\n"
        f"📱 Nomer: {number}\n\n"
        "Shu nomer bilan Telegram'da ro'yxatdan o'ting. SMS kod kelgach, pastdagi tugmani bosing:",
        reply_markup=kb
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("numcode_"))
async def number_get_code_callback(callback: types.CallbackQuery, state: FSMContext):
    hash_code = callback.data.split("_", 1)[1]
    data = await number_get_code(hash_code)

    if not data:
        await callback.answer("Xatolik yuz berdi, qayta urinib ko'ring.", show_alert=True)
        return

    result = data.get("result", {})
    code = result.get("code")

    if code:
        password = result.get("password")
        text = f"✅ Kod keldi: {code}"
        if password:
            text += f"\n🔑 Parol: {password}"
        await callback.message.answer(text)
    else:
        await callback.answer("⏳ Hali kod kelmadi. Birozdan so'ng qayta urinib ko'ring.", show_alert=True)


# ============================================================
#  HISOBIM
# ============================================================

@dp.message(F.text == "💰 Hisobim")
async def my_account(message: types.Message, state: FSMContext):
    if not await ensure_ready(message):
        return
    user = get_user(message.from_user.id)
    await message.answer(
        f"👤 Sizning hisobingiz\n\n"
        f"🆔 ID: {user['internal_id']}\n"
        f"📱 Telefon: {user['phone']}\n"
        f"💰 Balans: {fmt(user['balance'])} so'm"
    )


# ============================================================
#  HISOBNI TO'LDIRISH
# ============================================================

@dp.message(F.text == "💳 Hisobni to'ldirish")
async def topup_menu(message: types.Message, state: FSMContext):
    if not await ensure_ready(message):
        return
    await message.answer("To'lov turini tanlang 👇", reply_markup=payment_method_keyboard())


@dp.callback_query(F.data.startswith("pay_"))
async def payment_method_selected(callback: types.CallbackQuery, state: FSMContext):
    method_name = PAYMENT_METHOD_NAMES.get(callback.data, "To'lov")
    await state.update_data(payment_method=method_name)
    await state.set_state(TopUp.entering_amount)
    await callback.message.answer(
        f"{method_name} orqali hisobni to'ldirish.\n\n"
        "Necha so'mlik hisobni to'ldirmoqchisiz? Miqdorni raqamda yuboring (masalan: 30000):"
    )
    await callback.answer()


@dp.message(TopUp.entering_amount)
async def topup_amount_received(message: types.Message, state: FSMContext):
    text = message.text.strip().replace(" ", "")
    if not text.isdigit() or int(text) <= 0:
        await message.answer("Iltimos faqat raqam kiriting, masalan: 30000")
        return

    amount = int(text)
    data = await state.get_data()
    method = data["payment_method"]
    uid = message.from_user.id
    user = get_user(uid)

    pending_payments[str(uid)] = {
        "method": method,
        "amount": amount,
        "time": time.time(),
    }
    save_pending()
    await state.clear()

    await message.answer(
        f"💳 To'lov ma'lumotlari\n\n"
        f"To'lov turi: {method}\n"
        f"Summa: {fmt(amount)} so'm\n\n"
        f"Karta raqami: {CARD_NUMBER}\n"
        f"Karta egasi: {CARD_OWNER}\n\n"
        f"Sizning ID: {user['internal_id']}\n\n"
        "⚠️ To'lovni amalga oshirgach, chekni (skrinshotni) shu botga rasm qilib yuboring.\n"
        f"⏰ Diqqat: to'lovdan so'ng 5 daqiqa ichida chek yubormasangiz, chek qabul qilinmaydi.",
        reply_markup=main_menu_keyboard()
    )


@dp.message(F.photo)
async def receipt_handler(message: types.Message, state: FSMContext):
    uid = message.from_user.id
    entry = pending_payments.get(str(uid))

    if not entry:
        await message.answer("Avval «💳 Hisobni to'ldirish» bo'limidan to'lov turini va summasini tanlang.")
        return

    elapsed = time.time() - entry["time"]
    if elapsed > RECEIPT_WAIT_SECONDS:
        del pending_payments[str(uid)]
        save_pending()
        await message.answer(
            "⏰ Vaqt tugagan (5 daqiqadan oshdi). Chek qabul qilinmadi.\n"
            "Iltimos «💳 Hisobni to'ldirish» bo'limidan qaytadan boshlang."
        )
        return

    user = get_user(uid)
    await message.forward(chat_id=ADMIN_ID)
    await bot.send_message(
        ADMIN_ID,
        f"🧾 Yangi chek!\n\n"
        f"Foydalanuvchi ID: {user['internal_id']}\n"
        f"Telegram: {uid} (@{message.from_user.username or 'username yoq'})\n"
        f"To'lov turi: {entry['method']}\n"
        f"Summa: {fmt(entry['amount'])} so'm\n\n"
        f"Tasdiqlash uchun: /add_balance {user['internal_id']} {entry['amount']}"
    )

    del pending_payments[str(uid)]
    save_pending()

    await message.answer("✅ Chekingiz qabul qilindi, tez orada tekshiriladi.")


# ============================================================
#  QO'LLAB-QUVVATLASH
# ============================================================

@dp.message(F.text == "🆘 Qo'llab-quvvatlash")
async def support_handler(message: types.Message, state: FSMContext):
    if not await ensure_ready(message):
        return
    await message.answer(f"🆘 Savol va takliflar uchun murojaat qiling:\n@{SUPPORT_USERNAME}")


# ============================================================
#  BUYURTMALARIM
# ============================================================

STATUS_LABELS = {
    "kutilmoqda": "⏳ Kutilmoqda",
    "yuborildi": "📤 Yuborildi",
    "bajarildi": "✅ Bajarildi",
    "bekor qilindi": "❌ Bekor qilindi",
}


@dp.message(F.text == "📦 Buyurtmalarim")
async def my_orders(message: types.Message, state: FSMContext):
    if not await ensure_ready(message):
        return
    uid = message.from_user.id
    my_list = [(oid, o) for oid, o in orders.items() if o["user_tg_id"] == uid]
    if not my_list:
        await message.answer("Sizda hozircha buyurtmalar yo'q.")
        return

    text = "📦 Sizning buyurtmalaringiz:\n\n"
    for oid, o in sorted(my_list, key=lambda x: int(x[0]), reverse=True)[:20]:
        status = STATUS_LABELS.get(o["status"], o["status"])
        if o["type"] == "premium":
            desc = f"{o['months']} oylik Premium — {o['target_username']}"
        elif o["type"] == "stars":
            desc = f"{o['stars']} Stars — {o['target_username']}"
        elif o["type"] == "smm":
            desc = f"{o['service_name']} — {o['quantity']} dona"
        else:
            desc = o["type"]
        text += f"#{oid} | {desc}\n{status} | {fmt(o['price'])} so'm\n\n"

    await message.answer(text)


# ============================================================
#  ADMIN: BALANSNI TO'LDIRISH VA BUYURTMALARNI BOSHQARISH
# ============================================================

@dp.message(Command("add_balance"))
async def add_balance(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return
    try:
        parts = message.text.split()
        internal_id = int(parts[1])
        amount = int(parts[2])

        tg_id, user = find_by_internal_id(internal_id)
        if not user:
            await message.answer("Bunday ID topilmadi.")
            return

        user["balance"] += amount
        save_users()

        await message.answer(f"✅ ID {internal_id} balansiga {fmt(amount)} so'm qo'shildi.\nYangi balans: {fmt(user['balance'])} so'm")
        try:
            await bot.send_message(
                int(tg_id),
                f"✅ Hisobingiz {fmt(amount)} so'mga to'ldirildi.\nJoriy balans: {fmt(user['balance'])} so'm"
            )
        except Exception:
            pass
    except (IndexError, ValueError):
        await message.answer("Format: /add_balance <ID> <summa>\nMasalan: /add_balance 1001 30000")


@dp.message(Command("pending_orders"))
async def pending_orders_cmd(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return
    pending = [(oid, o) for oid, o in orders.items() if o["status"] == "kutilmoqda"]
    if not pending:
        await message.answer("Kutilayotgan buyurtmalar yo'q.")
        return
    text = "⏳ Kutilayotgan buyurtmalar:\n\n"
    for oid, o in pending:
        if o["type"] == "premium":
            desc = f"{o['months']} oylik Premium — {o['target_username']}"
        elif o["type"] == "stars":
            desc = f"{o['stars']} Stars — {o['target_username']}"
        else:
            desc = o["type"]
        text += f"#{oid} | ID:{o['internal_id']} | {desc} | {fmt(o['price'])} so'm\n"
    await message.answer(text)


@dp.message(Command("complete_order"))
async def complete_order(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return
    try:
        order_id = message.text.split()[1]
        order = orders.get(order_id)
        if not order:
            await message.answer("Bunday buyurtma topilmadi.")
            return
        order["status"] = "bajarildi"
        save_orders()
        await message.answer(f"✅ Buyurtma #{order_id} bajarildi deb belgilandi.")
        try:
            await bot.send_message(order["user_tg_id"], f"✅ Buyurtmangiz (#{order_id}) bajarildi!")
        except Exception:
            pass
    except IndexError:
        await message.answer("Format: /complete_order <buyurtma_raqami>")


# ============================================================
#  ADMIN: SPONSOR / MAJBURIY OBUNA BOSHQARISH
# ============================================================

@dp.message(Command("add_sponsor"))
async def add_sponsor(message: types.Message):
    """Format: /add_sponsor <turi> <username_yoki_link>
    Turlari: channel, group, bot, instagram"""
    if message.from_user.id != ADMIN_ID:
        return
    try:
        parts = message.text.split(maxsplit=2)
        item_type = parts[1].lower()
        value = parts[2].strip()

        if item_type not in ("channel", "group", "bot", "instagram"):
            await message.answer("Turi noto'g'ri. Ruxsat etilganlar: channel, group, bot, instagram")
            return

        if item_type == "instagram":
            url = value if value.startswith("http") else f"https://instagram.com/{value.replace('@', '')}"
            item_id = value.replace("https://instagram.com/", "").replace("@", "")
        else:
            username = value.replace("@", "").replace("https://t.me/", "")
            url = f"https://t.me/{username}"
            item_id = username

        for c in channels:
            if c["id"] == item_id and c["type"] == item_type:
                await message.answer("Bu allaqachon ro'yxatda bor.")
                return

        channels.append({"type": item_type, "id": item_id, "url": url})
        save_channels()
        await message.answer(f"✅ Qo'shildi: [{item_type}] {url}")
    except IndexError:
        await message.answer(
            "Format: /add_sponsor <turi> <username_yoki_link>\n"
            "Turlari: channel, group, bot, instagram"
        )


@dp.message(Command("remove_channel"))
async def remove_channel(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return
    try:
        parts = message.text.split(maxsplit=2)
        item_type = parts[1].lower()
        value = parts[2].strip().replace("@", "").replace("https://instagram.com/", "").replace("https://t.me/", "")

        before = len(channels)
        channels[:] = [c for c in channels if not (c["type"] == item_type and c["id"] == value)]
        save_channels()

        if len(channels) < before:
            await message.answer(f"✅ O'chirildi: [{item_type}] {value}")
        else:
            await message.answer("Bu element ro'yxatda topilmadi.")
    except IndexError:
        await message.answer("Format: /remove_channel <turi> <username>")


@dp.message(Command("list_channels"))
async def list_channels(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return
    if not channels:
        await message.answer("Ro'yxat bo'sh.")
        return
    text = "📋 Majburiy obuna ro'yxati:\n\n"
    for c in channels:
        text += f"[{c['type']}] {c['url']}\n"
    await message.answer(text)


# ============================================================
#  ADMIN: SMM KATEGORIYALARINI KO'RISH
# ============================================================

@dp.message(Command("smm_categories"))
async def smm_categories(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return
    await message.answer("⏳ Kategoriyalar yuklanmoqda...")
    all_services = await smm_get_services(force=True)
    if not all_services:
        await message.answer("❌ API dan ma'lumot olishning imkoni bo'lmadi.")
        return
    categories = sorted(set(str(s.get("category", "")) for s in all_services))
    text = f"📋 Jami {len(all_services)} ta xizmat, {len(categories)} ta kategoriya:\n\n"
    text += "\n".join(categories[:60])
    await message.answer(text[:4000])


# ============================================================
#  RENDER UCHUN "SOXTA" WEB SERVER
#  (Render Web Service portni tekshiradi, shuning uchun Flask
#   orqali kichik bir server ochib qo'yamiz, botga hech qanday
#   aloqasi yo'q, faqat Render "port ochiq" deb bilishi uchun)
# ============================================================

web_app = Flask('')

@web_app.route('/')
def home():
    return "Bot ishlayapti!"

def run_web():
    port = int(os.environ.get("PORT", 8080))
    web_app.run(host='0.0.0.0', port=port)

def keep_alive():
    t = Thread(target=run_web)
    t.start()


# ============================================================
#  ISHGA TUSHIRISH
# ============================================================

async def main():
    print("SMM bot ishga tushdi...")
    keep_alive()
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
