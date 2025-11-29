import sqlite3
from telegram import Update, ReplyKeyboardMarkup, ReplyKeyboardRemove, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, ContextTypes, filters, CallbackContext
from telethon import TelegramClient
from datetime import datetime, timedelta
import logging
import os
import re
import pytz
from apscheduler.schedulers.asyncio import AsyncIOScheduler
import json

# Вставьте свои значения api_id, api_hash и токен бота
api_id = 24033648
api_hash = 'f8c14a885e90e052b7b0a0c7a8e52492'
bot_token = '7337912720:AAGVy-9gY9CqefCmgO4QavDzaRYNsAkhIR0'
channel_username = 'bdufstecru'

# Создаем клиент Telethon
client = TelegramClient('session_name', api_id, api_hash)

# Подключение к базе данных SQLite
def connect_db():
    conn = sqlite3.connect("user_data.db")
    return conn

# Создание таблиц для хранения настроек пользователей и проектов
def create_tables():
    conn = connect_db()
    cursor = conn.cursor()

    # Таблица для хранения настроек пользователя
    cursor.execute('''CREATE TABLE IF NOT EXISTS user_settings (
                        user_id INTEGER PRIMARY KEY,
                        source_nist_gov BOOLEAN,
                        source_cve_mitre_org BOOLEAN,
                        source_cve_circl_lu BOOLEAN,
                        source_access_redhat_com BOOLEAN,
                        notify_new_vulnerabilities BOOLEAN,
                        include_messages_without_cve BOOLEAN
                      )''')

    # Таблица для хранения проектов
    cursor.execute('''CREATE TABLE IF NOT EXISTS projects (
                        project_id INTEGER PRIMARY KEY AUTOINCREMENT,
                        user_id INTEGER,
                        project_name TEXT,
                        technologies TEXT,
                        FOREIGN KEY(user_id) REFERENCES user_settings(user_id)
                      )''')

    conn.commit()
    conn.close()

# Загрузка настроек пользователя
def load_user_settings(user_id):
    conn = connect_db()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM user_settings WHERE user_id = ?", (user_id,))
    result = cursor.fetchone()

    if result:
        settings = {
            "source_nist_gov": result[1],
            "source_cve_mitre_org": result[2],
            "source_cve_circl_lu": result[3],
            "source_access_redhat_com": result[4],
            "notify_new_vulnerabilities": result[5],
            "include_messages_without_cve": result[6]
        }
    else:
        # Создаем запись по умолчанию, если настройки не существуют
        settings = {
            "source_nist_gov": True,
            "source_cve_mitre_org": True,
            "source_cve_circl_lu": True,
            "source_access_redhat_com": True,
            "notify_new_vulnerabilities": True,
            "include_messages_without_cve": False
        }
        save_user_settings(user_id, settings)

    conn.close()
    return settings

# Обработчик команды /settings
async def settings(update: Update, context: ContextTypes.DEFAULT_TYPE):
    welcome_message = "Добро пожаловать в настройки поиска, здесь вы можете:\n1.Включить или выключить каждый из источников дополнительной информации об CVE\n2.Включить или выключить оповещения о новых уязвимостях в ваших проектах\n3. Включит поиск сообщений об уязвимостях без CVE"
    await update.message.reply_text(welcome_message)
    await show_settings_menu(update)

# Функция для отображения меню настроек
async def show_settings_menu(update: Update):
    user_id = update.message.from_user.id
    user_settings = load_user_settings(user_id)
    reply_markup = ReplyKeyboardMarkup(
        [['Источник nist.gov -' + (' ВКЛ' if user_settings["source_nist_gov"] else ' ВЫКЛ'), 
          'Источник cve.mitre.org -' + (' ВКЛ' if user_settings["source_cve_mitre_org"] else ' ВЫКЛ'), 
          'Источник cve.circl.lu -' + (' ВКЛ' if user_settings["source_cve_circl_lu"] else ' ВЫКЛ'), 
          'Источник access.redhat.com -' + (' ВКЛ' if user_settings["source_access_redhat_com"] else ' ВЫКЛ'), ],
         ['Оповещения об уязвимостях проектов -' + (' ВКЛ' if user_settings["notify_new_vulnerabilities"] else ' ВЫКЛ'), 
          'Искать сообщения без CVE -' + (' ВКЛ' if user_settings["include_messages_without_cve"] else ' ВЫКЛ')]], one_time_keyboard=True
    )
    await update.message.reply_text("Выберите действие:", reply_markup=reply_markup) 

