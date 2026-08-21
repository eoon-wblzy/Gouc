import os, sys, subprocess, sqlite3, re, random, string, requests, asyncio
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, filters, ContextTypes
from telethon import TelegramClient
from telethon.sessions import StringSession

# --- CONFIGURATION ---
API_ID = int(os.getenv("API_ID", "35379490"))
API_HASH = os.getenv("API_HASH", "3e87a51d5ddc95ebb7b4cc3ee219e9c6")
BOT_TOKEN = os.getenv("BOT_TOKEN", "8845412342:AAH60FXbpo61eJvdvBz2upOZAsKmMJvdFvo")
ADMIN_ID = int(os.getenv("ADMIN_ID", "7194867487"))

NEXA_API_KEY = "nxa_a9077663617f059b83ee82c0f70767e935395a3f"
NEXA_BASE_URL = "https://nexaotpservice.com/api/v1"
NEXA_HEADERS = {"x-api-key": NEXA_API_KEY, "Content-Type": "application/json"}

CHANNEL_1, CHANNEL_2, SUPPORT_GROUP_LINK = "https://t.me/wblzy", "https://t.me/+XJH3MTsaXU1lOGRh", "https://t.me/dynits"
LOG_CHANNEL_ID = -1003819571235
DEFAULT_QR_URL = os.getenv("DEFAULT_QR_URL", "https://ibb.co/example_qr")
DEFAULT_BINANCE_QR = os.getenv("DEFAULT_BINANCE_QR", "https://ibb.co/example_qr")
DEFAULT_BINANCE_ID = os.getenv("DEFAULT_BINANCE_ID", "1116711593")

# --- DATABASE SETUP ---
db = sqlite3.connect("bot_database.db", check_same_thread=False)
cur = db.cursor()
cur.execute('CREATE TABLE IF NOT EXISTS users (user_id INTEGER PRIMARY KEY, balance REAL, verified INTEGER)')
cur.execute('CREATE TABLE IF NOT EXISTS sessions (id INTEGER PRIMARY KEY AUTOINCREMENT, server TEXT, phone TEXT, country TEXT, price REAL, password TEXT, session TEXT, status TEXT, sold_to INTEGER)')
cur.execute('CREATE TABLE IF NOT EXISTS deposits (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, amount REAL, method TEXT, proof TEXT, status TEXT)')
cur.execute('CREATE TABLE IF NOT EXISTS redeem_codes (code TEXT PRIMARY KEY, amount REAL, used INTEGER DEFAULT 0)')
cur.execute('CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)')
cur.execute('CREATE TABLE IF NOT EXISTS server3_services (id INTEGER PRIMARY KEY AUTOINCREMENT, country TEXT, service_code TEXT, service_name TEXT, range_pattern TEXT, price REAL)')
cur.execute('CREATE TABLE IF NOT EXISTS server3_orders (order_id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, number_id TEXT, phone TEXT, country TEXT, service_name TEXT, price REAL, status TEXT)')
db.commit()

cur.execute("INSERT OR IGNORE INTO settings (key, value) VALUES ('qr_url', ?)", (DEFAULT_QR_URL,))
cur.execute("INSERT OR IGNORE INTO settings (key, value) VALUES ('binance_qr', ?)", (DEFAULT_BINANCE_QR,))
cur.execute("INSERT OR IGNORE INTO settings (key, value) VALUES ('binance_id', ?)", (DEFAULT_BINANCE_ID,))
db.commit()

class UserDB:
    async def get(self, u):
        cur.execute("SELECT balance, verified FROM users WHERE user_id = ?", (u,))
        r = cur.fetchone()
        return {"balance": r[0], "verified": bool(r[1])} if r else None
    async def set_bal(self, u, a):
        cur.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (a, u)); db.commit()
    async def add(self, u):
        cur.execute("INSERT OR REPLACE INTO users (user_id, balance, verified) VALUES (?, 0.0, 0)", (u,)); db.commit()
    async def verify(self, u):
        cur.execute("UPDATE users SET verified = 1 WHERE user_id = ?", (u,)); db.commit()

users_db, user_states, admin_states = UserDB(), {}, {}

# --- CHANNEL LOG FUNCTION ---
async def send_purchase_log(bot, phone, country, srv, app="Telegram", otp="Pending", pwd="None"):
    try:
        masked = phone[:6] + "•••••" if len(phone) > 6 else "+••••••••"
        s_num = "3" if "3" in srv else ("2" if "2" in srv else "1")
        b_name = (await bot.get_me()).username or "AltSellbot"
        msg = (
            ""
            "✅ New Number Purchase Successful ”\n\n"
            f"— Country: {country}\n"
            f"— Application: {app} 🍷\n\n"
            f"+ Number: {masked} 📞\n"
            f"+ OTP: {otp} 💬\n"
            f"+ Server: Server ({s_num}) 🥂\n\n"
            f"✨ @Xvaluts || @{b_name} ✨"
        )
        await bot.send_message(
            chat_id=LOG_CHANNEL_ID,
            text=msg,
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🛒 • Buy Now • 🛒", url=f"https://t.me/{b_name}")]])
        )
    except Exception as e:
        print(f"Log Error: {e}")

