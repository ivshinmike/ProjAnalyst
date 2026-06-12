"""
Telegram-бот для работы с YandexGPT API.
Отвечает на сообщения пользователей, используя YandexGPT для генерации ответов.
Использует библиотеку PyTelegramBotAPI (telebot).
"""

import os
import time
import logging
from dotenv import load_dotenv
import telebot
from telebot import types
from yandex_cloud_ml_sdk import YCloudML
from get_token import get_gigachat_client

# Настройка логирования
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# Загружаем переменные окружения
load_dotenv()

# Получаем токен бота из переменных окружения
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")

if not BOT_TOKEN:
    raise ValueError(
        "TELEGRAM_BOT_TOKEN не найден в переменных окружения. "
        "Установите его в файле .env"
    )

# Создаем экземпляр бота
bot = telebot.TeleBot(BOT_TOKEN)

# Глобальные переменные для сервисов
yandex_sdk = None
gigachat_client = None

# Доступные сервисы
AVAILABLE_SERVICES = {
    "gigachat": "GigaChat (российская модель)",
    "yandexgpt": "YandexGPT (Yandex модель)",
}

# Хранилище выбранных сервисов для каждого пользователя (user_id -> service_name)
user_services = {}

# Системный промпт
SYSTEM_PROMPT = "Ты — вежливый и умный личный Telegram-помощник, помогай кратко и понятно."


def init_yandex_gpt():
    """Инициализирует клиент YandexGPT"""
    global yandex_sdk
    
    # Получаем учетные данные из переменных окружения
    folder_id = os.getenv("YANDEX_FOLDER_ID")
    api_key = os.getenv("YANDEX_API_KEY")
    
    if not folder_id or folder_id == "<идентификатор_каталога>":
        logger.warning(
            "YANDEX_FOLDER_ID не найден в переменных окружения. "
            "YandexGPT будет недоступен."
        )
        return
    
    if not api_key or api_key == "<API-ключ>":
        logger.warning(
            "YANDEX_API_KEY не найден в переменных окружения. "
            "YandexGPT будет недоступен."
        )
        return
    
    try:
        logger.info("Инициализация Yandex Cloud ML SDK...")
        yandex_sdk = YCloudML(
            folder_id=folder_id,
            auth=api_key,
        )
        logger.info("Yandex Cloud ML SDK успешно инициализирован")
    except Exception as e:
        logger.error(f"Ошибка при инициализации YandexGPT: {e}", exc_info=True)
        logger.warning("YandexGPT будет недоступен")


def init_gigachat():
    """Инициализирует клиент GigaChat"""
    global gigachat_client
    
    try:
        verify_ssl_env = os.getenv("GIGACHAT_VERIFY_SSL", "True")
        verify_ssl = verify_ssl_env.lower() in ("true", "1", "yes")
        
        logger.info("Инициализация клиента GigaChat...")
        # verify_ssl=False означает отключить проверку SSL (для self-signed сертификатов)
        gigachat_client = get_gigachat_client(verify_ssl=not verify_ssl)
        logger.info("Клиент GigaChat успешно инициализирован")
    except Exception as e:
        logger.error(f"Ошибка при инициализации GigaChat: {e}", exc_info=True)
        logger.warning("GigaChat будет недоступен")


def get_user_service(user_id: int) -> str:
    """
    Получает выбранный сервис для пользователя.
    Если сервис не выбран, возвращает сервис по умолчанию.
    
    Args:
        user_id: ID пользователя Telegram
    
    Returns:
        str: Имя сервиса
    """
    return user_services.get(user_id, "gigachat")


def set_user_service(user_id: int, service_name: str):
    """
    Устанавливает сервис для пользователя.
    
    Args:
        user_id: ID пользователя Telegram
        service_name: Имя сервиса
    """
    if service_name in AVAILABLE_SERVICES:
        user_services[user_id] = service_name
        logger.info(f"Пользователь {user_id} выбрал сервис: {service_name}")
    else:
        raise ValueError(f"Сервис '{service_name}' не найден в списке доступных сервисов")


