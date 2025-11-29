from telegram import Update, ReplyKeyboardMarkup, ReplyKeyboardRemove
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, ContextTypes, filters, CallbackContext
import os
import json

# Вставьте токен нового бота администратора
admin_bot_token = '7337912720:AAGVy-9gY9CqefCmgO4QavDzaRYNsAkhIR0'

# Загрузка всех пользователей
def get_all_users():
    user_folders = [f for f in os.listdir("user_data") if os.path.isdir(os.path.join("user_data", f))]
    return user_folders

# Загрузка проектов пользователя
def get_user_projects(user_id):
    user_folder = os.path.join("user_data", str(user_id))
    projects = [f.replace('.txt', '') for f in os.listdir(user_folder) if f.endswith('.txt')]
    return projects

# Загрузка настроек пользователя
def load_user_settings(user_id):
    settings_path = f"user_data/{user_id}/settings.json"
    if os.path.exists(settings_path):
        try:
            with open(settings_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except (IOError, json.JSONDecodeError) as e:
            print(f"Ошибка при загрузке настроек: {e}")
    return {}

# Сохранение настроек пользователя
def save_user_settings(user_id, settings):
    settings_path = f"user_data/{user_id}/settings.json"
    os.makedirs(os.path.dirname(settings_path), exist_ok=True)
    try:
        with open(settings_path, 'w', encoding='utf-8') as f:
            json.dump(settings, f, ensure_ascii=False, indent=4)
    except IOError as e:
        print(f"Ошибка при сохранении настроек: {e}")

# Редактирование проекта пользователя
def rename_project(user_id, old_project_name, new_project_name):
    user_folder = os.path.join("user_data", str(user_id))
    old_project_path = os.path.join(user_folder, old_project_name + '.txt')
    new_project_path = os.path.join(user_folder, new_project_name + '.txt')

    if os.path.exists(old_project_path):
        os.rename(old_project_path, new_project_path)
        return True
    else:
        return False

def update_project_technologies(user_id, project_name, technologies):
    user_folder = os.path.join("user_data", str(user_id))
    project_path = os.path.join(user_folder, project_name + '.txt')

    if os.path.exists(project_path):
        try:
            with open(project_path, 'w', encoding='utf-8') as f:
                f.write('\n'.join(technologies))
            return True
        except IOError as e:
            print(f"Ошибка при обновлении технологий проекта: {e}")
            return False
    else:
        return False

def delete_project(user_id, project_name):
    user_folder = os.path.join("user_data", str(user_id))
    project_path = os.path.join(user_folder, project_name + '.txt')

    if os.path.exists(project_path):
        os.remove(project_path)
        return True
    else:
        return False

# Обработчик команды /start для админ-бота
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    admin_message = "Добро пожаловать в административный бот. Вы можете управлять проектами и пользователями."
    await update.message.reply_text(admin_message)
    await show_admin_menu(update)

# Показать меню администратора
async def show_admin_menu(update: Update):
    reply_markup = ReplyKeyboardMarkup(
        [['Список пользователей', 'Список проектов пользователя'],
         ['Редактировать проект', 'Удалить проект']],
        one_time_keyboard=True
    )
    await update.message.reply_text("Выберите действие:", reply_markup=reply_markup)

# Обработчик сообщений администратора
async def handle_admin_input(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_input = update.message.text

    if user_input == 'Список пользователей':
        users = get_all_users()
        if users:
            await update.message.reply_text("Доступные пользователи:\n" + "\n".join(users))
        else:
            await update.message.reply_text("Нет зарегистрированных пользователей.")
        return

    if user_input == 'Список проектов пользователя':
        await update.message.reply_text("Введите ID пользователя для просмотра проектов:")
        context.user_data['awaiting_user_id_for_projects'] = True
        return

    if context.user_data.get('awaiting_user_id_for_projects'):
        user_id = user_input
        projects = get_user_projects(user_id)
        if projects:
            await update.message.reply_text(f"Проекты пользователя {user_id}:\n" + "\n".join(projects))
        else:
            await update.message.reply_text("У пользователя нет проектов.")
        context.user_data['awaiting_user_id_for_projects'] = False
        return

    if user_input == 'Редактировать проект':
        await update.message.reply_text("Введите ID пользователя и имя проекта (например: 12345 Проект1):")
        context.user_data['awaiting_project_edit'] = True
        return

    if context.user_data.get('awaiting_project_edit'):
        try:
            user_id, project_name = user_input.split(' ', 1)
            await update.message.reply_text("Введите новое имя проекта или новый список технологий через запятую (например: НовоеИмяПроекта или Технология1, Технология2):")
            context.user_data['user_id_for_edit'] = user_id
            context.user_data['project_name_for_edit'] = project_name
            context.user_data['awaiting_project_details'] = True
        except ValueError:
            await update.message.reply_text("Ошибка формата. Попробуйте снова.")
        context.user_data['awaiting_project_edit'] = False
        return

    if context.user_data.get('awaiting_project_details'):
        user_id = context.user_data['user_id_for_edit']
        project_name = context.user_data['project_name_for_edit']
        if ',' in user_input:
            technologies = [tech.strip() for tech in user_input.split(',')]
            if update_project_technologies(user_id, project_name, technologies):
                await update.message.reply_text("Список технологий успешно обновлен.")
            else:
                await update.message.reply_text("Ошибка обновления технологий.")
        else:
            new_project_name = user_input
            if rename_project(user_id, project_name, new_project_name):
                await update.message.reply_text("Проект успешно переименован.")
            else:
                await update.message.reply_text("Ошибка переименования проекта.")
        context.user_data['awaiting_project_details'] = False
        return

    if user_input == 'Удалить проект':
        await update.message.reply_text("Введите ID пользователя и имя проекта для удаления (например: 12345 Проект1):")
        context.user_data['awaiting_project_delete'] = True
        return

    if context.user_data.get('awaiting_project_delete'):
        try:
            user_id, project_name = user_input.split(' ', 1)
            if delete_project(user_id, project_name):
                await update.message.reply_text("Проект успешно удален.")
            else:
                await update.message.reply_text("Ошибка удаления проекта.")
        except ValueError:
            await update.message.reply_text("Ошибка формата. Попробуйте снова.")
        context.user_data['awaiting_project_delete'] = False
        return

# Инициализация приложения
if __name__ == "__main__":
    admin_app = ApplicationBuilder().token(admin_bot_token).build()

    # Добавление обработчиков команд
    admin_app.add_handler(CommandHandler('start', start))
    admin_app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_admin_input))

    # Запуск приложения
    admin_app.run_polling()