async def get_s_otp(s_val):
    otp = "Not received yet"
    try:
        sc = TelegramClient(s_val.replace(".session","") if s_val.endswith(".session") else StringSession(s_val), API_ID, API_HASH)
        await sc.connect()
        if await sc.is_user_authorized():
            async for m in sc.iter_messages(777000, limit=1):
                for d in re.findall(r'\d+', m.text):
                    if len(d) in [5,6]:
                        otp = d
                        break
        await sc.disconnect()
    except:
        pass
    return otp

# --- USER MENUS ---
async def start_command(u: Update, c: ContextTypes.DEFAULT_TYPE):
    user = u.effective_user
    d = await users_db.get(user.id)
    if not d:
        await users_db.add(user.id)
        d = {"verified": False, "balance": 0.0}
    if not d["verified"]:
        txt = "🌟 Welcome To the Bot! 🍷\n\n❆ please join our official channels\n▢ Connect in the support group chat\n\n▣ Click 'Verify' after joining everything successfully!"
        kb = [
            [InlineKeyboardButton("📢 XvaIuts", url=CHANNEL_1), InlineKeyboardButton("🛠️ Purchase", url=CHANNEL_2)],
            [InlineKeyboardButton("💬 Support", url=SUPPORT_GROUP_LINK)],
            [InlineKeyboardButton("♦️ Verify", callback_data="verify_join")]
        ]
        await u.message.reply_text(txt, reply_markup=InlineKeyboardMarkup(kb))
    else:
        await show_main_menu(u)

async def show_main_menu(u, edit=False):
    usr = u.effective_user
    d = await users_db.get(usr.id)
    bal = d["balance"] if d else 0.0
    txt = (
        f"Hey, {usr.first_name}! 🍷\n"
        f"Welcome To Account Robot- Fastest\n"
        f"Telegram Account Seller Bot🥂\n\n"
        f"🚀 Enjoy Fast Account buying Experience !\n"
        f"----------------------------------------\n"
        f"💳 Balance: ₹{bal:.2f}"
    )
    kb = [
        [InlineKeyboardButton("💸 Balance", callback_data="my_prof"), InlineKeyboardButton("🛒 Buy Account", callback_data="buy_acc")],
        [InlineKeyboardButton("💳 Recharge", callback_data="deposit"), InlineKeyboardButton("👤 Account", callback_data="my_acc")],
        [InlineKeyboardButton("🎉 Redeem", callback_data="redeem"), InlineKeyboardButton("📄 History", callback_data="main_menu")]
    ]
    msg = u.callback_query.message if getattr(u, "callback_query", None) else getattr(u, "message", None)
    if edit and msg:
        try:
            await msg.edit_text(txt, reply_markup=InlineKeyboardMarkup(kb))
            return
        except:
            pass
    if msg:
        await msg.reply_text(txt, reply_markup=InlineKeyboardMarkup(kb))

async def my_profile(u: Update, c: ContextTypes.DEFAULT_TYPE):
    q = u.callback_query
    await q.answer()
    uid = q.from_user.id
    d = await users_db.get(uid)
    bal = d["balance"] if d else 0.0
    await q.message.edit_text(f"User Profile 📊\n\nID: {uid}\nBalance: ₹{bal:.2f}", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("◾ Back to Menu", callback_data="main_menu")]]))

async def account_info(u: Update, c: ContextTypes.DEFAULT_TYPE):
    q = u.callback_query
    await q.answer()
    uid = q.from_user.id
    d = await users_db.get(uid)
    bal = d["balance"] if d else 0.0
    await q.message.edit_text(f"Account Details 👤\n\nTelegram ID: {uid}\nCurrent Balance: ₹{bal:.2f}\nStatus: Verified & Active", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("◾ Back to Menu", callback_data="main_menu")]]))

async def deposit_menu(u: Update, c: ContextTypes.DEFAULT_TYPE):
    q = u.callback_query
    await q.answer()
    kb = [
        [InlineKeyboardButton("UPI QR Code", callback_data="dep_upi"), InlineKeyboardButton("Binance Pay", callback_data="dep_binance")],
        [InlineKeyboardButton("◾ Back to Menu", callback_data="main_menu")]
    ]
    await q.message.edit_text("Select Deposit Gateway: 🌐", reply_markup=InlineKeyboardMarkup(kb))