def get_gigachat_response(user_message: str, temperature: float = 0.5):
    """
    Получает ответ от GigaChat на сообщение пользователя.
    
    Args:
        user_message: Сообщение пользователя
        temperature: Температура генерации (не используется в GigaChat, оставлено для совместимости)
    
    Returns:
        str: Ответ от GigaChat
    """
    global gigachat_client
    
    if gigachat_client is None:
        raise ValueError("GigaChat клиент не инициализирован")
    
    try:
        logger.info(f"Отправка запроса в GigaChat (длина: {len(user_message)} символов)...")
        
        # Формируем сообщение с системным промптом
        # Включаем системный промпт в начало сообщения
        full_message = f"{SYSTEM_PROMPT}\n\n{user_message}"
        
        # Отправляем запрос в GigaChat
        response = gigachat_client.chat(full_message)
        
        # Извлекаем текст ответа
        if hasattr(response, 'choices') and len(response.choices) > 0:
            answer = response.choices[0].message.content
        elif hasattr(response, 'content'):
            answer = response.content
        elif isinstance(response, str):
            answer = response
        elif hasattr(response, 'message') and hasattr(response.message, 'content'):
            answer = response.message.content
        else:
            answer = str(response)
        
        logger.info(f"Ответ от GigaChat получен (длина: {len(answer)} символов)")
        return answer
        
    except Exception as e:
        logger.error(f"Ошибка при получении ответа от GigaChat: {e}", exc_info=True)
        raise


def get_yandex_response(user_message: str, temperature: float = 0.5):
    """
    Получает ответ от YandexGPT на сообщение пользователя.
    
    Args:
        user_message: Сообщение пользователя
        temperature: Температура генерации (по умолчанию 0.5)
    
    Returns:
        str: Ответ от YandexGPT
    """
    global yandex_sdk
    
    if yandex_sdk is None:
        raise ValueError("YandexGPT SDK не инициализирован")
    
    # Используем модель yandexgpt
    model = yandex_sdk.models.completions("yandexgpt")
    
    # Формируем сообщения с системным промптом
    messages = [
        {
            "role": "system",
            "text": SYSTEM_PROMPT,
        },
        {
            "role": "user",
            "text": user_message,
        },
    ]
    
    try:
        logger.info(f"Отправка запроса в YandexGPT (длина: {len(user_message)} символов)...")
        
        # Используем отложенную генерацию
        operation = model.configure(temperature=temperature).run_deferred(messages)
        
        # Используем метод wait() для ожидания результата (как в Variant 2)
        logger.info("Ожидание завершения операции...")
        result = operation.wait()
        
        logger.info(f"Тип результата: {type(result)}")
        logger.info(f"Атрибуты результата: {[attr for attr in dir(result) if not attr.startswith('_')]}")
        
        # Извлекаем текст ответа
        answer = None
        
        # Пробуем разные способы извлечения текста
        try:
            # Вариант 1: Проверяем наличие alternatives
            if hasattr(result, 'alternatives') and len(result.alternatives) > 0:
                alternative = result.alternatives[0]
                logger.info(f"Тип alternative: {type(alternative)}")
                logger.info(f"Атрибуты alternative: {[attr for attr in dir(alternative) if not attr.startswith('_')]}")
                
                # Пробуем прямой доступ к text (самый распространенный вариант)
                if hasattr(alternative, 'text'):
                    answer = alternative.text
                    logger.info("✅ Текст найден через alternative.text")
                # Если нет text, пробуем другие атрибуты
                else:
                    # Пробуем получить через доступные атрибуты
                    for attr_name in ['message', 'content', 'text']:
                        if hasattr(alternative, attr_name):
                            attr_value = getattr(alternative, attr_name)
                            logger.info(f"Пробуем атрибут alternative.{attr_name}: {type(attr_value)}")
                            
                            if isinstance(attr_value, str):
                                answer = attr_value
                                logger.info(f"✅ Текст найден через alternative.{attr_name} (строка)")
                                break
                            elif hasattr(attr_value, 'text'):
                                answer = attr_value.text
                                logger.info(f"✅ Текст найден через alternative.{attr_name}.text")
                                break
                            elif hasattr(attr_value, 'content'):
                                answer = attr_value.content
                                logger.info(f"✅ Текст найден через alternative.{attr_name}.content")
                                break
        except AttributeError as e:
            logger.warning(f"Ошибка AttributeError при работе с alternatives: {e}")
        except Exception as e:
            logger.warning(f"Ошибка при извлечении из alternatives: {e}")
        
        # Если не нашли через alternatives, пробуем другие способы
        if not answer:
            if hasattr(result, 'text'):
                answer = result.text
            elif hasattr(result, 'message') and hasattr(result.message, 'text'):
                answer = result.message.text
            elif hasattr(result, 'message') and isinstance(result.message, str):
                answer = result.message
            elif isinstance(result, str):
                answer = result
            else:
                # В крайнем случае используем строковое представление
                answer = str(result)
                logger.warning(f"Не удалось найти текст в стандартных атрибутах. Используется str(result)")
        
        if not answer or (isinstance(answer, str) and answer.strip() == ""):
            logger.error("Получен пустой ответ от YandexGPT")
            raise ValueError("Получен пустой ответ от YandexGPT")
        
        logger.info(f"Ответ получен (длина: {len(answer)} символов)")
        return answer
        
    except Exception as e:
        logger.error(f"Ошибка при получении ответа от YandexGPT: {e}", exc_info=True)
        # Дополнительная информация об ошибке
        error_details = {
            "error_type": type(e).__name__,
            "error_message": str(e),
            "error_args": getattr(e, 'args', None)
        }
        logger.error(f"Детали ошибки: {error_details}")
        raise