# Сохранение настроек пользователя
def save_user_settings(user_id, settings):
    conn = connect_db()
    cursor = conn.cursor()

    cursor.execute('''INSERT OR REPLACE INTO user_settings 
                      (user_id, source_nist_gov, source_cve_mitre_org, source_cve_circl_lu, source_access_redhat_com, notify_new_vulnerabilities, include_messages_without_cve)
                      VALUES (?, ?, ?, ?, ?, ?, ?)''', 
                   (user_id, 
                    settings["source_nist_gov"], 
                    settings["source_cve_mitre_org"], 
                    settings["source_cve_circl_lu"], 
                    settings["source_access_redhat_com"], 
                    settings["notify_new_vulnerabilities"], 
                    settings["include_messages_without_cve"]))

    conn.commit()
    conn.close()

# Сохранение нового проекта
def save_project(user_id, project_name, technologies):
    conn = connect_db()
    cursor = conn.cursor()

    cursor.execute('''INSERT INTO projects (user_id, project_name, technologies)
                      VALUES (?, ?, ?)''', (user_id, project_name, ','.join(technologies)))

    conn.commit()
    conn.close()

# Загрузка проектов пользователя
def load_projects(user_id):
    conn = connect_db()
    cursor = conn.cursor()

    cursor.execute("SELECT project_name, technologies FROM projects WHERE user_id = ?", (user_id,))
    projects = cursor.fetchall()

    conn.close()
    return projects

# Функция для получения сообщений за последние N дней
async def fetch_messages_by_date(days):
    await client.start()
    channel = await client.get_entity(channel_username)
    messages = []
    end_date = datetime.now()
    start_date = end_date - timedelta(days=days)

    async for message in client.iter_messages(channel, offset_date=end_date):
        message_date_naive = message.date.replace(tzinfo=None)
        start_date_naive = start_date.replace(tzinfo=None)
        if message_date_naive < start_date_naive:
            break
        messages.append(message)

    return messages

# Функция для поиска уязвимостей в текстовых файлах в папке admin_data
def search_vulnerabilities_in_files(admin_data_path, technologies, user_settings):
    try:
        vulnerability_files = [f for f in os.listdir(admin_data_path) if f.endswith('.txt')]
        vulnerabilities = []

        for file_name in vulnerability_files:
            file_path = os.path.join(admin_data_path, file_name)
            with open(file_path, 'r', encoding='utf-8') as file:
                content = file.read()
                if any(tech.lower() in content.lower().split('\n')[0] for tech in technologies):
                    content_with_links = add_nvd_links(content, user_settings)
                    if content_with_links:
                        vulnerabilities.append(content_with_links)
        return vulnerabilities
    except FileNotFoundError:
        return []

# Функция для фильтрации сообщений по технологиям
def filter_messages_by_technologies(messages, technologies, user_settings):
    filtered_messages = []
    for msg in messages:
        if any(tech.lower() in msg.text.lower().split('\n')[0] for tech in technologies):
            msg_text_with_links = add_nvd_links(msg.text, user_settings)
            if msg_text_with_links:  # Если сообщение не пустое после применения настроек
                modified_msg = msg
                modified_msg.text = msg_text_with_links
                filtered_messages.append(modified_msg)
    return filtered_messages

