import os
import subprocess
import requests
import zipfile
import telebot
import tempfile
import dns.resolver
BOT_TOKEN = "8188129646:AAHCXZ6A43mz9PP9qlQnmX_AkDRiuvM5oVQ"
bot = telebot.TeleBot(BOT_TOKEN)

# تحميل الأدوات (subfinder, httpx, waybackurls)
def ensure_tool(tool_name, download_url, exe_relative_path, extract_to="tools"):
    tool_path = os.path.join(extract_to, exe_relative_path)
    if os.path.exists(tool_path):
        return tool_path

    os.makedirs(extract_to, exist_ok=True)
    zip_path = os.path.join(extract_to, f"{tool_name}.zip")

    print(f"بدء تحميل {tool_name}...")
    with requests.get(download_url, stream=True) as r:
        total_size = int(r.headers.get('content-length', 0))
        downloaded = 0
        chunk_size = 8192
        with open(zip_path, "wb") as f:
            for chunk in r.iter_content(chunk_size=chunk_size):
                if chunk:
                    f.write(chunk)
                    downloaded += len(chunk)
                    done_percent = (downloaded / total_size) * 100 if total_size else 0
                    print(f"تحميل {tool_name}... {done_percent:.2f}% ({downloaded} من {total_size} بايت)", end='\r')
    print(f"\nتم الانتهاء من تحميل {tool_name}!")

    with zipfile.ZipFile(zip_path, "r") as zip_ref:
        zip_ref.extractall(extract_to)

    os.remove(zip_path)

    if not os.path.exists(tool_path):
        raise Exception(f"❌ {tool_name} not found after extraction.")

    return tool_path

tools_paths = {
    "subfinder": ensure_tool(
        "subfinder",
        "https://github.com/projectdiscovery/subfinder/releases/download/v2.6.5/subfinder_2.6.5_windows_amd64.zip",
        "subfinder.exe"
    ),
    "httpx": ensure_tool(
        "httpx",
        "https://github.com/projectdiscovery/httpx/releases/download/v1.7.1/httpx_1.7.1_windows_amd64.zip",
        "httpx.exe"
    ),
    "waybackurls": ensure_tool(
        "waybackurls",
        "https://github.com/tomnomnom/waybackurls/releases/download/v0.1.0/waybackurls-windows-amd64-0.1.0.zip",
        "waybackurls.exe"
    ),
    "nmap": "nmap"
}

# إرسال نتائج طويلة كملف بدل رسالة نصية طويلة
def send_long_result(bot, chat_id, text, limit=4000):
    if not text.strip():
        bot.send_message(chat_id, "⚠️ لم يتم العثور على نتائج.")
        return

    if len(text) > limit:
        filename = "output.txt"
        with open(filename, "w", encoding="utf-8") as f:
            f.write(text)
        with open(filename, "rb") as f:
            bot.send_document(chat_id, f)
        os.remove(filename)
    else:
        bot.send_message(chat_id, f"✅ النتائج:\n{text}")

# ----------------- أوامر البوت -----------------

@bot.message_handler(commands=['start'])
def start(message):
    bot.send_message(message.chat.id,
                     "مرحباً 👋، الأوامر المتاحة:\n"
                     "/subdomains - جمع Subdomains\n"
                     "/live - فلترة النطاقات الحية\n"
                     "/services - فحص الخدمات والمنافذ\n"
                     "/vuln - البحث عن ثغرات\n"
                     "/wayback - جلب روابط Wayback\n"
                     "/dns - جلب سجلات DNS\n"
                     "/all - تنفيذ كل الفحوصات دفعة واحدة")

### جمع Subdomains (subfinder + crt.sh)
@bot.message_handler(commands=['subdomains'])
def handle_subdomains(message):
    bot.send_message(message.chat.id, " أرسل اسم الدومين لجمع النطاقات الفرعية:")
    bot.register_next_step_handler(message, run_subdomain_enum)

