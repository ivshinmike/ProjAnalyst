import os
import telebot
from openai import OpenAI
from dotenv import load_dotenv

# Загружаем переменные окружения из .env файла
load_dotenv()

# Получаем токены из переменных окружения
TELEGRAM_TOKEN = os.getenv('TELEGRAM_TOKEN')
OPENAI_API_KEY = os.getenv('OPENAI_API_KEY')

# Проверяем наличие токенов
if not TELEGRAM_TOKEN:
    raise ValueError("TELEGRAM_TOKEN не найден в переменных окружения. Убедитесь, что файл .env существует и содержит TELEGRAM_TOKEN")
if not OPENAI_API_KEY:
    raise ValueError("OPENAI_API_KEY не найден в переменных окружения. Убедитесь, что файл .env существует и содержит OPENAI_API_KEY")

# Проверяем, что токены не являются плейсхолдерами
if TELEGRAM_TOKEN == "your_telegram_bot_token_here" or "your_telegram" in TELEGRAM_TOKEN.lower():
    raise ValueError("TELEGRAM_TOKEN не установлен. Замените 'your_telegram_bot_token_here' на реальный токен в файле .env")
if OPENAI_API_KEY == "your_openai_api_key_here" or "your_openai" in OPENAI_API_KEY.lower():
    raise ValueError("OPENAI_API_KEY не установлен. Замените 'your_openai_api_key_here' на реальный ключ в файле .env")

# Инициализируем бота
bot = telebot.TeleBot(TELEGRAM_TOKEN)

# Инициализируем клиент OpenAI с прокси
client = OpenAI(
    api_key=OPENAI_API_KEY,
    base_url="https://api.proxyapi.ru/openai/v1",
)

# Системное сообщение для задания роли бота
SYSTEM_MESSAGE = "Ты вежливый и профессиональный личный помощник, работающий в Telegram."


def get_chatgpt_response(user_message: str) -> str:
    """
    Отправляет запрос в OpenAI ChatGPT и возвращает ответ.
    Перед отправкой добавляет системное сообщение для задания роли бота.
    
    Args:
        user_message: Текстовое сообщение от пользователя
        
    Returns:
        Ответ от ChatGPT
    """
    try:
        # Используем стандартный формат OpenAI API с системным сообщением
        response = client.chat.completions.create(
            model="gpt-4o",
            messages=[
                {"role": "system", "content": SYSTEM_MESSAGE},
                {"role": "user", "content": user_message}
            ],
            temperature=0.7,
            max_tokens=1000
        )
        return response.choices[0].message.content
    except Exception as e:
        error_msg = str(e)
        # Более информативная обработка ошибок
        if "401" in error_msg or "Invalid API Key" in error_msg or "Unauthorized" in error_msg:
            return "❌ Ошибка: Неверный API ключ OpenAI. Проверьте правильность OPENAI_API_KEY в файле .env"
        elif "429" in error_msg or "rate limit" in error_msg.lower():
            return "❌ Ошибка: Превышен лимит запросов. Попробуйте позже."
        elif "no attribute" in error_msg.lower():
            return f"❌ Ошибка конфигурации API: {error_msg}"
        else:
            return f"❌ Произошла ошибка при обращении к ChatGPT: {error_msg}"


@bot.message_handler(func=lambda message: True, content_types=['text'])
def handle_text_message(message):
    """
    Обрабатывает текстовые сообщения от пользователя.
    """
    user_message = message.text
    
    # Отправляем сообщение пользователю о том, что бот обрабатывает запрос
    bot.send_chat_action(message.chat.id, 'typing')
    
    # Получаем ответ от ChatGPT
    response = get_chatgpt_response(user_message)
    
    # Отправляем ответ пользователю
    bot.reply_to(message, response)


