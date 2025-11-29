from telegram import Update, ReplyKeyboardMarkup, ReplyKeyboardRemove, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, ContextTypes, filters, CallbackContext
from telethon import TelegramClient
from datetime import datetime, timedelta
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
async def settings(update: Update, context: CallbackContext):
    user_id = update.message.from_user.id
    user_settings = load_user_settings(user_id)

    # Создание клавиатуры с настройками
    keyboard = [
        [InlineKeyboardButton("Источник nist.gov", callback_data='toggle_source_nist')],
        [InlineKeyboardButton("Источник cve.mitre.org", callback_data='toggle_source_mitre')],
        [InlineKeyboardButton("Источник cve.circl.lu", callback_data='toggle_source_circl')],
        [InlineKeyboardButton("Источник access.redhat.com", callback_data='toggle_source_redhat')],
        [InlineKeyboardButton("Уведомлять о новых уязвимостях", callback_data='toggle_notify')],
        [InlineKeyboardButton("Включить сообщения без CVE", callback_data='toggle_include_messages')],
        [InlineKeyboardButton("Закрыть настройки", callback_data='close_settings')]
    ]

    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text("Настройки:", reply_markup=reply_markup)

# Обработчик для Inline кнопок в настройках
async def settings_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    user_id = query.from_user.id
    user_settings = load_user_settings(user_id)

    # Логика переключения настроек
    if query.data == 'toggle_source_nist':
        user_settings["source nist.gov"] = not user_settings.get("source nist.gov", True)
    elif query.data == 'toggle_source_mitre':
        user_settings["source cve.mitre.org"] = not user_settings.get("source cve.mitre.org", True)
    elif query.data == 'toggle_source_circl':
        user_settings["source cve.circl.lu"] = not user_settings.get("source cve.circl.lu", True)
    elif query.data == 'toggle_source_redhat':
        user_settings["source access.redhat.com"] = not user_settings.get("source access.redhat.com", True)
    elif query.data == 'toggle_notify':
        user_settings["notify_new_vulnerabilities"] = not user_settings.get("notify_new_vulnerabilities", True)
    elif query.data == 'toggle_include_messages':
        user_settings["include_messages_without_cve"] = not user_settings.get("include_messages_without_cve", False)
    elif query.data == 'close_settings':
        await context.bot.send_message(chat_id=query.message.chat_id, text="Настройки закрыты.")
        await start(update, context)  # Вызов команды /start
        return

    # Сохранение обновленных настроек
    save_user_settings(user_id, user_settings)

    # Обновление сообщения с настройками
    await query.answer()
    await settings(update, context)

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
def add_nvd_links_NIST(text, user_settings):
    cve_pattern = r'CVE-\d{4}-\d{4,7}'
    cve_matches = re.findall(cve_pattern, text)
    cve_matches = list(set(cve_matches))

    if not cve_matches or user_settings["include_messages_without_cve"]:
        return None  # Пропускаем сообщение, если не включены сообщения без CVE

    links_text = "\n\nСсылки для найденных CVE:\n"
    if cve_matches:
        print(user_settings["source nist.gov"])
        if user_settings["source nist.gov"]:
            print(user_settings["source nist.gov"])
            links_text += "\nСсылки на NIST !ЗАРУБЕЖНЫЙ ИСТОЧНИК!:\n"
            for cve in cve_matches:
                links_text += f"{cve}: https://nvd.nist.gov/vuln/detail/{cve}\n"

        print(user_settings["source cve.mitre.org"])
        if user_settings["source cve.mitre.org"]:
            print(user_settings["source cve.mitre.org"])
            links_text += "\nСсылки на cve.mitre.org !ЗАРУБЕЖНЫЙ ИСТОЧНИК!:\n"
            for cve in cve_matches:
                links_text += f"{cve}: https://www.cve.org/CVERecord?id={cve}\n"

        print(user_settings["source cve.circl.lu"])
        if user_settings["source cve.circl.lu"]:
            print(user_settings["source cve.circl.lu"])
            links_text += "\nСсылки на cve.circl.lu !ЗАРУБЕЖНЫЙ ИСТОЧНИК!:\n"
            for cve in cve_matches:
                links_text += f"{cve}: https://cve.circl.lu/cve/{cve}\n"

        print(user_settings["source access.redhat.com"])
        if user_settings["source access.redhat.com"]:
            print(user_settings["source access.redhat.com"])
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

# Функция для фильтрации сообщений по технологиям
def filter_messages_by_technologies(messages, technologies, user_settings):
    filtered_messages = []
    for msg in messages:
        if any(tech.lower() in msg.text.lower().split('\n')[0] for tech in technologies):
            msg_text_with_links = add_nvd_links_NIST(msg.text, user_settings)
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
    await update.message.reply_text(f"Вы выбрали проект '{project_name}'.\nВыберите действие с проектом:", reply_markup=reply_markup)

