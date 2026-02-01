import telebot
from telebot import types
import sqlite3
from datetime import datetime, timedelta

bot = telebot.TeleBot('7812269940:AAEk5Aw0XUxgphxTSvN_hnhHm0fxl0D0b9s')

# --- БАЗА ДАННЫХ ---
def create_db():
    with sqlite3.connect('tax3.db') as db:
        s = db.cursor()
        s.execute("""CREATE TABLE IF NOT EXISTS profiles (
            user_id INTEGER PRIMARY KEY,
            role TEXT,
            name TEXT,
            from_place TEXT,
            to_place TEXT,
            date TEXT,
            phone TEXT
        )""")
        s.execute("""CREATE TABLE IF NOT EXISTS likes (
            from_id INTEGER,
            to_id INTEGER,
            UNIQUE(from_id, to_id)
        )""")
        db.commit()

create_db()

# --- ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ ---
def get_profile(user_id):
    with sqlite3.connect('tax3.db') as db:
        return db.cursor().execute("SELECT * FROM profiles WHERE user_id = ?", (user_id,)).fetchone()

def get_next_candidate(user_id, role, from_p, to_p, date):
    target_role = 'driver' if role == 'passenger' else 'passenger'
    
    # Очищаем входные данные от лишних пробелов и переводим в нижний регистр
    from_p = from_p.strip().lower()
    to_p = to_p.strip().lower()
    date = date.strip()

    print(f"--- ПОИСК ---")
    print(f"Ищу: {target_role} | Из: '{from_p}' | В: '{to_p}' | Дата: '{date}'")

    with sqlite3.connect('tax2.db') as db:
        sql = """SELECT * FROM profiles 
                 WHERE role = ? 
                 AND from_place = ? 
                 AND to_place = ? 
                 AND date = ?
                 AND user_id != ? 
                 AND user_id NOT IN (SELECT to_id FROM likes WHERE from_id = ?)
                 LIMIT 1"""
        
        res = db.cursor().execute(sql, (target_role, from_p, to_p, date, user_id, user_id)).fetchone()
        
        if res:
            print(f"✅ Нашел: {res[2]}")
        else:
            print(f"❌ Никого не нашел")
        return res

def get_main_menu():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    markup.add("🔍 Найти попутчиков", "📝 Обновить поездку")
    return markup

def get_swipe_keyboard(target_id):
    markup = types.InlineKeyboardMarkup()
    markup.row(
        types.InlineKeyboardButton("❌ Пропустить", callback_data=f"skip_{target_id}"),
        types.InlineKeyboardButton("❤️ Лайк", callback_data=f"like_{target_id}")
    )
    return markup

# --- ЛОГИКА АВТОМАТИЧЕСКОГО ПОИСКА ---
def auto_search(chat_id):
    me = get_profile(chat_id)
    if not me: return
    
    candidate = get_next_candidate(me[0], me[1], me[3], me[4], me[5])
    
    if candidate:
        role_emoji = "🚗 Водитель" if candidate[1] == 'driver' else "🧍 Пассажир"
        # candidate[6] — это как раз номер телефона в нашей таблице
        text = (f"Нашелся {role_emoji}!\n\n"
                f"👤 Имя: {candidate[2]}\n"
                f"📍 Маршрут: {candidate[3].capitalize()} -> {candidate[4].capitalize()}\n"
                f"📅 Дата: {candidate[5]}\n"
                f"📞 Номер: {candidate[6]}") # ДОБАВИЛИ ЭТУ СТРОКУ
        
        bot.send_message(chat_id, text, reply_markup=get_swipe_keyboard(candidate[0]))
    else:
        bot.send_message(chat_id, "Пока новых анкет нет 😔", reply_markup=get_main_menu())

# --- ОБРАБОТКА КОМАНД ---
@bot.message_handler(commands=['start'])
def start(message):
    bot.send_message(message.chat.id, "Привет! Найдем тебе попутку.", reply_markup=get_main_menu())

user_data = {}

@bot.message_handler(func=lambda m: m.text in ["📝 Создать поездку", "📝 Обновить поездку"])
def reg_start(message):
    markup = types.InlineKeyboardMarkup()
    markup.row(types.InlineKeyboardButton("Я Пассажир 🧍", callback_data="set_passenger"),
               types.InlineKeyboardButton("Я Водитель 🚗", callback_data="set_driver"))
    bot.send_message(message.chat.id, "Выберите вашу роль:", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith('set_'))