async def select_deposit_method(u: Update, c: ContextTypes.DEFAULT_TYPE):
    q = u.callback_query
    await q.answer()
    m = q.data.replace("dep_", "")
    user_states[q.from_user.id] = {"action": "deposit", "method": m, "step": "waiting_amount"}
    await q.message.edit_text(f"Enter amount to deposit via {m.upper()} (e.g., 100, 500): 💵", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("◾ Cancel", callback_data="main_menu")]]))

async def user_redeem_menu(u: Update, c: ContextTypes.DEFAULT_TYPE):
    q = u.callback_query
    await q.answer()
    user_states[q.from_user.id] = {"action": "redeem"}
    await q.message.edit_text("Redeem Voucher Code 🎫\n\nPlease enter your gift/voucher code below:", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("◾ Cancel", callback_data="main_menu")]]))

# --- SERVER PURCHASE MENUS ---
async def buy_accounts_menu(u: Update, c: ContextTypes.DEFAULT_TYPE):
    q = u.callback_query
    await q.answer()
    kb = [
        [InlineKeyboardButton("Server 1", callback_data="srv_server1"), InlineKeyboardButton("Server 2", callback_data="server_select_server2")],
        [InlineKeyboardButton("Server 3 (API Live)", callback_data="srv_server3")],
        [InlineKeyboardButton("◾ Home", callback_data="main_menu")]
    ]
    d = await users_db.get(q.from_user.id)
    bal = d["balance"] if d else 0.0
    txt = f"Buy SpamFree Telegram accounts:\n—————————————————\n• Total balance: ₹{bal:.2f}\n• Select Server Below\n• Page 1 of 1\n✅ Successful Purchases"
    await q.message.edit_text(txt, reply_markup=InlineKeyboardMarkup(kb))

async def select_server_countries(u: Update, c: ContextTypes.DEFAULT_TYPE):
    q = u.callback_query
    srv = q.data.replace("srv_", "").replace("server_select_", "")
    btns = []
    if srv == "server3":
        cur.execute("SELECT id, country, price FROM server3_services")
        for r in cur.fetchall():
            btns.append([InlineKeyboardButton(f"{r[1]} | ₹{r[2]}", callback_data=f"buys3_{r[0]}")])
        s_title = "Server (3 - API)"
    else:
        cur.execute("SELECT country, price, COUNT(*) FROM sessions WHERE server = ? AND status = 'available' GROUP BY country", (srv,))
        for r in cur.fetchall():
            btns.append([InlineKeyboardButton(f"{r[0]} | ₹{r[1] or 50.0}", callback_data=f"buycnt_{srv}_{r[0]}")])
        s_title = f"Server ({'1' if '1' in srv else '2'})"
    btns.append([InlineKeyboardButton("◾ Home", callback_data="buy_acc")])
    d = await users_db.get(q.from_user.id)
    bal = d["balance"] if d else 0.0
    txt = f"Buy SpamFree Telegram accounts:\n—————————————————\n• Total balance: ₹{bal:.2f}\n• Server: {s_title}\n• Page 1 of 1\n✅ Successful Purchases"
    await q.message.edit_text(txt, reply_markup=InlineKeyboardMarkup(btns))

async def buy_from_country(u: Update, c: ContextTypes.DEFAULT_TYPE):
    q = u.callback_query
    s, cntry = q.data.replace("buycnt_", "").split("_", 1)
    cur.execute("SELECT price FROM sessions WHERE server = ? AND country = ? LIMIT 1", (s, cntry))
    r = cur.fetchone()
    p = r[0] if r else 55.0
    cur.execute("SELECT COUNT(*) FROM sessions WHERE server = ? AND country = ? AND status = 'available'", (s, cntry))
    cnt = cur.fetchone()[0]
    txt = f"Click Buy to Purchase an account:\n—————————————————\nCountry: {cntry} | ₹{p}\n\n• Price: ₹{p}\n• Stock: {cnt}\n• Server - ({'1' if '1' in s else '2'})\n—————————————————"
    kb = [
        [InlineKeyboardButton("◾ Buy", callback_data=f"confbuy_{s}_{cntry}")],
        [InlineKeyboardButton("◾ Back", callback_data=f"srv_{s}")]
    ]
    await q.message.edit_text(txt, reply_markup=InlineKeyboardMarkup(kb))

