import telebot
from telebot import types
import sqlite3
import threading
import os

# ==================== تنظیمات ====================
# توکن به صورت امن از تنظیمات سایت (Environment Variables) خوانده می‌شود
TOKEN = os.environ.get("BOT_TOKEN")

if not TOKEN:
    print("⚠️ خطا: متغیر محیطی BOT_TOKEN تنظیم نشده است!")
    exit(1)

# --- اتصال به بله ---
telebot.apihelper.API_URL = "https://tapi.bale.ai/bot{0}/{1}"
bot = telebot.TeleBot(TOKEN)

# ==================== اتصال به دیتابیس ====================
# نکته: در سایت‌های ابری، این فایل ممکنه با ری‌استارت پاک بشه. برای استفاده جدی باید دیتابیس ابری وصل کنیم.
conn = sqlite3.connect('team_bot.db', check_same_thread=False)
db_lock = threading.Lock()

with db_lock:
    cursor = conn.cursor()
    cursor.execute("""CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY,
        full_name TEXT,
        phone TEXT,
        game_id TEXT,
        role TEXT DEFAULT 'player',
        status TEXT DEFAULT 'pending'
    )""")
    cursor.execute("""CREATE TABLE IF NOT EXISTS tournaments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT,
        status TEXT DEFAULT 'draft'
    )""")
    conn.commit()

# ==================== توابع کمکی ====================
def get_user(user_id):
    with db_lock:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
        user = cursor.fetchone()
        cursor.close()
        return user

def is_admin(user_id):
    user = get_user(user_id)
    return user and user[4] == 'admin'

def get_pending_users():
    with db_lock:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM users WHERE status = 'pending'")
        users = cursor.fetchall()
        cursor.close()
        return users

def get_approved_users():
    with db_lock:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM users WHERE status = 'approved'")
        users = cursor.fetchall()
        cursor.close()
        return users

# ==================== منوها ====================
def show_start_menu(chat_id):
    markup = types.InlineKeyboardMarkup(row_width=1)
    btn_join = types.InlineKeyboardButton("📝 درخواست عضویت در تیم", callback_data="req_join")
    btn_member = types.InlineKeyboardButton("🔐 من قبلاً عضو هستم", callback_data="login_member")
    markup.add(btn_join, btn_member)
    
    text = "👋 **به ربات تیم یونیتی خوش آمدید!**\n\nبرای ادامه یکی از گزینه‌های زیر را انتخاب کنید:"
    bot.send_message(chat_id, text, reply_markup=markup)

def show_member_menu(chat_id, user_id, user_name):
    markup = types.InlineKeyboardMarkup(row_width=1)
    btn1 = types.InlineKeyboardButton("🏆 بخش تورنومنت‌ها", callback_data="tournaments")
    btn2 = types.InlineKeyboardButton("📊 جدول حذفی مسابقات", callback_data="bracket")
    btn3 = types.InlineKeyboardButton("👤 پروفایل من", callback_data="profile")
    markup.add(btn1, btn2, btn3)
    
    if is_admin(user_id):
        btn_admin = types.InlineKeyboardButton("👑 پنل مدیریت", callback_data="admin_panel")
        markup.add(btn_admin)
    
    text = f"🏠 **منوی اعضای تیم**\nخوش آمدی {user_name} عزیز!\nلطفاً یک گزینه را انتخاب کنید:"
    bot.send_message(chat_id, text, reply_markup=markup)

def show_admin_panel(chat_id):
    markup = types.InlineKeyboardMarkup(row_width=1)
    btn_pending = types.InlineKeyboardButton("📋 درخواست‌های در انتظار", callback_data="admin_pending")
    btn_members = types.InlineKeyboardButton("👥 لیست اعضای تیم", callback_data="admin_members")
    btn_back = types.InlineKeyboardButton("🔙 بازگشت به منوی اصلی", callback_data="login_member")
    markup.add(btn_pending, btn_members, btn_back)
    
    text = "👑 **پنل مدیریت**\nچه کاری می‌خواهید انجام دهید؟"
    bot.send_message(chat_id, text, reply_markup=markup)

# ==================== دستور /start ====================
@bot.message_handler(commands=['start'])
def start_handler(message):
    bot.clear_step_handler_by_chat_id(message.chat.id) 
    show_start_menu(message.chat.id)

# ==================== فرم ثبت‌نام ====================
def process_name(message):
    full_name = message.text
    msg = bot.reply_to(message, "📱 شماره تماس خود را وارد کنید:")
    bot.register_next_step_handler(msg, process_phone, full_name)

def process_phone(message, full_name):
    phone = message.text
    msg = bot.reply_to(message, "🎮 آی‌دی بازیکن خود در بازی را وارد کنید:")
    bot.register_next_step_handler(msg, process_game_id, full_name, phone)

def process_game_id(message, full_name, phone):
    game_id = message.text
    user_id = message.from_user.id
    
    with db_lock:
        cursor = conn.cursor()
        cursor.execute("INSERT OR REPLACE INTO users (user_id, full_name, phone, game_id, status) VALUES (?, ?, ?, ?, 'pending')", (user_id, full_name, phone, game_id))
        conn.commit()
        cursor.close()
    
    bot.reply_to(message, "✅ اطلاعات شما با موفقیت ثبت شد.\n⏳ پس از تأیید ادمین، به شما اطلاع داده می‌شود.")