# Функция для добавления ссылок на NVD с учетом пользовательских настроек
def add_nvd_links(text, user_settings):
    cve_pattern = r'CVE-\d{4}-\d{4,7}'
    cve_matches = re.findall(cve_pattern, text)
    cve_matches = list(set(cve_matches))

    if not cve_matches or user_settings["include_messages_without_cve"]:
        return None

    links_text = "\n\nСсылки для найденных CVE:\n"
    if cve_matches:
        if user_settings["source_nist_gov"]:
            links_text += "\nСсылки на NIST !ЗАРУБЕЖНЫЙ ИСТОЧНИК!:\n"
            for cve in cve_matches:
                links_text += f"{cve}: https://nvd.nist.gov/vuln/detail/{cve}\n"

        if user_settings["source_cve_mitre_org"]:
            links_text += "\nСсылки на cve.mitre.org !ЗАРУБЕЖНЫЙ ИСТОЧНИК!:\n"
            for cve in cve_matches:
                links_text += f"{cve}: https://www.cve.org/CVERecord?id={cve}\n"

        if user_settings["source_cve_circl_lu"]:
            links_text += "\nСсылки на cve.circl.lu !ЗАРУБЕЖНЫЙ ИСТОЧНИК!:\n"
            for cve in cve_matches:
                links_text += f"{cve}: https://cve.circl.lu/cve/{cve}\n"

        if user_settings["source_access_redhat_com"]:
            links_text += "\nСсылки на access.redhat.com !ЗАРУБЕЖНЫЙ ИСТОЧНИК!:\n"
            for cve in cve_matches:
                links_text += f"{cve}: https://access.redhat.com/security/cve/{cve}\n"

    text += links_text
    return text

# Функция для отображения меню проекта
async def show_project_menu(update: Update, project_name):
    reply_markup = ReplyKeyboardMarkup(
        [['Переименовать проект', 'Изменить список технологий', 'Вывести список уязвимостей', 'Удалить проект'],
         ['Создать новый проект', 'Выбрать существующий проект']], one_time_keyboard=True
    )
    await update.message.reply_text(f"Выберите действие с проектом:", reply_markup=reply_markup)

# Обработчик команды /admin
async def admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    welcome_message = "Здравствуйте, если вы обладаете правами администратора вы можете перейти в бота: (тут просто заглушка, сюда вам необходимо вписать имя своего телеграмм бота, для администрирования проекта).\n В нём вы сможете ознакомиться с функционалом администратора и воспользоваться им"
    await update.message.reply_text(welcome_message)
    await update.message.reply_text("Команда /start, для поиска уязвимостей в ваших проектах")

# Обработчик команды /start
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    welcome_message = "Здравствуйте, данный бот был реализован в рамках хакатона ГОРОД IT, кейс компании 'ИнфоТеКС'."
    await update.message.reply_text(welcome_message)
    await show_main_menu(update)

# Обработчик команды /help
async def help(update: Update, context: ContextTypes.DEFAULT_TYPE):
    welcome_message = "Здравствуйте, данный бот был реализован в рамках хакатона ГОРОД IT, кейс компании 'ИнфоТеКС'.\n Основным функционалом данного бота является поиск уязвимостей в ваших проектах, по списку используемых технологий. \nВся информация получена из открытых источников\n@bdufstecru 'Новости БДУ ФСТЭК России' - Основной источник информации об уязвимостях для жителей РФ "
    await update.message.reply_text(welcome_message)
    await show_help_menu(update)

# Функция для отображения меню команд
async def show_help_menu(update: Update):
    reply_markup = ReplyKeyboardMarkup([['/start', '/settings', '/admin']], one_time_keyboard=True)
    await update.message.reply_text("Выберите действие:", reply_markup=reply_markup)

# Функция для отображения главного меню
async def show_main_menu(update: Update):
    reply_markup = ReplyKeyboardMarkup([['Создать новый проект', 'Выбрать существующий проект']], one_time_keyboard=True)
    await update.message.reply_text("Выберите действие:", reply_markup=reply_markup)

# Создание нового проекта
async def create_project(update: Update, context: CallbackContext):
    context.user_data['creating_project'] = True
    await update.message.reply_text("Введите название проекта:")