async def confirm_purchase(u: Update, c: ContextTypes.DEFAULT_TYPE):
    q = u.callback_query
    s, cntry = q.data.replace("confbuy_", "").split("_", 1)
    uid = q.from_user.id
    udata = await users_db.get(uid)
    cur.execute("SELECT id, session, phone, country, price, password FROM sessions WHERE server = ? AND country = ? AND status = 'available' LIMIT 1", (s, cntry))
    r = cur.fetchone()
    if not r:
        await q.answer("Stock out for this country!", show_alert=True)
        return
    sid, sval, ph, cntry_name, pr, pwd = r[0], r[1], r[2], r[3], r[4] or 50.0, r[5]
    if udata["balance"] < pr:
        await q.answer(f"Low balance! Required: ₹{pr}", show_alert=True)
        return
    cur.execute("UPDATE sessions SET status = 'sold', sold_to = ? WHERE id = ?", (uid, sid))
    db.commit()
    await users_db.set_bal(uid, -pr)
    await q.answer("Processing purchase... 🔄", show_alert=False)
    otp = await get_s_otp(sval)
    msg = f"✅ New Number Purchase Successful\n\n━ Country: {cntry_name}\n━ Application: Telegram 🍷\n\n▣ Number: {ph} 📞\n▣ OTP: {otp} 💬\n▣ Server: {s.capitalize()} 🥂\n▣ Password: {pwd} 🔐\n\n@XvaIuts † @AltSellbot"
    kb = [
        [InlineKeyboardButton("Get OTP", callback_data=f"gotp_{sid}")],
        [InlineKeyboardButton("◾ Back to Menu", callback_data="main_menu")]
    ]
    await q.message.edit_text(msg, reply_markup=InlineKeyboardMarkup(kb))
    if otp not in ["Not received yet", "Session Expired"]:
        await send_purchase_log(c.bot, ph, cntry_name, s, "Telegram", otp, pwd)

async def get_otp_callback(u: Update, c: ContextTypes.DEFAULT_TYPE):
    q = u.callback_query
    sid = int(q.data.replace("gotp_", ""))
    cur.execute("SELECT session, phone, country, password, server, sold_to FROM sessions WHERE id = ?", (sid,))
    r = cur.fetchone()
    if not r or q.from_user.id != r[5]:
        await q.answer("Unauthorized or Session not found!", show_alert=True)
        return
    otp = await get_s_otp(r[0])
    msg = f"✅ New Number Purchase Successful\n\n━ Country: {r[2]}\n━ Application: Telegram 🍷\n\n▣ Number: {r[1]} 📞\n▣ OTP: {otp} 💬\n▣ Server: {r[4].capitalize()} 🥂\n▣ Password: {r[3]} 🔐\n\n@XvaIuts † @AltSellbot"
    try:
        await q.message.edit_text(msg, reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Get OTP", callback_data=f"gotp_{sid}")], [InlineKeyboardButton("◾ Back to Menu", callback_data="main_menu")]]))
    except:
        pass
    if otp not in ["Not received yet", "Session Expired"]:
        await send_purchase_log(c.bot, r[1], r[2], r[4], "Telegram", otp, r[3])

# --- SERVER 3 API LOGIC ---
async def handle_s3_flow(u: Update, c: ContextTypes.DEFAULT_TYPE):
    q = u.callback_query
    if q.data.startswith("buys3_"):
        sid = int(q.data.replace("buys3_", ""))
        cur.execute("SELECT country, service_name, price, range_pattern FROM server3_services WHERE id = ?", (sid,))
        r = cur.fetchone()
        txt = f"Click Buy to Purchase an account:\n—————————————————\nCountry: {r[0]} | ₹{r[2]}\n\n• Application: {r[1]}\n• Price: ₹{r[2]}\n• Server - 3\n—————————————————"
        kb = [
            [InlineKeyboardButton("◾ Buy", callback_data=f"confs3_{sid}")],
            [InlineKeyboardButton("◾ Back", callback_data="srv_server3")]
        ]
        await q.message.edit_text(txt, reply_markup=InlineKeyboardMarkup(kb))
    elif q.data.startswith("confs3_"):
        sid = int(q.data.replace("confs3_", ""))
        uid = q.from_user.id
        cur.execute("SELECT order_id FROM server3_orders WHERE user_id = ? AND status = 'active'", (uid,))
        if cur.fetchone():
            await q.answer("You already have an active number! Finish it first.", show_alert=True)
            return
        cur.execute("SELECT country, service_code, service_name, range_pattern, price FROM server3_services WHERE id = ?", (sid,))
        r = cur.fetchone()
        cntry, scode, sname, rng, pr = r[0], r[1], r[2], r[3], r[4]
        udata = await users_db.get(uid)
        if udata["balance"] < pr:
            await q.answer(f"Low balance! Required: ₹{pr}", show_alert=True)
            return
        await q.answer("Requesting number from API... 🔄")
        try:
            res = requests.post(f"{NEXA_BASE_URL}/numbers/get", json={"service": scode, "range": rng}, headers=NEXA_HEADERS, timeout=15).json()
            if res.get("success"):
                nid, ph = res["number_id"], res["number"]
                await users_db.set_bal(uid, -pr)
                cur.execute("INSERT INTO server3_orders (user_id, number_id, phone, country, service_name, price, status) VALUES (?, ?, ?, ?, ?, ?, 'active')", (uid, nid, ph, cntry, sname, pr))
                db.commit()
                oid = cur.lastrowid
                msg = f"✅ New Number Purchase Successful\n\n━ Country: {cntry}\n━ Application: {sname} 🍷\n\n▣ Number: {ph} 📞\n▣ OTP: Not received yet 💬\n▣ Server: Server (3) 🥂\n▣ Password: None 🔐\n\n@XvaIuts † @AltSellbot"
                kb = [
                    [InlineKeyboardButton("📩 Receive OTP", callback_data=f"s3otp_{oid}")],
                    [InlineKeyboardButton("❌ Cancel & Refund", callback_data=f"s3cnl_{oid}")],
                    [InlineKeyboardButton("◾ Back to Menu", callback_data="main_menu")]
                ]
                await q.message.edit_text(msg, reply_markup=InlineKeyboardMarkup(kb))
            else:
                await q.message.reply_text(f"❌ API Error: {res.get('error', 'Stock empty')}")
        except Exception as e:
            await q.message.reply_text(f"❌ Connection Failed: {e}")

async def s3_otp_action(u: Update, c: ContextTypes.DEFAULT_TYPE):
    q = u.callback_query
    if q.data.startswith("s3otp_"):
        oid = int(q.data.replace("s3otp_", ""))
        cur.execute("SELECT user_id, number_id, phone, country, service_name, status FROM server3_orders WHERE order_id = ?", (oid,))
        r = cur.fetchone()
        if not r or r[0] != q.from_user.id or r[5] != 'active':
            await q.answer("Order expired/completed!", show_alert=True)
            return
        await q.answer("Checking OTP... 🔄")
        try:
            res = requests.get(f"{NEXA_BASE_URL}/numbers/{r[1]}/sms", headers=NEXA_HEADERS, timeout=12).json()
            otp = res["sms"][0].get("code") if isinstance(res.get("sms"), list) and len(res["sms"]) > 0 else res.get("otp")
            if otp:
                cur.execute("UPDATE server3_orders SET status = 'completed' WHERE order_id = ?", (oid,))
                db.commit()
                msg = f"✅ OTP Received Successfully\n\n━ Country: {r[3]}\n━ Application: {r[4]} 🍷\n\n▣ Number: {r[2]} 📞\n▣ OTP: {otp} 💬\n▣ Server: Server (3) 🥂\n▣ Password: None 🔐\n\n@XvaIuts † @AltSellbot"
                await q.message.edit_text(msg, reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("◾ Back to Menu", callback_data="main_menu")]]))
                await send_purchase_log(c.bot, r[2], r[3], "server3", r[4], str(otp), "None")
            else:
                await q.answer("⏳ OTP not received yet. Please wait and try again in 10-15 seconds.", show_alert=True)
        except:
            await q.answer("Error contacting OTP server.", show_alert=True)
    elif q.data.startswith("s3cnl_"):
        oid = int(q.data.replace("s3cnl_", ""))
        cur.execute("SELECT user_id, price, status FROM server3_orders WHERE order_id = ?", (oid,))
        r = cur.fetchone()
        if r and r[2] == 'active':
            cur.execute("UPDATE server3_orders SET status = 'cancelled' WHERE order_id = ?", (oid,))
            db.commit()
            await users_db.set_bal(q.from_user.id, r[1])
            await q.message.edit_text(f"❌ Order Cancelled!\n\n₹{r[1]:.2f} has been refunded to your wallet.", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("◾ Back to Menu", callback_data="main_menu")]]))

