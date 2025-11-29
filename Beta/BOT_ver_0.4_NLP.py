from telegram import Update, ReplyKeyboardMarkup, ReplyKeyboardRemove
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, ContextTypes, filters
from telethon import TelegramClient
from datetime import datetime, timedelta
import os
import re

# Вставьте свои значения api_id, api_hash и токен бота
api_id = 24033648
api_hash = 'f8c14a885e90e052b7b0a0c7a8e52492'
bot_token = '7337912720:AAGVy-9gY9CqefCmgO4QavDzaRYNsAkhIR0'
channel_username = 'bdufstecru'

# Создаем клиент Telethon
client = TelegramClient('session_name', api_id, api_hash)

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

# Функция для добавления ссылок на NVD
def add_nvd_links_NIST(text):
    # Поиск всех вхождений CVE
    cve_pattern = r'CVE-\d{4}-\d{4,7}'
    cve_matches = re.findall(cve_pattern, text)

    # Удаление дубликатов CVE
    cve_matches = list(set(cve_matches))

    # Формирование текста со ссылками
    if cve_matches:
        nvd_links_text = "\n\n\nСсылки на NIST !ЗАРУБЕЖНЫЙ ИСТОЧНИК! для найденных CVE:\n"
        for cve in cve_matches:
            nvd_url = f"https://nvd.nist.gov/vuln/detail/{cve}"
            nvd_links_text += f"{cve}: {nvd_url}\n"
        text += nvd_links_text

        nvd_links_text = "\nСсылки на cve.mitre.org !ЗАРУБЕЖНЫЙ ИСТОЧНИК! для найденных CVE:\n"
        for cve in cve_matches:
            nvd_url = f"https://www.cve.org/CVERecord?id={cve}"
            nvd_links_text += f"{cve}: {nvd_url}\n"
        text += nvd_links_text

    return text

# Сохранение сообщений в текстовом файле
def save_messages_to_file(messages, filename):
    with open(filename, 'w', encoding='utf-8') as f:
        for msg in messages:
            f.write(f"{msg.date.strftime('%Y-%m-%d %H:%M:%S')} - {msg.text}\n")
            f.write("\n" + "-" * 200 + "\n")

# Функция для фильтрации сообщений по технологиям
def filter_messages_by_technologies(messages, technologies):
    filtered_messages = []
    for msg in messages:
        if any(tech.lower() in msg.text.lower().split('\n')[0] for tech in technologies):
            msg_text_with_links = add_nvd_links_NIST(msg.text)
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
    # Приветственное сообщение
    welcome_message = "Здравствуйте, данный бот был реализован в рамках хакатона ГОРОД IT, кейс компании 'ИнфоТеКС'."
    await update.message.reply_text(welcome_message)
    await show_main_menu(update)