# Добавление технологий в новый проект
async def add_technologies(update: Update, context: CallbackContext):
    if context.user_data.get('creating_project'):
        context.user_data['new_project_name'] = update.message.text
        await update.message.reply_text("Введите технологии через запятую, используемые в проекте:")
        context.user_data['creating_project'] = False
        context.user_data['adding_technologies'] = True
        return

    if context.user_data.get('adding_technologies'):
        technologies = [tech.strip() for tech in update.message.text.split(',')]
        project_name = context.user_data['new_project_name']
        user_id = update.effective_user.id
        save_project(user_id, project_name, technologies)
        await update.message.reply_text(f"Проект '{project_name}' создан с технологиями: {', '.join(technologies)}.")
        context.user_data['adding_technologies'] = False

# Просмотр всех проектов пользователя
async def view_projects(update: Update, context: CallbackContext):
    user_id = update.effective_user.id
    projects = load_projects(user_id)
    if projects:
        projects_list = "\n".join([f"{p[0]}: {p[1]}" for p in projects])
        await update.message.reply_text(f"Ваши проекты:\n{projects_list}")
    else:
        await update.message.reply_text("У вас пока нет проектов.")

# Сохранение сообщений в текстовом файле
def save_all_messages_to_file(messages, vulnerabilities, filename):
    with open(filename, 'w', encoding='utf-8') as f:
        if vulnerabilities:
            for vuln in vulnerabilities:
                f.write(f"{vuln}\n")
                f.write("\n" + "-" * 200 + "\n")
        if messages:
            for msg in messages:
                f.write(f"{msg.date.strftime('%Y-%m-%d %H:%M:%S')} - {msg.text}\n")
                f.write("\n" + "-" * 200 + "\n")

# Сохранение сообщений в текстовом файле
def save_messages_to_file(messages, filename):
    with open(filename, 'w', encoding='utf-8') as f:
        for msg in messages:
            f.write(f"{msg.date.strftime('%Y-%m-%d %H:%M:%S')} - {msg.text}\n")
            f.write("\n" + "-" * 200 + "\n")

# Функция для проверки новых уязвимостей
async def check_new_vulnerabilities():
    if user_settings["notify_new_vulnerabilities"]:
        print("Проверка новых уязвимостей...")

        # Получаем всех пользователей
        user_folders = [f for f in os.listdir("user_data") if os.path.isdir(os.path.join("user_data", f))]

        for user_id in user_folders:
            # Загружаем настройки пользователя
            user_settings = load_user_settings(user_id)
            
            # Проверяем, включены ли уведомления для данного пользователя
            if not user_settings.get("notify_new_vulnerabilities", False):
                continue

            # Получаем все проекты пользователя
            user_folder = os.path.join("user_data", user_id)
            projects = [f.replace('.txt', '') for f in os.listdir(user_folder) if f.endswith('.txt')]

            # Переменная для хранения сообщений об уязвимостях
            vulnerabilities_found = False
            messages_for_user = []

            for project_name in projects:
                # Загружаем технологии проекта
                with open(os.path.join(user_folder, f"{project_name}.txt"), 'r', encoding='utf-8') as f:
                    technologies = f.read().split(',')

                # Получаем сообщения за последние 24 часа (1 день)
                messages = await fetch_messages_by_date(1)

                # Фильтруем сообщения по технологиям
                filtered_messages = filter_messages_by_technologies(messages, technologies, user_settings)

                if filtered_messages:
                    vulnerabilities_found = True
                    # Сохраняем сообщения в файл
                    save_messages_to_file(filtered_messages, f"{user_folder}/{project_name}_vulnerabilities.txt")

                    # Формируем сообщение для пользователя
                    messages_for_user.append(f"Проект '{project_name}': найдено {len(filtered_messages)} новых уязвимостей.")
                    
                    # Отправляем файл пользователю
                    with open(f"{user_folder}/{project_name}_vulnerabilities.txt", 'rb') as file:
                        await app.bot.send_document(chat_id=user_id, document=file)
                    
                    # Удаляем временный файл
                    os.remove(f"{user_folder}/{project_name}_vulnerabilities.txt")

            # Отправляем пользователю сообщение об обнаруженных уязвимостях
            if vulnerabilities_found:
                await app.bot.send_message(chat_id=user_id, text="Обнаружены новые уязвимости в ваших проектах:\n" + "\n".join(messages_for_user))
            else:
                print(f"Для пользователя {user_id} новые уязвимости не обнаружены.")