# --- ADMIN PANEL ---
async def admin_panel_command(u: Update, c: ContextTypes.DEFAULT_TYPE):
    uid = u.effective_user.id
    if uid != ADMIN_ID:
        return
    kb = [
        [InlineKeyboardButton("Add Stock (Server 1)", callback_data="adm_s1"), InlineKeyboardButton("Add Stock (Server 2)", callback_data="adm_s2")],
        [InlineKeyboardButton("➕ Add Server 3 Service", callback_data="adm_s3_add"), InlineKeyboardButton("🗑️ Delete Server 3", callback_data="adm_s3_del")],
        [InlineKeyboardButton("Create Redeem Code", callback_data="adm_voucher"), InlineKeyboardButton("Add Balance", callback_data="adm_bal")],
        [InlineKeyboardButton("Broadcast Message", callback_data="adm_bc"), InlineKeyboardButton("View Users", callback_data="adm_users")],
        [InlineKeyboardButton("Change UPI QR", callback_data="adm_qr"), InlineKeyboardButton("Change Binance", callback_data="adm_bqr")]
    ]
    msg = u.callback_query.message if getattr(u, "callback_query", None) else getattr(u, "message", None)
    if getattr(u, "callback_query", None):
        try:
            await msg.edit_text("Professional Admin Dashboard: 🛠️", reply_markup=InlineKeyboardMarkup(kb))
            return
        except:
            pass
    if msg:
        await msg.reply_text("Professional Admin Dashboard: 🛠️", reply_markup=InlineKeyboardMarkup(kb))