def run_subdomain_enum(message):
    domain = message.text.strip()
    if not domain:
        bot.send_message(message.chat.id, "⚠️ الدومين غير صالح.")
        return

    bot.send_message(message.chat.id, f"⏳ جارٍ جمع النطاقات الفرعية لـ: {domain}")
    output_dir = os.path.join("recon", domain, "subdomain")
    os.makedirs(output_dir, exist_ok=True)
    subfinder_file = os.path.join(output_dir, "subfinder.txt")
    crtsh_file = os.path.join(output_dir, "crt.txt")
    merged_file = os.path.join(output_dir, "subdomains.txt")

    try:
        #### تشغيل subfinder
        result = subprocess.run(
            [tools_paths['subfinder'], "-d", domain, "-silent", "-o", subfinder_file],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, shell=True
        )
        ### نتائج crt.sh
        crtsh_cmd = f'curl -s "https://crt.sh/?q=%25.{domain}&output=json"'
        crtsh_proc = subprocess.Popen(crtsh_cmd, shell=True, stdout=subprocess.PIPE)
        import json
        crtsh_output = crtsh_proc.communicate()[0]
        if crtsh_output:
            entries = json.loads(crtsh_output)
            names = set()
            for entry in entries:
                if 'name_value' in entry:
                    for n in entry['name_value'].split('\n'):
                        names.add(n.strip())
            with open(crtsh_file, 'w', encoding='utf-8') as f:
                f.write("\n".join(sorted(names)))

        with open(subfinder_file, 'r', encoding='utf-8') as f1, open(crtsh_file, 'r', encoding='utf-8') as f2:
            combined = set(f1.read().splitlines()) | set(f2.read().splitlines())
        with open(merged_file, 'w', encoding='utf-8') as f:
            f.write("\n".join(sorted(combined)))

        # عرض النطاقات الفرعية مباشرة للمستخدم
        combined_list = sorted(combined)
        display_text = "\n".join(combined_list)
        if len(display_text) > 3500:  # لتجنب الرسائل الطويلة جدا
            send_long_result(bot, message.chat.id, display_text)
        else:
            bot.send_message(message.chat.id, f"✅ انتهى جمع النطاقات الفرعية. عدد النطاقات: {len(combined)}\n\n{display_text}")

    except Exception as e:
        bot.send_message(message.chat.id, f"⚠️ حدث خطأ:\n{e}")

### فلترة النطاقات الحية باستخدام httpx
@bot.message_handler(commands=['live'])
def handle_live(message):
    bot.send_message(message.chat.id, "أرسل اسم الدومين لفحص النطاقات الحية:")
    bot.register_next_step_handler(message, run_filter_live)

def run_filter_live(message):
    domain = message.text.strip()
    subdomains_file = os.path.join("recon", domain, "subdomain", "subdomains.txt")
    live_file = os.path.join("recon", domain, "subdomain", "live.txt")

    if not os.path.isfile(subdomains_file):
        bot.send_message(message.chat.id, "⚠️ لم يتم العثور على ملف النطاقات الفرعية. يرجى تشغيل /subdomains أولاً.")
        return

    bot.send_message(message.chat.id, f"⏳ جارٍ فلترة النطاقات الحية لـ: {domain}")

    try:
        result = subprocess.run(
            [tools_paths['httpx'], "-silent", "-l", subdomains_file, "-o", live_file],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, shell=True
        )
        ## عد النطاقات الحية
        count = 0
        live_domains = []
        if os.path.isfile(live_file):
            with open(live_file, 'r', encoding='utf-8') as f:
                live_domains = f.read().splitlines()
                count = len(live_domains)

        display_text = "\n".join(live_domains)
        if len(display_text) > 3500:
            send_long_result(bot, message.chat.id, display_text)
        else:
            bot.send_message(message.chat.id, f"✅ عدد النطاقات الحية: {count}\n\n{display_text}")

    except Exception as e:
        bot.send_message(message.chat.id, f"⚠️ حدث خطأ:\n{e}")

###فحص الخدمات والمنافذ (nmap)
@bot.message_handler(commands=['services'])
def handle_services(message):
    bot.send_message(message.chat.id, "أرسل IP أو دومين لفحص الخدمات والمنافذ:")
    bot.register_next_step_handler(message, run_services)

def run_services(message):
    target = message.text.strip()
    if not target:
        bot.send_message(message.chat.id, "⚠️ الهدف غير صالح.")
        return

    bot.send_message(message.chat.id, f"⏳ جارٍ فحص الخدمات لـ: {target}")

    try:
        result = subprocess.check_output(
            [tools_paths['nmap'], "-sV", target],
            text=True, timeout=120, shell=True
        )
        send_long_result(bot, message.chat.id, result)
    except Exception as e:
        bot.send_message(message.chat.id, f"⚠️ حدث خطأ:\n{e}")

### البحث عن الثغرات (nmap vuln)
@bot.message_handler(commands=['vuln'])
def handle_vuln(message):
    bot.send_message(message.chat.id, "أرسل IP أو دومين لفحص الثغرات:")
    bot.register_next_step_handler(message, run_vuln)