# Обработчик текста после команды /start
async def handle_project_selection(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.message.from_user.id
    user_folder = f"user_data/{user_id}"
    os.makedirs(user_folder, exist_ok=True)  # Создаем папку пользователя, если не существует
    user_input = update.message.text

    # Обработка создания нового проекта
    if context.user_data.get('creating_project'):
        context.user_data['new_project_name'] = user_input
        await update.message.reply_text("Введите технологии через запятую, используемые в проекте:")
        context.user_data['creating_project'] = False
        context.user_data['adding_technologies'] = True
        return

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

    # Обработка выбора проекта
    if user_input in [f.replace('.txt', '') for f in os.listdir(user_folder) if f.endswith('.txt')]:
        context.user_data['selected_project'] = user_input
        project_name = user_input
        filename = os.path.join(user_folder, f"{project_name}.txt")
        with open(filename, 'r', encoding='utf-8') as f:
            technologies = f.read()
        await update.message.reply_text(f"Вы выбрали проект '{project_name}'.\nИспользуемые технологии: {technologies}.")
        await show_project_menu(update, project_name)
        return

    # Обработка действия над проектом
    project_name = context.user_data.get('selected_project')
    if project_name:
        if context.user_data.get('renaming_project'):
            # Обработка переименования проекта
            new_project_name = user_input
            old_project_name = context.user_data['selected_project']
            os.rename(os.path.join(user_folder, f"{old_project_name}.txt"), os.path.join(user_folder, f"{new_project_name}.txt"))
            context.user_data['selected_project'] = new_project_name
            await update.message.reply_text(f"Проект переименован в '{new_project_name}'.")
            context.user_data['renaming_project'] = False
            await show_project_menu(update, new_project_name)
            return

        if context.user_data.get('editing_technologies'):
            # Обработка изменения списка технологий
            new_technologies = [tech.strip() for tech in user_input.split(',')]
            filename = os.path.join(user_folder, f"{project_name}.txt")
            with open(filename, 'w', encoding='utf-8') as f:
                f.write(','.join(new_technologies))
            await update.message.reply_text(f"Список технологий для проекта '{project_name}' обновлен: {', '.join(new_technologies)}.")
            context.user_data['editing_technologies'] = False
            await show_project_menu(update, project_name)
            return

        if context.user_data.get('getting_vulnerabilities'):
            # Обработка получения списка уязвимостей
            try:
                days = int(user_input)
                filename = os.path.join(user_folder, f"{project_name}.txt")
                with open(filename, 'r', encoding='utf-8') as f:
                    technologies = [tech.strip() for tech in f.read().split(',')]
                messages = await fetch_messages_by_date(days)
                filtered_messages = filter_messages_by_technologies(messages, technologies)
                if filtered_messages:
                    await update.message.reply_text(f"Найдено {len(filtered_messages)} сообщений с уязвимостями за последние {days} дней.")
                    save_messages_to_file(filtered_messages, 'filtered_messages.txt')
                    await context.bot.send_document(chat_id=update.effective_chat.id, document=open('filtered_messages.txt', 'rb'))
                    os.remove('filtered_messages.txt')
                else:
                    await update.message.reply_text("Уязвимости по заданным технологиям не найдены.")
                context.user_data['getting_vulnerabilities'] = False
                await show_project_menu(update, project_name)
            except ValueError:
                await update.message.reply_text("Пожалуйста, введите корректное число дней.")
            return

        if context.user_data.get('deleting_project'):
            # Обработка удаления проекта
            if user_input.lower() == 'да':
                filename = os.path.join(user_folder, f"{project_name}.txt")
                os.remove(filename)
                await update.message.reply_text(f"Проект '{project_name}' был удален.")
                context.user_data['deleting_project'] = False
                await show_main_menu(update)
            else:
                await show_project_menu(update, project_name)
            return

        if user_input == 'Переименовать проект':
            await update.message.reply_text("Введите новое имя для проекта:")
            context.user_data['renaming_project'] = True
            return

        elif user_input == 'Изменить список технологий':
            await update.message.reply_text("Введите новый список технологий через запятую:")
            context.user_data['editing_technologies'] = True
            return

        elif user_input == 'Вывести список уязвимостей':
            await update.message.reply_text("За какой период (в днях) вывести список уязвимостей?")
            context.user_data['getting_vulnerabilities'] = True
            return

        elif user_input == 'Удалить проект':
            await update.message.reply_text(f"Вы уверены, что хотите удалить проект '{project_name}'? Введите 'да' для подтверждения.")
            context.user_data['deleting_project'] = True
            return

    # Обработка выбора действия в главном меню
    if user_input == 'Создать новый проект':
        await update.message.reply_text("Введите имя для нового проекта:", reply_markup=ReplyKeyboardRemove())
        context.user_data['creating_project'] = True

    elif user_input == 'Выбрать существующий проект':
        projects = [f.replace('.txt', '') for f in os.listdir(user_folder) if f.endswith('.txt')]
        if projects:
            reply_markup = ReplyKeyboardMarkup([[project] for project in projects], one_time_keyboard=True)
            await update.message.reply_text("Выберите проект из списка:", reply_markup=reply_markup)
        else:
            await update.message.reply_text("У вас еще нет проектов. Введите имя для нового проекта:", reply_markup=ReplyKeyboardRemove())
            context.user_data['creating_project'] = True
        return

if __name__ == "__main__":
    app = ApplicationBuilder().token(bot_token).build()
    app.add_handler(CommandHandler('start', start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_project_selection))
    app.run_polling()