# Обработчик команды /start
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    welcome_message = "Здравствуйте, данный бот был реализован в рамках хакатона ГОРОД IT, кейс компании 'ИнфоТеКС'."
    await update.message.reply_text(welcome_message)
    await show_main_menu(update)

# Обработчик текста после команды /start
async def handle_project_selection(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.message.from_user.id
    user_folder = f"user_data/{user_id}"
    os.makedirs(user_folder, exist_ok=True)
    user_input = update.message.text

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
                messages = await fetch_messages_by_date(days)
                user_settings = load_user_settings(user_id)
                filtered_messages = filter_messages_by_technologies(messages, technologies, user_settings)
                if filtered_messages:
                    await update.message.reply_text(f"Найдено {len(filtered_messages)} сообщений с уязвимостями за последние {days} дней.")
                    save_messages_to_file(filtered_messages, f"{project_name}_vulnerabilities.txt")
                    await context.bot.send_document(chat_id=update.effective_chat.id, document=open(f"{project_name}_vulnerabilities.txt", 'rb'))
                    os.remove(f"{project_name}_vulnerabilities.txt")
                else:
                    await update.message.reply_text("Нет сообщений для выбранных технологий.")
                context.user_data['getting_vulnerabilities'] = False
            except ValueError:
                await update.message.reply_text("Пожалуйста, введите корректное количество дней.")
            return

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
            await update.message.reply_text("Выберите проект:\n" + "\n".join(existing_projects))
        else:
            await update.message.reply_text("У вас нет существующих проектов. Создайте новый проект.")
        return


# Функция для отображения меню настроек
async def settings(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # Отправка клавиатуры с кнопками настроек
    keyboard = [
        ['Установить источники', 'Включить/выключить уведомления'],
        ['Показать/скрыть сообщения без CVE', 'Закрыть настройки']
    ]
    reply_markup = ReplyKeyboardMarkup(keyboard, one_time_keyboard=True, resize_keyboard=True)
    await update.message.reply_text('Настройки:', reply_markup=reply_markup)

# Обработчик для изменения настроек по нажатию кнопок
async def handle_settings(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.message.from_user.id
    user_settings = load_user_settings(user_id)
    user_input = update.message.text

    if user_input == 'Установить источники':
        await set_sources(update, context)
    elif user_input == 'Включить/выключить уведомления':
        user_settings['notify_new_vulnerabilities'] = not user_settings['notify_new_vulnerabilities']
        save_user_settings(user_id, user_settings)
        await update.message.reply_text(f"Уведомления {'включены' if user_settings['notify_new_vulnerabilities'] else 'выключены'}.")
    elif user_input == 'Показать/скрыть сообщения без CVE':
        user_settings['include_messages_without_cve'] = not user_settings['include_messages_without_cve']
        save_user_settings(user_id, user_settings)
        await update.message.reply_text(f"Показ сообщений без CVE {'включен' if user_settings['include_messages_without_cve'] else 'выключен'}.")
    elif user_input == 'Закрыть настройки':
        await update.message.reply_text('Настройки закрыты.', reply_markup=ReplyKeyboardRemove())
        await start(update, context)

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

async def toggle_source(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.message.from_user.id
    user_settings = load_user_settings(user_id)
    source = update.message.text

    if source in user_settings:
        user_settings[source] = not user_settings[source]
        save_user_settings(user_id, user_settings)
        await update.message.reply_text(f"Источник {source} {'включен' if user_settings[source] else 'выключен'}.")

# Функция для проверки новых уязвимостей
async def check_new_vulnerabilities():
    print("Проверка новых уязвимостей...")

# Инициализация приложения
if __name__ == "__main__":
    app = ApplicationBuilder().token(bot_token).build()

    # Добавление обработчиков команд
    app.add_handler(CommandHandler('start', start))
    app.add_handler(CommandHandler('settings', settings))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_project_selection))
    app.add_handler(MessageHandler(filters.Regex('^(Установить источники|Включить/выключить уведомления|Показать/скрыть сообщения без CVE|Закрыть настройки)$'), handle_settings))
    app.add_handler(MessageHandler(filters.Regex('^(nist.gov|cve.mitre.org|cve.circl.lu|access.redhat.com)$'), toggle_source))

    # Инициализация планировщика
    scheduler = AsyncIOScheduler(timezone=pytz.utc)
    scheduler.add_job(check_new_vulnerabilities, 'interval', days=1)
    scheduler.start()

    app.run_polling()