async def admin_callbacks(u: Update, c: ContextTypes.DEFAULT_TYPE):
    q = u.callback_query
    d = q.data
    if q.from_user.id != ADMIN_ID:
        return
    if d in ["adm_s1", "adm_s2"]:
        srv = "server1" if d == "adm_s1" else "server2"
        admin_states[ADMIN_ID] = {"state": "waiting_for_country", "server": srv}
        await q.message.edit_text(f"Send Country Name with Flag for {srv.upper()} (e.g., India 🇮🇳):")
    elif d == "adm_s3_add":
        admin_states[ADMIN_ID] = {"state": "s3_cntry"}
        await q.message.edit_text("Enter Country Name for Server 3 (e.g., Tajikistan 🇹🇯):")
    elif d == "adm_s3_del":
        cur.execute("SELECT id, country, service_name, price FROM server3_services")
        rows = cur.fetchall()
        if not rows:
            await q.message.edit_text("No Server 3 services added yet!", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Back", callback_data="adm_back")]]))
            return
        btns = [[InlineKeyboardButton(f"❌ Delete {r[1]} - {r[2]} (₹{r[3]})", callback_data=f"ds3_{r[0]}")] for r in rows]
        btns.append([InlineKeyboardButton("Back", callback_data="adm_back")])
        await q.message.edit_text("Select service to delete from Server 3:", reply_markup=InlineKeyboardMarkup(btns))
    elif d.startswith("ds3_"):
        cur.execute("DELETE FROM server3_services WHERE id = ?", (int(d.replace("ds3_", "")),))
        db.commit()
        await q.answer("Service deleted successfully!", show_alert=True)
        cur.execute("SELECT id, country, service_name, price FROM server3_services")
        rows = cur.fetchall()
        btns = [[InlineKeyboardButton(f"❌ Delete {r[1]} - {r[2]} (₹{r[3]})", callback_data=f"ds3_{r[0]}")] for r in rows]
        btns.append([InlineKeyboardButton("Back", callback_data="adm_back")])
        await q.message.edit_text("Select service to delete from Server 3:", reply_markup=InlineKeyboardMarkup(btns))
    elif d == "adm_back":
        await admin_panel_command(u, c)
    elif d == "adm_voucher":
        admin_states[ADMIN_ID] = {"state": "waiting_for_redeem_amount"}
        await q.message.edit_text("Enter the balance amount for this redeem voucher code: 💵")
    elif d == "adm_bc":
        admin_states[ADMIN_ID] = {"state": "waiting_for_broadcast"}
        await q.message.edit_text("Send the message you want to broadcast to all users: ✍️")
    elif d == "adm_qr":
        admin_states[ADMIN_ID] = {"state": "waiting_for_qr_photo"}
        await q.message.edit_text("Send the new UPI QR photo:")
    elif d == "adm_bqr":
        admin_states[ADMIN_ID] = {"state": "waiting_for_binance_qr_photo"}
        await q.message.edit_text("Send the new Binance QR photo:")
    elif d == "adm_bal":
        admin_states[ADMIN_ID] = {"state": "waiting_for_addbalance"}
        await q.message.edit_text("Send: user_id amount 💸")
    elif d == "adm_users":
        cur.execute("SELECT user_id, balance FROM users")
        rows = cur.fetchall()
        await q.message.edit_text(f"Total Users: {len(rows)} 👥\n" + "\n".join([f"ID: {r[0]} | ₹{r[1]}" for r in rows[:20]]), reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Back", callback_data="main_menu")]]))

async def handle_texts(u: Update, c: ContextTypes.DEFAULT_TYPE):
    if not u.message or not u.message.from_user:
        return
    uid, txt = u.message.from_user.id, u.message.text.strip() if u.message.text else ""
    if uid == ADMIN_ID and uid in admin_states:
        st = admin_states[uid].get("state")
        if st == "s3_cntry":
            admin_states[uid].update({"c": txt, "state": "s3_app"})
            await u.message.reply_text("Enter Application Display Name (e.g., WhatsApp, Telegram):")
        elif st == "s3_app":
            admin_states[uid].update({"app": txt, "state": "s3_code"})
            await u.message.reply_text("Enter API Service Code (e.g., 'wa', 'tg'):")
        elif st == "s3_code":
            admin_states[uid].update({"code": txt.lower(), "state": "s3_rng"})
            await u.message.reply_text("Enter Range Pattern (e.g., 99298XXX):")
        elif st == "s3_rng":
            admin_states[uid].update({"rng": txt, "state": "s3_pr"})
            await u.message.reply_text("Enter Selling Price in ₹:")
        elif st == "s3_pr":
            try:
                p = float(txt)
                d = admin_states[uid]
                cur.execute("INSERT INTO server3_services (country, service_code, service_name, range_pattern, price) VALUES (?, ?, ?, ?, ?)", (d["c"], d["code"], d["app"], d["rng"], p))
                db.commit()
                admin_states.pop(uid, None)
                await u.message.reply_text(f"✅ Server 3 Service Added!\n\nCountry: {d['c']}\nApp: {d['app']}\nCode: {d['code']}\nRange: {d['rng']}\nPrice: ₹{p}")
            except:
                await u.message.reply_text("Enter a valid numeric price. ⚠️")
        elif st == "waiting_for_country":
            admin_states[uid].update({"country": txt, "state": "waiting_for_price"})
            await u.message.reply_text("Enter the Price per account: 🏷️")
        elif st == "waiting_for_price":
            try:
                admin_states[uid].update({"price": float(txt), "state": "waiting_for_password"})
                await u.message.reply_text("Enter 2FA Password (or type None): 🔑")
            except:
                await u.message.reply_text("Enter a valid number. ⚠️")
        elif st == "waiting_for_password":
            admin_states[uid].update({"password": txt, "state": "waiting_for_session_files"})
            await u.message.reply_text("Now upload your Session File(s) (.session) directly as documents:")
        elif st == "waiting_for_broadcast":
            cur.execute("SELECT user_id FROM users")
            all_u = cur.fetchall()
            admin_states.pop(uid, None)
            sc = 0
            for usr in all_u:
                try:
                    await c.bot.send_message(usr[0], txt)
                    sc += 1
                    await asyncio.sleep(0.1)
                except:
                    pass
            await u.message.reply_text(f"Broadcast Completed! Sent to {sc} users.")
        elif st == "waiting_for_addbalance":
            p = txt.split()
            if len(p) == 2:
                await users_db.set_bal(int(p[0]), float(p[1]))
                admin_states.pop(uid, None)
                await u.message.reply_text(f"Added ₹{p[1]} to user {p[0]}. 💸")
                try:
                    await c.bot.send_message(int(p[0]), f"Admin added ₹{p[1]} to your balance! 💰")
                except:
                    pass
        elif st == "waiting_for_redeem_amount":
            try:
                amt = float(txt)
                code = ''.join(random.choices(string.ascii_uppercase + string.digits, k=10))
                cur.execute("INSERT INTO redeem_codes (code, amount, used) VALUES (?, ?, 0)", (code, amt))
                db.commit()
                admin_states.pop(uid, None)
                await u.message.reply_text(f"Redeem Code Created Successfully! ✨\n\nCode: `{code}`\nValue: ₹{amt}", parse_mode="Markdown")
            except:
                await u.message.reply_text("Please enter a valid amount. ⚠️")

    if uid in user_states:
        act = user_states[uid].get("action")
        if act == "redeem":
            code = txt.upper()
            cur.execute("SELECT amount, used FROM redeem_codes WHERE code = ?", (code,))
            r = cur.fetchone()
            if not r or r[1] == 1:
                await u.message.reply_text("Invalid or Used Code! 🚫")
                return
            cur.execute("UPDATE redeem_codes SET used = 1 WHERE code = ?", (code,))
            db.commit()
            await users_db.set_bal(uid, r[0])
            user_states.pop(uid, None)
            await u.message.reply_text(f"Successfully Redeemed! Added ₹{r[0]} to balance.", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("◾ Menu", callback_data="main_menu")]]))
        elif act == "deposit" and user_states[uid].get("step") == "waiting_amount":
            try:
                amt = float(txt)
                m = user_states[uid]["method"]
                user_states[uid].update({"amount": amt, "step": "waiting_proof"})
                key = "qr_url" if m == "upi" else "binance_qr"
                cur.execute("SELECT value FROM settings WHERE key = ?", (key,))
                qr_pic = cur.fetchone()[0]
                await u.message.reply_photo(photo=qr_pic, caption=f"Pay ₹{amt} via {m.upper()}\nNow send payment screenshot: 📸")
            except:
                await u.message.reply_text("Enter a valid amount. ⚠️")