def set_role(call):
    role = call.data.split('_')[1]
    user_data[call.message.chat.id] = {'role': role}
    bot.send_message(call.message.chat.id, "Напишите маршрут (Например: Бишкек - Каракол)")

@bot.message_handler(func=lambda m: m.chat.id in user_data and 'from' not in user_data[m.chat.id])
def get_route(message):
    try:
        f, t = message.text.split('-')
        user_data[message.chat.id]['from'] = f.strip().lower()
        user_data[message.chat.id]['to'] = t.strip().lower()
        
        markup = types.ReplyKeyboardMarkup(resize_keyboard=True, one_time_keyboard=True)
        markup.add("Сегодня", "Завтра")
        bot.send_message(message.chat.id, "Когда планируете ехать?", reply_markup=markup)
    except:
        bot.send_message(message.chat.id, "Используйте формат: Откуда - Куда")

@bot.message_handler(func=lambda m: m.chat.id in user_data and 'from' in user_data[m.chat.id] and 'date' not in user_data[m.chat.id])
def get_date(message):
    text = message.text.lower()
    if text == "сегодня":
        date_str = datetime.now().strftime("%d.%m.%Y")
    elif text == "завтра":
        date_str = (datetime.now() + timedelta(days=1)).strftime("%d.%m.%Y")
    else:
        date_str = text
    
    user_data[message.chat.id]['date'] = date_str
    # Добавляем запрос номера телефона кнопкой
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, one_time_keyboard=True)
 # Было: button = types.KeyboardButton("📱 Отправить номер телефона", contact=True)
# Стало:
    button = types.KeyboardButton("📱 Отправить номер телефона", request_contact=True)
    markup.add(button)
    bot.send_message(message.chat.id, "Пожалуйста, поделитесь номером телефона для связи в случае Мэтча:", reply_markup=markup)

@bot.message_handler(content_types=['contact', 'text'], func=lambda m: m.chat.id in user_data and 'date' in user_data[m.chat.id])
def finalize_reg(message):
    if message.content_type == 'contact':
        phone = message.contact.phone_number
    else:
        phone = message.text # На случай, если введет вручную

    data = user_data[message.chat.id]
    with sqlite3.connect('tax3.db') as db:
        db.cursor().execute("""REPLACE INTO profiles (user_id, role, name, from_place, to_place, date, phone) 
                               VALUES (?,?,?,?,?,?,?)""",
                           (message.chat.id, data['role'], message.from_user.first_name, 
                            data['from'], data['to'], data['date'], phone))
    
    del user_data[message.chat.id]
    bot.send_message(message.chat.id, "✅ Поездка сохранена!", reply_markup=get_main_menu())
    auto_search(message.chat.id)

@bot.callback_query_handler(func=lambda call: call.data.startswith(('like_', 'skip_')))
def handle_swipe(call):
    action, target_id = call.data.split('_')
    me = get_profile(call.message.chat.id)
    
    if action == 'like':
        with sqlite3.connect('tax3.db') as db:
            s = db.cursor()
            s.execute("INSERT OR IGNORE INTO likes VALUES (?,?)", (me[0], target_id))
            match = s.execute("SELECT * FROM likes WHERE from_id = ? AND to_id = ?", (target_id, me[0])).fetchone()
            if match:
                target_prof = get_profile(target_id)
                # Показываем номер ТЕЛЕФОНА при мэтче
                bot.send_message(me[0], f"❤️ Мэтч! \n👤 Имя: {target_prof[2]}\n📞 Номер: {target_prof[6]}\nСвяжитесь сейчас!")
                bot.send_message(target_id, f"❤️ Мэтч! \n👤 Имя: {me[2]}\n📞 Номер: {me[6]}\nСам хотят поехать!")
    
    bot.delete_message(call.message.chat.id, call.message.message_id)
    auto_search(call.message.chat.id)

@bot.message_handler(func=lambda m: m.text == "🔍 Найти попутчиков")
def manual_search(message):
    auto_search(message.chat.id)

bot.polling(non_stop=True)