# ==================== هندل دکمه‌ها ====================
@bot.callback_query_handler(func=lambda call: True)
def callback_handler(call):
    user_id = call.from_user.id
    
    if call.data == "req_join":
        user = get_user(user_id)
        if user:
            if user[5] == 'approved':
                bot.answer_callback_query(call.id, "شما قبلاً عضو شده‌اید! از گزینه 'من عضو هستم' استفاده کنید.", show_alert=True)
            elif user[5] == 'pending':
                bot.answer_callback_query(call.id, "⏳ درخواست شما در حال بررسی است. منتظر بمانید.", show_alert=True)
            else:
                bot.answer_callback_query(call.id, "❌ درخواست شما قبلاً رد شده است.", show_alert=True)
        else:
            bot.answer_callback_query(call.id)
            msg = bot.send_message(call.message.chat.id, "لطفاً **نام و نام خانوادگی** خود را وارد کنید:")
            bot.register_next_step_handler(msg, process_name)
            
    elif call.data == "login_member":
        user = get_user(user_id)
        if user and user[5] == 'approved':
            bot.answer_callback_query(call.id)
            show_member_menu(call.message.chat.id, user_id, user[1])
        elif user and user[5] == 'pending':
            bot.answer_callback_query(call.id, "⏳ درخواست شما هنوز تأیید نشده است.", show_alert=True)
        else:
            bot.answer_callback_query(call.id, "❌ شما در سیستم ثبت نشده‌اید یا رد شده‌اید.", show_alert=True)

    elif call.data == "admin_panel":
        if is_admin(user_id):
            bot.answer_callback_query(call.id)
            show_admin_panel(call.message.chat.id)
        else:
            bot.answer_callback_query(call.id, "شما ادمین نیستید!", show_alert=True)

    elif call.data == "admin_pending":
        if is_admin(user_id):
            pending_users = get_pending_users()
            if not pending_users:
                bot.answer_callback_query(call.id, "هیچ درخواستی در انتظار نیست.", show_alert=True)
            else:
                bot.send_message(call.message.chat.id, f"📋 شما {len(pending_users)} درخواست در انتظار دارید:")
                for u in pending_users:
                    markup = types.InlineKeyboardMarkup()
                    btn_approve = types.InlineKeyboardButton("✅ تأیید", callback_data=f"approve_{u[0]}")
                    btn_reject = types.InlineKeyboardButton("❌ رد", callback_data=f"reject_{u[0]}")
                    markup.add(btn_approve, btn_reject)
                    text = f"👤 **نام:** {u[1]}\n📱 **تلفن:** {u[2]}\n🎮 **آی‌دی:** {u[3]}"
                    bot.send_message(call.message.chat.id, text, reply_markup=markup)
                bot.answer_callback_query(call.id)

    elif call.data == "admin_members":
        if is_admin(user_id):
            members = get_approved_users()
            if not members:
                bot.answer_callback_query(call.id, "هیچ عضوی ثبت نشده است.", show_alert=True)
            else:
                text = "👥 **لیست اعضای تیم:**\n\n"
                for i, m in enumerate(members, 1):
                    text += f"{i}. {m[1]} | آی‌دی: {m[3]}\n"
                bot.send_message(call.message.chat.id, text)
            bot.answer_callback_query(call.id)

    elif call.data.startswith("approve_"):
        if is_admin(user_id):
            target_id = int(call.data.split("_")[1])
            with db_lock:
                cursor = conn.cursor()
                cursor.execute("UPDATE users SET status = 'approved' WHERE user_id = ?", (target_id,))
                conn.commit()
                cursor.close()
            bot.answer_callback_query(call.id, "کاربر تأیید شد.")
            try:
                bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id, reply_markup=None)
                bot.send_message(call.message.chat.id, f"✅ کاربر با آی‌دی {target_id} تأیید شد.")
            except:
                pass
        else:
            bot.answer_callback_query(call.id, "شما ادمین نیستید!", show_alert=True)
            
    elif call.data.startswith("reject_"):
        if is_admin(user_id):
            target_id = int(call.data.split("_")[1])
            with db_lock:
                cursor = conn.cursor()
                cursor.execute("UPDATE users SET status = 'rejected' WHERE user_id = ?", (target_id,))
                conn.commit()
                cursor.close()
            bot.answer_callback_query(call.id, "کاربر رد شد.")
            try:
                bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id, reply_markup=None)
                bot.send_message(call.message.chat.id, f"❌ کاربر با آی‌دی {target_id} رد شد.")
            except:
                pass
        else:
            bot.answer_callback_query(call.id, "شما ادمین نیستید!", show_alert=True)

    elif call.data == "profile":
        user = get_user(user_id)
        text = f"👤 **پروفایل شما:**\nنام: {user[1]}\nآی‌دی بازی: {user[3]}\nوضعیت: {user[5]}"
        bot.send_message(user_id, text)
        bot.answer_callback_query(call.id)
        
    elif call.data == "tournaments":
        bot.send_message(user_id, "🏆 بخش تورنومنت‌ها به‌زودی فعال می‌شود.")
        bot.answer_callback_query(call.id)
        
    elif call.data == "bracket":
        bot.send_message(user_id, "📊 بخش جدول حذفی به‌زودی فعال می‌شود.")
        bot.answer_callback_query(call.id)

# ==================== اجرای ربات ====================
if __name__ == "__main__":
    print("🚀 ربات روشن شد. در حال اتصال به بله...")
    bot.infinity_polling(none_stop=True, interval=1, timeout=20)