async def handle_admin_doc(u: Update, c: ContextTypes.DEFAULT_TYPE):
    uid = u.effective_user.id
    if uid == ADMIN_ID and uid in admin_states and admin_states[uid].get("state") == "waiting_for_session_files":
        data = admin_states[uid]
        doc = u.message.document
        f = await doc.get_file()
        os.makedirs("sessions_store", exist_ok=True)
        fn = doc.file_name or f"session_{random.randint(1000, 9999)}.session"
        fp = os.path.join("sessions_store", fn)
        await f.download_to_drive(fp)
        ph = "+Unknown"
        try:
            tc = TelegramClient(fp.replace(".session", ""), API_ID, API_HASH)
            await tc.connect()
            me = await tc.get_me()
            if me and me.phone:
                ph = "+" + str(me.phone)
            await tc.disconnect()
        except:
            pass
        cur.execute("INSERT INTO sessions (server, phone, country, price, password, session, status) VALUES (?, ?, ?, ?, ?, ?, ?)", (data["server"], ph, data["country"], data["price"], data["password"], fp, "available"))
        db.commit()
        await u.message.reply_text(f"Session File Added!\n\nServer: {data['server'].capitalize()}\nCountry: {data['country']}\nNumber: {ph}")

async def handle_photos(u: Update, c: ContextTypes.DEFAULT_TYPE):
    uid = u.effective_user.id
    if uid == ADMIN_ID and uid in admin_states:
        st = admin_states[uid].get("state")
        if st in ["waiting_for_qr_photo", "waiting_for_binance_qr_photo"]:
            k = "qr_url" if st == "waiting_for_qr_photo" else "binance_qr"
            cur.execute("UPDATE settings SET value = ? WHERE key = ?", (u.message.photo[-1].file_id, k))
            db.commit()
            admin_states.pop(uid, None)
            await u.message.reply_text("QR Updated Successfully! 🖼️")
            return
    if uid in user_states and user_states[uid].get("step") == "waiting_proof":
        d = user_states[uid]
        pid = u.message.photo[-1].file_id
        cur.execute("INSERT INTO deposits (user_id, amount, method, proof, status) VALUES (?, ?, ?, ?, 'pending')", (uid, d["amount"], d["method"], pid))
        db.commit()
        dep_id = cur.lastrowid
        user_states.pop(uid, None)
        await u.message.reply_text("Deposit verification pending with admin. ⏳")
        kb = [[InlineKeyboardButton("Approve", callback_data=f"dep_app_{dep_id}_{uid}_{d['amount']}"), InlineKeyboardButton("Reject", callback_data=f"dep_rej_{dep_id}_{uid}")]]
        await c.bot.send_photo(ADMIN_ID, photo=pid, caption=f"New Deposit Request ({d['method'].upper()}) 💳\nUser: {uid}\nAmount: {d['amount']}", reply_markup=InlineKeyboardMarkup(kb))