if __name__ == '__main__':
    # Проверяем валидность токена перед запуском
    try:
        print("Проверка токена Telegram...")
        bot_info = bot.get_me()
        print(f"✓ Бот успешно подключен: @{bot_info.username} ({bot_info.first_name})")
    except Exception as e:
        print(f"✗ Ошибка при проверке токена Telegram:")
        print(f"  {str(e)}")
        print("\nВозможные причины:")
        print("  1. Неверный токен в файле .env")
        print("  2. Токен не установлен (все еще содержит 'your_telegram_bot_token_here')")
        print("  3. Файл .env не найден или не загружается")
        print("\nКак получить токен:")
        print("  1. Откройте Telegram и найдите @BotFather")
        print("  2. Отправьте команду /newbot и следуйте инструкциям")
        print("  3. Скопируйте полученный токен в файл .env")
        raise
    
    # Проверяем валидность OpenAI API ключа
    print("\nПроверка OpenAI API ключа...")
    try:
        test_response = client.chat.completions.create(
            model="gpt-4o",
            messages=[
                {"role": "user", "content": "Тест"}
            ],
            max_tokens=10
        )
        print("✓ OpenAI API ключ валиден")
    except Exception as e:
        error_msg = str(e)
        if "401" in error_msg or "Invalid API Key" in error_msg or "Unauthorized" in error_msg:
            print("✗ Ошибка: Неверный OpenAI API ключ")
            print("\nВозможные причины:")
            print("  1. Неверный ключ в файле .env")
            print("  2. Ключ не установлен (все еще содержит 'your_openai_api_key_here')")
            print("  3. Ключ истек или был отозван")
            print("\nКак получить ключ:")
            print("  1. Зарегистрируйтесь на https://proxyapi.ru")
            print("  2. Получите API ключ в личном кабинете")
            print("  3. Скопируйте ключ в файл .env")
        else:
            print(f"⚠ Предупреждение при проверке API: {error_msg}")
            print("Бот будет запущен, но могут возникнуть ошибки при работе")
    
    print("\nБот запущен и готов к работе!")
    print("Ожидание сообщений...\n")
    
    # Очищаем предыдущие обновления перед запуском, чтобы избежать конфликтов
    try:
        bot.delete_webhook(drop_pending_updates=True)
        print("✓ Предыдущие обновления очищены")
    except Exception as e:
        print(f"⚠ Не удалось очистить обновления: {str(e)}")
    
    try:
        # Используем параметры для более стабильной работы
        bot.infinity_polling(
            timeout=20,
            long_polling_timeout=20,
            interval=0,
            none_stop=True,
            skip_pending=False
        )
    except KeyboardInterrupt:
        print("\n\nБот остановлен пользователем")
    except telebot.apihelper.ApiTelegramException as e:
        error_code = getattr(e, 'error_code', None)
        if error_code == 409:
            print("\n✗ Ошибка 409: Конфликт - другой экземпляр бота уже запущен")
            print("\nРешение:")
            print("  1. Остановите все другие запущенные экземпляры бота")
            print("  2. Закройте все окна терминала, где может быть запущен бот")
            print("  3. Подождите 5-10 секунд и запустите бота снова")
            print("\nИли выполните команду для очистки обновлений:")
            print("  python -c \"import telebot; bot = telebot.TeleBot('YOUR_TOKEN'); bot.delete_webhook(drop_pending_updates=True)\"")
        else:
            print(f"\n\nКритическая ошибка Telegram API: {str(e)}")
            print(f"Код ошибки: {error_code}")
        raise
    except Exception as e:
        error_msg = str(e)
        if "409" in error_msg or "Conflict" in error_msg:
            print("\n✗ Ошибка: Конфликт - другой экземпляр бота уже запущен")
            print("\nРешение:")
            print("  1. Остановите все другие запущенные экземпляры бота")
            print("  2. Закройте все окна терминала, где может быть запущен бот")
            print("  3. Подождите 5-10 секунд и запустите бота снова")
        else:
            print(f"\n\nКритическая ошибка: {error_msg}")
        raise