# Обработчик текста после команды /start
async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.message.from_user.id
    user_folder = f"user_data/{user_id}"
    admin_data_path = f"admin_data/"
    os.makedirs(user_folder, exist_ok=True)
    user_input = update.message.text
    user_settings = load_user_settings(user_id)

    # Проверка на создание нового проекта
    if context.user_data.get('creating_project'):
        context.user_data['new_project_name'] = user_input
        await update.message.reply_text("Введите технологии через запятую, используемые в проекте:")
        context.user_data['creating_project'] = False
        context.user_data['adding_technologies'] = True
        return

    # Проверка на добавление технологий в новый проект
    if context.user_data.get('adding_technologies'):
        technologies = [tech.strip() for tech in user_input.split(',')]
        project_name = context.user_data['new_project_name']
        filename = os.path.join(user_folder, f"{project_name}.txt")
        with open(filename, 'w', encoding='utf-8') as f:
            f.write(','.join(technologies))
        await update.message.reply_text(f"Проект '{project_name}' создан с технологиями: {', '.join(technologies)}.")
        context.user_data['adding_technologies'] = False
        await show_main_menu(update)
        return

    # Проверка на выбор существующего проекта
    if user_input in [f.replace('.txt', '') for f in os.listdir(user_folder) if f.endswith('.txt')]:
        context.user_data['selected_project'] = user_input
        project_name = user_input
        filename = os.path.join(user_folder, f"{project_name}.txt")
        with open(filename, 'r', encoding='utf-8') as f:
            technologies = f.read()
        await update.message.reply_text(f"Вы выбрали проект '{project_name}'.\nИспользуемые технологии: {technologies}.")
        await show_project_menu(update, project_name)
        return

    project_name = context.user_data.get('selected_project')
    if project_name:
        # Инициализация переменной technologies из файла проекта
        filename = os.path.join(user_folder, f"{project_name}.txt")
        with open(filename, 'r', encoding='utf-8') as f:
            technologies = f.read().split(',')

        # Проверка на переименование проекта
        if context.user_data.get('renaming_project'):
            new_name = user_input
            os.rename(os.path.join(user_folder, f"{project_name}.txt"), os.path.join(user_folder, f"{new_name}.txt"))
            context.user_data['selected_project'] = new_name
            context.user_data['renaming_project'] = False
            await update.message.reply_text(f"Проект переименован в '{new_name}'.")
            await show_project_menu(update, new_name)
            return

        # Проверка на редактирование списка технологий
        if context.user_data.get('editing_technologies'):
            technologies = [tech.strip() for tech in user_input.split(',')]
            with open(filename, 'w', encoding='utf-8') as f:
                f.write(','.join(technologies))
            context.user_data['editing_technologies'] = False
            await update.message.reply_text(f"Технологии для проекта '{project_name}' обновлены: {', '.join(technologies)}.")
            await show_project_menu(update, project_name)
            return

        # Проверка на получение списка уязвимостей
        if context.user_data.get('getting_vulnerabilities'):
            try:
                days = int(user_input)
                if days > 600:
                    days = 600
                    await update.message.reply_text("За такой большой период невозможно предоставить данные.\nБудут предоставлены данные за 600 дней.")
                
                # Получаем сообщения из канала
                messages = await fetch_messages_by_date(days)
                
                # Получаем уязвимости из текстовых файлов
                vulnerabilities_from_files = search_vulnerabilities_in_files(admin_data_path, technologies, user_settings)
                user_settings = load_user_settings(user_id)
                filtered_messages = filter_messages_by_technologies(messages, technologies, user_settings)

                # Проверяем были ли получены сообщения об уязвимостях
                if filtered_messages or vulnerabilities_from_files:
                    await update.message.reply_text(f"Найдено {len(filtered_messages) + len(vulnerabilities_from_files)} уязвимостей за последние {days} дней.")
                    save_all_messages_to_file(filtered_messages, vulnerabilities_from_files, f"{project_name}_vulnerabilities.txt")
                    await context.bot.send_document(chat_id=update.effective_chat.id, document=open(f"{project_name}_vulnerabilities.txt", 'rb'))
                    os.remove(f"{project_name}_vulnerabilities.txt")
                else:
                    await update.message.reply_text("Нет сообщений для выбранных технологий.")
                
                context.user_data['getting_vulnerabilities'] = False
            except ValueError:
                await update.message.reply_text("Пожалуйста, введите корректное количество дней.")

        # Другие варианты взаимодействия с проектом
        if user_input == 'Переименовать проект':
            context.user_data['renaming_project'] = True
            await update.message.reply_text("Введите новое название для проекта:")
            return

        if user_input == 'Изменить список технологий':
            context.user_data['editing_technologies'] = True
            await update.message.reply_text("Введите новый список технологий через запятую:")
            return

        if user_input == 'Удалить проект':
            os.remove(os.path.join(user_folder, f"{project_name}.txt"))
            context.user_data['selected_project'] = None
            await update.message.reply_text(f"Проект '{project_name}' удален.")
            await show_main_menu(update)
            return

        if user_input == 'Вывести список уязвимостей':
            context.user_data['getting_vulnerabilities'] = True
            await update.message.reply_text("Введите количество дней для проверки уязвимостей:")
            return

    # Создание нового проекта
    if user_input == 'Создать новый проект':
        context.user_data['creating_project'] = True
        await update.message.reply_text("Введите название проекта:")
        return

    # Выбор существующего проекта
    if user_input == 'Выбрать существующий проект':
        existing_projects = [f.replace('.txt', '') for f in os.listdir(user_folder) if f.endswith('.txt')]
        if existing_projects:
            reply_keyboard = [[f"{existing_project}"] for existing_project in existing_projects]
            reply_markup = ReplyKeyboardMarkup(reply_keyboard, one_time_keyboard=True)
            await update.message.reply_text("Выберите проект:\n" , reply_markup=reply_markup)
        else:
            await update.message.reply_text("У вас нет существующих проектов. Создайте новый проект.")
        return
    
    if 'Источник nist.gov' in user_input:
        user_settings["source_nist_gov"] = not user_settings["source_nist_gov"]
        save_user_settings(user_id, user_settings)
        await show_settings_menu(update)
        return

    if 'Источник cve.mitre.org' in user_input:
        user_settings["source_cve_mitre_org"] = not user_settings["source_cve_mitre_org"]
        save_user_settings(user_id, user_settings)
        await show_settings_menu(update)
        return

    if 'Источник cve.circl.lu' in user_input:
        user_settings["source_cve_circl_lu"] = not user_settings["source_cve_circl_lu"]
        save_user_settings(user_id, user_settings)
        await show_settings_menu(update)
        return

    if 'Источник access.redhat.com' in user_input:
        user_settings["source_access_redhat_com"] = not user_settings["source_access_redhat_com"]
        save_user_settings(user_id, user_settings)
        await show_settings_menu(update)
        return

    if 'Оповещения об уязвимостях проектов' in user_input:
        user_settings["notify_new_vulnerabilities"] = not user_settings["notify_new_vulnerabilities"]
        save_user_settings(user_id, user_settings)
        await show_settings_menu(update)
        return

    if 'Искать сообщения без CVE' in user_input:
        user_settings["include_messages_without_cve"] = not user_settings["include_messages_without_cve"]
        save_user_settings(user_id, user_settings)
        await show_settings_menu(update)
        return

# Инициализация приложения
if __name__ == "__main__":
    app = ApplicationBuilder().token(bot_token).build()

    # Добавление обработчиков команд
    app.add_handler(CommandHandler('start', start))
    app.add_handler(CommandHandler('settings', settings))
    app.add_handler(CommandHandler('help', help))
    app.add_handler(CommandHandler('admin', admin))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    # Инициализация планировщика
    scheduler = AsyncIOScheduler(timezone=pytz.utc)

    # Планируем выполнение задачи проверки новых уязвимостей каждый день в 00:00 по UTC
    scheduler.add_job(check_new_vulnerabilities, 'cron', hour=0, minute=0)
    scheduler.start()

    # Запуск приложения
    app.run_polling()