async def deposit_approval_cb(u: Update, c: ContextTypes.DEFAULT_TYPE):
    q = u.callback_query
    await q.answer()
    p = q.data.split("_")
    if p[1] == "app":
        amt = float(p[4])
        cur.execute("UPDATE deposits SET status = 'approved' WHERE id = ?", (p[2],))
        db.commit()
        await users_db.set_bal(int(p[3]), amt)
        await q.message.edit_caption(caption="Deposit Approved! 🎉")
        try:
            await c.bot.send_message(int(p[3]), f"Your deposit of ₹{amt} has been approved! 💰")
        except:
            pass
    else:
        cur.execute("UPDATE deposits SET status = 'rejected' WHERE id = ?", (p[2],))
        db.commit()
        await q.message.edit_caption(caption="Deposit Rejected! 🚫")

def main():
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(CommandHandler("admin", admin_panel_command))
    app.add_handler(CallbackQueryHandler(lambda u, c: users_db.verify(u.callback_query.from_user.id) or show_main_menu(u, True), pattern="^verify_join$"))
    app.add_handler(CallbackQueryHandler(lambda u, c: show_main_menu(u, True), pattern="^main_menu$"))
    app.add_handler(CallbackQueryHandler(my_profile, pattern="^my_prof$"))
    app.add_handler(CallbackQueryHandler(account_info, pattern="^my_acc$"))
    app.add_handler(CallbackQueryHandler(deposit_menu, pattern="^deposit$"))
    app.add_handler(CallbackQueryHandler(select_deposit_method, pattern="^dep_(upi|binance)$"))
    app.add_handler(CallbackQueryHandler(user_redeem_menu, pattern="^redeem$"))
    app.add_handler(CallbackQueryHandler(buy_accounts_menu, pattern="^buy_acc$"))
    app.add_handler(CallbackQueryHandler(select_server_countries, pattern="^srv_|^server_select_"))
    app.add_handler(CallbackQueryHandler(buy_from_country, pattern="^buycnt_"))
    app.add_handler(CallbackQueryHandler(confirm_purchase, pattern="^confbuy_"))
    app.add_handler(CallbackQueryHandler(get_otp_callback, pattern="^gotp_"))
    app.add_handler(CallbackQueryHandler(handle_s3_flow, pattern="^buys3_|^confs3_"))
    app.add_handler(CallbackQueryHandler(s3_otp_action, pattern="^s3otp_|^s3cnl_"))
    app.add_handler(CallbackQueryHandler(deposit_approval_cb, pattern="^dep_(app|rej)_"))
    app.add_handler(CallbackQueryHandler(admin_callbacks, pattern="^adm_|^ds3_"))
    app.add_handler(MessageHandler(filters.Document.ALL, handle_admin_doc))
    app.add_handler(MessageHandler(filters.PHOTO, handle_photos))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_texts))
    print("Bot is successfully running...")
    app.run_polling()

if __name__ == "__main__":
    main()