@bot.message_handler(commands=['start'])
def handle_start(message):
    """Обработчик команды /start"""
    welcome_message = (
        "👋 Привет! Я бот-помощник, использующий GigaChat и YandexGPT для ответов на ваши вопросы.\n\n"
        "Просто отправьте мне сообщение, и я постараюсь на него ответить!\n\n"
        "Доступные команды:\n"
        "/start - Начать работу с ботом\n"
        "/help - Показать справку\n"
        "/status - Показать статус подключения\n"
        "/model - Выбрать сервис (GigaChat или YandexGPT)"
    )
    bot.reply_to(message, welcome_message)


@bot.message_handler(commands=['help'])
def handle_help(message):
    """Обработчик команды /help"""
    help_text = (
        "📚 Справка по использованию бота:\n\n"
        "Я использую GigaChat и YandexGPT для генерации ответов на ваши вопросы.\n\n"
        "Просто напишите мне любой вопрос или сообщение, и я постараюсь помочь!\n\n"
        "Команды:\n"
        "/start - Начать работу\n"
        "/help - Показать эту справку\n"
        "/status - Проверить статус подключения\n"
        "/model - Выбрать сервис (GigaChat или YandexGPT)"
    )
    bot.reply_to(message, help_text)


@bot.message_handler(commands=['status'])
def handle_status(message):
    """Обработчик команды /status - проверяет статус подключения к сервисам"""
    global yandex_sdk, gigachat_client
    
    try:
        current_service = get_user_service(message.from_user.id)
        
        status_lines = []
        status_lines.append(f"📌 Текущий сервис: {AVAILABLE_SERVICES.get(current_service, current_service)}")
        status_lines.append("")
        status_lines.append("Статус сервисов:")
        
        # Проверяем GigaChat
        if gigachat_client is not None:
            status_lines.append("✅ GigaChat - доступен")
        else:
            status_lines.append("❌ GigaChat - недоступен")
        
        # Проверяем YandexGPT
        if yandex_sdk is not None:
            status_lines.append("✅ YandexGPT - доступен")
        else:
            status_lines.append("❌ YandexGPT - недоступен")
        
        status_lines.append("")
        status_lines.append("💡 Используйте /model для смены сервиса")
        
        status_message = "\n".join(status_lines)
        bot.reply_to(message, status_message)
    except Exception as e:
        logger.error(f"Ошибка при проверке статуса: {e}")
        bot.reply_to(message, f"❌ Ошибка при проверке статуса: {str(e)}")


@bot.message_handler(commands=['model'])
def handle_model(message):
    """Обработчик команды /model - выбор сервиса (GigaChat или YandexGPT)"""
    global yandex_sdk, gigachat_client
    
    try:
        # Парсим аргументы команды
        command_args = message.text.split()[1:] if message.text else []
        
        if not command_args:
            # Показываем список доступных сервисов
            current_service = get_user_service(message.from_user.id)
            services_text = "📋 Доступные сервисы:\n\n"
            
            for service_key, service_desc in AVAILABLE_SERVICES.items():
                marker = "✅" if service_key == current_service else "⚪"
                # Проверяем доступность сервиса
                if service_key == "gigachat":
                    available = "✅" if gigachat_client is not None else "❌"
                elif service_key == "yandexgpt":
                    available = "✅" if yandex_sdk is not None else "❌"
                else:
                    available = "❓"
                
                services_text += f"{marker} {service_key} - {service_desc} {available}\n"
            
            services_text += f"\n💡 Текущий сервис: {AVAILABLE_SERVICES.get(current_service, current_service)}\n"
            services_text += "\nДля выбора сервиса отправьте:\n/model <имя_сервиса>\n"
            services_text += "Например: /model gigachat или /model yandexgpt"
            
            bot.reply_to(message, services_text)
        else:
            # Устанавливаем выбранный сервис
            service_name = command_args[0].lower()
            
            if service_name not in AVAILABLE_SERVICES:
                available = ", ".join(AVAILABLE_SERVICES.keys())
                bot.reply_to(
                    message,
                    f"❌ Сервис '{service_name}' не найден.\n\n"
                    f"Доступные сервисы: {available}\n"
                    f"Используйте /model для просмотра списка"
                )
                return
            
            # Проверяем доступность выбранного сервиса
            if service_name == "gigachat" and gigachat_client is None:
                bot.reply_to(
                    message,
                    "❌ GigaChat недоступен. Проверьте настройки GIGACHAT_CREDENTIALS в файле .env"
                )
                return
            
            if service_name == "yandexgpt" and yandex_sdk is None:
                bot.reply_to(
                    message,
                    "❌ YandexGPT недоступен. Проверьте настройки YANDEX_FOLDER_ID и YANDEX_API_KEY в файле .env"
                )
                return
            
            set_user_service(message.from_user.id, service_name)
            bot.reply_to(
                message,
                f"✅ Сервис изменен на: {AVAILABLE_SERVICES[service_name]}\n\n"
                f"Теперь я буду использовать этот сервис для ответов."
            )
            
    except Exception as e:
        logger.error(f"Ошибка при работе с сервисами: {e}")
        bot.reply_to(message, f"❌ Ошибка: {str(e)}")


