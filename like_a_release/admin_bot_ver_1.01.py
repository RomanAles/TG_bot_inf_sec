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
import hashlib

# Вставьте свои значения api_id, api_hash и токен бота
api_id = 24033648
api_hash = 'f8c14a885e90e052b7b0a0c7a8e52492'
bot_token = '7337912720:AAGVy-9gY9CqefCmgO4QavDzaRYNsAkhIR0'
channel_username = 'bdufstecru'

# Создаем клиент Telethon
client = TelegramClient('session_name', api_id, api_hash)

# Функция для загрузки настроек пользователя
def load_user_settings(user_id):
    settings_path = f"user_data/{user_id}/settings.json"
    if os.path.exists(settings_path):
        try:
            with open(settings_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except (IOError, json.JSONDecodeError) as e:
            print(f"Ошибка при загрузке настроек: {e}")
    # Создаем файл настроек по умолчанию, если файл не существует
    default_settings = {
        "source nist.gov": True,
        "source cve.mitre.org": True,
        "source cve.circl.lu": True,
        "source access.redhat.com": True,
        "notify_new_vulnerabilities": True,
        "include_messages_without_cve": False
    }
    save_user_settings(user_id, default_settings)
    return default_settings

# Функция для сохранения настроек пользователя
def save_user_settings(user_id, settings):
    settings_path = f"user_data/{user_id}/settings.json"
    os.makedirs(os.path.dirname(settings_path), exist_ok=True)
    try:
        with open(settings_path, 'w', encoding='utf-8') as f:
            json.dump(settings, f, ensure_ascii=False, indent=4)
    except IOError as e:
        print(f"Ошибка при сохранении настроек: {e}")

# Обработчик команды /settings
async def settings(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if context.user_data.get('enter'):
        welcome_message = "Добро пожаловать в настройки поиска, здесь вы можете:\n1.Включить или выключить каждый из источников дополнительной информации об CVE\n2.Включить или выключить оповещения о новых уязвимостях в ваших проектах\n3. Включит поиск сообщений об уязвимостях без CVE"
        await update.message.reply_text(welcome_message)
        await show_settings_menu(update)
    else:
        await update.message.reply_text("Введите команду /start")
        

# Функция для отображения меню настроек
async def show_settings_menu(update: Update):
    user_id = update.message.from_user.id
    user_settings = load_user_settings(user_id)
    reply_markup = ReplyKeyboardMarkup(
        [['Источник nist.gov -' + (' ВКЛ' if user_settings["source nist.gov"] else ' ВЫКЛ'), 
          'Источник cve.mitre.org -' + (' ВКЛ' if user_settings["source cve.mitre.org"] else ' ВЫКЛ'), 
          'Источник cve.circl.lu -' + (' ВКЛ' if user_settings["source cve.circl.lu"] else ' ВЫКЛ'), 
          'Источник access.redhat.com -' + (' ВКЛ' if user_settings["source access.redhat.com"] else ' ВЫКЛ'), ],
         ['Оповещения об уязвимостях проектов -' + (' ВКЛ' if user_settings["notify_new_vulnerabilities"] else ' ВЫКЛ'), 
          'Искать сообщения без CVE -' + (' ВКЛ' if user_settings["include_messages_without_cve"] else ' ВЫКЛ')]], one_time_keyboard=True
    )
    await update.message.reply_text("Выберите действие:", reply_markup=reply_markup)   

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

# Функция для добавления ссылок на NVD с учетом пользовательских настроек
def add_nvd_links(text, user_settings):
    cve_pattern = r'CVE-\d{4}-\d{4,7}'
    cve_matches = re.findall(cve_pattern, text)
    cve_matches = list(set(cve_matches))

    if not cve_matches or user_settings["include_messages_without_cve"]:
        return None

    links_text = "\n\nСсылки для найденных CVE:\n"
    if cve_matches:
        if user_settings["source nist.gov"]:
            links_text += "\nСсылки на NIST !ЗАРУБЕЖНЫЙ ИСТОЧНИК!:\n"
            for cve in cve_matches:
                links_text += f"{cve}: https://nvd.nist.gov/vuln/detail/{cve}\n"

        if user_settings["source cve.mitre.org"]:
            links_text += "\nСсылки на cve.mitre.org !ЗАРУБЕЖНЫЙ ИСТОЧНИК!:\n"
            for cve in cve_matches:
                links_text += f"{cve}: https://www.cve.org/CVERecord?id={cve}\n"

        if user_settings["source cve.circl.lu"]:
            links_text += "\nСсылки на cve.circl.lu !ЗАРУБЕЖНЫЙ ИСТОЧНИК!:\n"
            for cve in cve_matches:
                links_text += f"{cve}: https://cve.circl.lu/cve/{cve}\n"

        if user_settings["source access.redhat.com"]:
            links_text += "\nСсылки на access.redhat.com !ЗАРУБЕЖНЫЙ ИСТОЧНИК!:\n"
            for cve in cve_matches:
                links_text += f"{cve}: https://access.redhat.com/security/cve/{cve}\n"

    text += links_text
    return text

# Сохранение сообщений в текстовом файле
def save_messages_to_file(messages, filename):
    with open(filename, 'w', encoding='utf-8') as f:
        for msg in messages:
            f.write(f"{msg.date.strftime('%Y-%m-%d %H:%M:%S')} - {msg.text}\n")
            f.write("\n" + "-" * 200 + "\n")

# Сохранение сообщений в текстовом файле
def save_all_messages_to_file(messages, vulnerabilities, filename):
    with open(filename, 'w', encoding='utf-8') as f:
        for vuln in vulnerabilities:
            f.write(f"{vuln}\n")
            f.write("\n" + "-" * 200 + "\n")
        for msg in messages:
            f.write(f"{msg.date.strftime('%Y-%m-%d %H:%M:%S')} - {msg.text}\n")
            f.write("\n" + "-" * 200 + "\n")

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

# Функция для отображения главного меню
async def show_main_menu(update: Update):
    reply_markup = ReplyKeyboardMarkup([['Создать новый проект', 'Выбрать существующий проект']], one_time_keyboard=True)
    await update.message.reply_text("Выберите действие:", reply_markup=reply_markup)

# Функция для отображения меню проекта
async def show_project_menu(update: Update, project_name):
    reply_markup = ReplyKeyboardMarkup(
        [['Переименовать проект', 'Изменить список технологий', 'Вывести список уязвимостей', 'Удалить проект'],
         ['Создать новый проект', 'Выбрать существующий проект']], one_time_keyboard=True
    )
    await update.message.reply_text(f"Выберите действие с проектом:", reply_markup=reply_markup)

# Обработчик команды /start
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # Сохраняем состояние ожидания пароля
    context.user_data['awaiting_password'] = True
    welcome_message = "Введите пароль для доступа к боту:"
    await update.message.reply_text(welcome_message)

# Обработчик команды /help
async def help(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if context.user_data.get('enter'):
        welcome_message = "Здравствуйте, данный бот-администратор был реализован в рамках хакатона ГОРОД IT, кейс компании 'ИнфоТеКС'.\n Основным функционалом данного бота является управление проектами и настройками пользователей из основного бота. \nВся информация получена из открытых источников\n@bdufstecru 'Новости БДУ ФСТЭК России' - Основной источник информации об уязвимостях для жителей РФ "
        await update.message.reply_text(welcome_message)
        await show_main_menu(update)
    else:
        await update.message.reply_text("Введите команду /start")

# Обработчик текста после команды /start и ввода пароля
async def handle_project_selection(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.message.from_user.id
    user_folder = f"user_data/{user_id}"
    admin_data_path = f"admin_data/"
    os.makedirs(user_folder, exist_ok=True)
    user_input = update.message.text
    user_settings = load_user_settings(user_id)

    if context.user_data.get('awaiting_vulnerability_name'):
        await handle_vulnerability_info(update, context)
        return
    
    if context.user_data.get('awaiting_vulnerability_info'):
        await handle_vulnerability_info_details(update, context)
        return

    # Проверка пароля
    if context.user_data.get('awaiting_password'):
        correct_password = '3347e4af6cb1435096396ebcac7ccdee8135adb2d1a11fb0fdb120df3e4e7652'  # Замените на ваш секретный пароль (тут sha256) - your_secret_password
        hex_pass = hashlib.sha256(user_input.encode()).hexdigest()
        if hex_pass == correct_password:
            context.user_data['awaiting_password'] = False
            context.user_data['enter'] = True
            await update.message.reply_text("Пароль принят. Выберите действие:")
            await show_admin_menu(update, context)
        else:
            await update.message.reply_text("Неверный пароль. Попробуйте еще раз.")
        return   

    if context.user_data.get('selecting_user'):
        selected_user = user_input.lstrip(' ').split(' ')[0]
        # Проверяем, существует ли пользователь
        user_folders = [f for f in os.listdir("user_data") if os.path.isdir(os.path.join("user_data", f))]
        if selected_user in user_folders:
            context.user_data['admin_user_id'] = selected_user
            context.user_data['selecting_user'] = False
            await update.message.reply_text(f"Вы выбрали пользователя {selected_user}. Теперь вы работаете от его имени.")
            await show_main_menu(update)
        else:
            await update.message.reply_text("Пользователь не найден. Пожалуйста, выберите существующего пользователя.")
        return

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

                # Объединяем уязвимости из сообщений и файлов
                all_vulnerabilities = filtered_messages + vulnerabilities_from_files

                if all_vulnerabilities:
                    await update.message.reply_text(f"Найдено {len(all_vulnerabilities)} уязвимостей за последние {days} дней.")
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
        user_settings["source nist.gov"] = not user_settings["source nist.gov"]
        save_user_settings(user_id, user_settings)
        await show_settings_menu(update)
        return

    if 'Источник cve.mitre.org' in user_input:
        user_settings["source cve.mitre.org"] = not user_settings["source cve.mitre.org"]
        save_user_settings(user_id, user_settings)
        await show_settings_menu(update)
        return

    if 'Источник cve.circl.lu' in user_input:
        user_settings["source cve.circl.lu"] = not user_settings["source cve.circl.lu"]
        save_user_settings(user_id, user_settings)
        await show_settings_menu(update)
        return

    if 'Источник access.redhat.com' in user_input:
        user_settings["source access.redhat.com"] = not user_settings["source access.redhat.com"]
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
    
# Функции для команд, связанных с настройками
async def set_sources(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.message.from_user.id
    user_settings = load_user_settings(user_id)
    source_keyboard = [
        ['nist.gov', 'cve.mitre.org', 'cve.circl.lu', 'access.redhat.com'],
        ['Закрыть настройки']
    ]
    reply_markup = ReplyKeyboardMarkup(source_keyboard, one_time_keyboard=True, resize_keyboard=True)
    await update.message.reply_text("Выберите источник для включения/выключения:", reply_markup=reply_markup)
    context.user_data['source_settings'] = True

async def show_admin_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.user_data.get('enter'):
        await update.message.reply_text("Введите команду /start")
        return
    user_folders = [f for f in os.listdir("user_data") if os.path.isdir(os.path.join("user_data", f))]

    # Словарь для хранения отображения user_id и имени пользователя
    user_id_name_map = {}

    for user_id in user_folders:
        try:
            user_id_int = int(user_id)
            # Получаем информацию о пользователе
            await client.start()  # Убедитесь, что клиент запущен
            user = await client.get_entity(user_id_int)
            user_name = user.first_name
            user_id_name_map[user_id] = user_name
        except Exception as e:
            print(f"Не удалось получить имя пользователя для user_id {user_id}: {e}")
            user_id_name_map[user_id] = f"Не удалось получить имя ({user_id})"

    # Создаем клавиатуру с user_id - username
    reply_keyboard = [[f"{user_id} - {user_name}"] for user_id, user_name in user_id_name_map.items()]
    reply_markup = ReplyKeyboardMarkup(reply_keyboard, one_time_keyboard=True)

    await update.message.reply_text("Выберите пользователя для работы от его имени:", reply_markup=reply_markup)
    context.user_data['selecting_user'] = True

# Обработчик команды /add
async def add_vulnerability(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.message.from_user.id
    if not context.user_data.get('enter'):
        await update.message.reply_text("Введите команду /start")
        return

    # Создаем папку admin_data, если не существует
    admin_data_path = f"admin_data/"
    os.makedirs(admin_data_path, exist_ok=True)

    # Запрашиваем название уязвимости
    await update.message.reply_text("Введите название уязвимости:")
    context.user_data['awaiting_vulnerability_name'] = True
    #context.user_data['selecting_user'] = False
    context.user_data['admin_data_path'] = admin_data_path

async def handle_vulnerability_info(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.user_data.get('awaiting_vulnerability_name'):
        return

    vulnerability_name = update.message.text
    context.user_data['vulnerability_name'] = vulnerability_name
    admin_data_path = context.user_data['admin_data_path']

    await update.message.reply_text("Введите информацию об уязвимости (технологии, описание, CVE):")
    context.user_data['awaiting_vulnerability_name'] = False
    context.user_data['awaiting_vulnerability_info'] = True

async def handle_vulnerability_info_details(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.user_data.get('awaiting_vulnerability_info'):
        return

    vulnerability_info = update.message.text
    vulnerability_name = context.user_data['vulnerability_name']
    admin_data_path = context.user_data['admin_data_path']
    
    file_path = os.path.join(admin_data_path, f"{vulnerability_name}.txt")
    with open(file_path, 'w', encoding='utf-8') as f:
        f.write(vulnerability_info)
    
    await update.message.reply_text("Информация об уязвимости сохранена.")
    context.user_data['awaiting_vulnerability_info'] = False

# Функция для поиска уязвимостей в текстовых файлах в папке admin_data
def search_vulnerabilities_in_files(admin_data_path, technologies, user_settings):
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

# Инициализация приложения
if __name__ == "__main__":
    app = ApplicationBuilder().token(bot_token).build()

    # Добавление обработчиков команд
    app.add_handler(CommandHandler('start', start))
    app.add_handler(CommandHandler('settings', settings))
    app.add_handler(CommandHandler('help', help))
    app.add_handler(CommandHandler('admin', show_admin_menu))
    app.add_handler(CommandHandler("add", add_vulnerability))

    # Добавление обработчиков сообщений
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_project_selection))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_vulnerability_info))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_vulnerability_info_details))

    # Запуск приложения
    app.run_polling()