def run_vuln(message):
    target = message.text.strip()
    if not target:
        bot.send_message(message.chat.id, "⚠️ الهدف غير صالح.")
        return

    bot.send_message(message.chat.id, f"⏳ جارٍ فحص الثغرات لـ: {target}")

    try:
        result = subprocess.run(['nmap', '-sV', '-T4', '--script', 'vuln', target], capture_output=True, text=True, timeout=300)
        output = result.stdout.strip()
        send_long_result(bot, message.chat.id, output)
    except Exception as e:
        bot.send_message(message.chat.id, f"⚠️ حدث خطأ:\n{e}")

###جلب روابط Wayback URLs
@bot.message_handler(commands=['wayback'])
def handle_wayback(message):
    bot.send_message(message.chat.id, "أرسل اسم الدومين لجلب روابط Wayback URLs:")
    bot.register_next_step_handler(message, run_wayback)

def run_wayback(message):
    domain = message.text.strip()
    if not domain:
        bot.send_message(message.chat.id, "⚠️ الدومين غير صالح.")
        return

    bot.send_message(message.chat.id, f"⏳ جارٍ جلب روابط Wayback لـ: {domain}")

    try:
        proc = subprocess.run(
            [tools_paths['waybackurls']],
            input=domain,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            shell=True
        )
        if proc.returncode != 0:
            bot.send_message(message.chat.id, f"⚠️ خطأ:\n{proc.stderr.strip()}")
            return

        send_long_result(bot, message.chat.id, proc.stdout)

    except Exception as e:
        bot.send_message(message.chat.id, f"⚠️ حدث خطأ:\n{e}")

### جلب سجلات DNS (A, CNAME, TXT)
@bot.message_handler(commands=['dns'])
def handle_dns(message):
    bot.send_message(message.chat.id, "أرسل اسم الدومين لجلب سجلات DNS:")
    bot.register_next_step_handler(message, run_dns_records)

def run_dns_records(message):
    domain = message.text.strip()
    if not domain:
        bot.send_message(message.chat.id, "⚠️ الدومين غير صالح.")
        return

    bot.send_message(message.chat.id, f"⏳ جارٍ جلب سجلات DNS لـ: {domain}")

    output = []
    try:
        for record_type in ["A", "CNAME", "TXT"]:
            output.append(f"=== {record_type} Record ===")
            try:
                answers = dns.resolver.resolve(domain, record_type)
                for rdata in answers:
                    output.append(str(rdata))
            except dns.resolver.NoAnswer:
                output.append("لا توجد سجلات.")
            except dns.resolver.NXDOMAIN:
                output.append("النطاق غير موجود.")
            except Exception as e:
                output.append(f"خطأ أثناء جلب السجلات: {e}")
            output.append("")

        send_long_result(bot, message.chat.id, "\n".join(output))

    except Exception as e:
        bot.send_message(message.chat.id, f"⚠️ حدث خطأ:\n{e}")

### تنفيذ كل الفحوصات دفعة واحدة
@bot.message_handler(commands=['all'])
def handle_all(message):
    bot.send_message(message.chat.id, " أرسل اسم الدومين لتنفيذ كل الفحوصات:")
    bot.register_next_step_handler(message, run_all)

def run_all(message):
    domain = message.text.strip()
    if not domain:
        bot.send_message(message.chat.id, "⚠️ الدومين غير صالح.")
        return

    try:
        ip = subprocess.check_output(["dig", "+short", domain], text=True).strip().split('\n')[-1]
    except Exception:
        ip = ""

    bot.send_message(message.chat.id, f"⏳ جارٍ تنفيذ كل الفحوصات على: {domain} (IP: {ip if ip else 'غير متوفر'})")

    try:
        run_subdomain_enum(message)
        if ip:
            # لسهولة التنفيذ، نرسل رسالة وهمية مؤقتة لكل دالة لأنها تتطلب رسالة كوسيط (رح اعدلها)
            run_services_message = type('obj', (object,), {'text': ip, 'chat': message.chat})()
            run_services(run_services_message)
            run_vuln(run_services_message)
        run_wayback(message)
        run_dns_records(message)
    except Exception as e:
        bot.send_message(message.chat.id, f"⚠️ حدث خطأ أثناء تنفيذ كل الفحوصات:\n{e}")

# ========== تشغيل البوت ==========
if __name__ == "__main__":
    print("🤖 Bot is running...")
    bot.infinity_polling()