@bot.message_handler(func=lambda message: message.text and not message.text.startswith('/'), content_types=['text'])
def handle_message(message):
    """Обработчик текстовых сообщений от пользователей (не команд)"""
    global yandex_model
    
    user_message = message.text
    
    # Показываем индикатор печати
    bot.send_chat_action(message.chat.id, 'typing')
    
    try:
        # Получаем выбранный сервис для пользователя
        service = get_user_service(message.from_user.id)
        logger.info(f"Использование сервиса: {service} для пользователя {message.from_user.id}")
        
        # Проверяем доступность выбранного сервиса
        if service == "gigachat" and gigachat_client is None:
            bot.reply_to(
                message,
                "❌ Ошибка: GigaChat не инициализирован. "
                "Проверьте настройки GIGACHAT_CREDENTIALS в файле .env\n\n"
                "Или используйте /model для переключения на YandexGPT"
            )
            return
        
        if service == "yandexgpt" and yandex_sdk is None:
            bot.reply_to(
                message,
                "❌ Ошибка: YandexGPT SDK не инициализирован. "
                "Проверьте настройки YANDEX_FOLDER_ID и YANDEX_API_KEY в файле .env\n\n"
                "Или используйте /model для переключения на GigaChat"
            )
            return
        
        # Получаем ответ от выбранного сервиса
        if service == "gigachat":
            answer = get_gigachat_response(user_message)
        elif service == "yandexgpt":
            answer = get_yandex_response(user_message)
        else:
            raise ValueError(f"Неизвестный сервис: {service}")
        
        # Отправляем ответ пользователю
        bot.reply_to(message, answer)
        
    except Exception as e:
        logger.error(f"Ошибка при обработке сообщения: {e}", exc_info=True)
        
        # Формируем более информативное сообщение об ошибке
        error_msg = f"❌ Произошла ошибка при обработке вашего запроса:\n{str(e)}"
        
        # Добавляем дополнительную информацию для отладки
        if "'Alternative' object has no attribute" in str(e):
            error_msg += "\n\n🔍 Проблема с извлечением ответа. Проверьте логи для деталей."
            logger.error("Детальная информация об ошибке извлечения ответа:")
            logger.error(f"Тип ошибки: {type(e).__name__}")
            logger.error(f"Сообщение: {str(e)}")
        
        error_msg += "\n\nПопробуйте еще раз или используйте команду /status для проверки подключения."
        
        bot.reply_to(message, error_msg)


def main():
    """Основная функция для запуска бота"""
    # Инициализируем оба сервиса
    logger.info("Инициализация сервисов...")
    
    # Инициализируем GigaChat
    try:
        init_gigachat()
    except Exception as e:
        logger.error(f"Не удалось инициализировать GigaChat: {e}")
        logger.warning("GigaChat будет недоступен")
    
    # Инициализируем YandexGPT
    try:
        init_yandex_gpt()
    except Exception as e:
        logger.error(f"Не удалось инициализировать YandexGPT: {e}")
        logger.warning("YandexGPT будет недоступен")
    
    # Проверяем, что хотя бы один сервис доступен
    if gigachat_client is None and yandex_sdk is None:
        logger.error("Ни один сервис не инициализирован! Бот не сможет отвечать на сообщения.")
        logger.error("Проверьте настройки в файле .env")
    else:
        available_services = []
        if gigachat_client is not None:
            available_services.append("GigaChat")
        if yandex_sdk is not None:
            available_services.append("YandexGPT")
        logger.info(f"Доступные сервисы: {', '.join(available_services)}")
    
    # Запускаем бота
    logger.info("Бот запущен и готов к работе...")
    bot.infinity_polling(timeout=10, long_polling_timeout=5)


if __name__ == "__main__":
    main()

