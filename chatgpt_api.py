"""
Модуль для работы с ChatGPT API через ProxyAPI.
Используется для анализа табличных данных через нейросеть.
"""

import os
import logging
from dotenv import load_dotenv

# Загружаем переменные окружения
load_dotenv()

# Настройка логирования
logger = logging.getLogger(__name__)

# Глобальная переменная для клиента
openai_client = None


def is_chatgpt_initialized():
    """Проверяет, инициализирован ли клиент ChatGPT"""
    global openai_client
    return openai_client is not None


def init_chatgpt():
    """
    Инициализирует клиент ChatGPT через ProxyAPI.
    Вызывается при старте приложения.
    """
    global openai_client
    
    # Получаем API ключ из переменных окружения
    api_key = os.getenv("OPENAI_API_KEY")
    
    if not api_key or api_key == "your_openai_api_key_here" or "your_openai" in api_key.lower():
        logger.warning(
            "OPENAI_API_KEY не найден в переменных окружения. "
            "ChatGPT будет недоступен."
        )
        return False
    
    try:
        from openai import OpenAI
        import httpx
        
        logger.info("Инициализация OpenAI клиента (ProxyAPI)...")
        # Создаем HTTP клиент явно с настройками по умолчанию
        http_client = httpx.Client(
            timeout=60.0,
        )
        
        # Инициализируем клиент OpenAI с base_url для ProxyAPI
        openai_client = OpenAI(
            api_key=api_key,
            base_url="https://api.proxyapi.ru/openai/v1",
            http_client=http_client,
        )
        logger.info("OpenAI клиент успешно инициализирован")
        return True
    except ImportError:
        logger.error("Модуль openai не установлен. Установите его: pip install openai")
        return False
    except Exception as e:
        logger.error(f"Ошибка при инициализации ChatGPT: {e}", exc_info=True)
        logger.warning("ChatGPT будет недоступен")
        return False


def get_chatgpt_analysis(table_data_text, system_prompt=None, model="gpt-4o"):
    """
    Получает аналитический ответ от ChatGPT на основе табличных данных.
    
    Args:
        table_data_text: Текстовое представление первых 15 строк таблицы
        system_prompt: Системный промпт (опционально, используется по умолчанию)
        model: Модель для использования (по умолчанию "gpt-4o")
    
    Returns:
        str: Ответ от ChatGPT
    
    Raises:
        ValueError: Если клиент не инициализирован или получен пустой ответ
        Exception: При ошибке обращения к API
    """
    global openai_client
    
    if openai_client is None:
        raise ValueError("ChatGPT клиент не инициализирован. Проверьте настройки OPENAI_API_KEY в файле .env")
    
    # Системный промпт по умолчанию
    if system_prompt is None:
        system_prompt = (
            "Ты - аналитическая система с большим опытом. "
            "Твоя задача - анализировать табличные данные, делать выводы и находить аномалии или интересные тенденции."
        )
    
    # Формируем пользовательское сообщение
    user_message = f"Вот первые 15 строк таблицы:\n{table_data_text}"
    
    try:
        logger.info(f"Отправка запроса в ChatGPT для анализа таблицы (длина данных: {len(table_data_text)} символов, модель: {model})...")
        
        # Отправляем запрос в ChatGPT
        response = openai_client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message}
            ],
            temperature=0.7,
            max_tokens=2000
        )
        
        # Извлекаем текст ответа
        if response.choices and len(response.choices) > 0:
            answer = response.choices[0].message.content
        else:
            raise ValueError("Получен пустой ответ от ChatGPT")
        
        if not answer or answer.strip() == "":
            logger.error("Получен пустой ответ от ChatGPT")
            raise ValueError("Получен пустой ответ от ChatGPT")
        
        logger.info(f"Ответ получен (длина: {len(answer)} символов)")
        return answer
        
    except Exception as e:
        error_msg = str(e)
        logger.error(f"Ошибка при получении ответа от ChatGPT: {error_msg}", exc_info=True)
        
        # Более информативная обработка ошибок
        if "401" in error_msg or "Invalid API Key" in error_msg or "Unauthorized" in error_msg:
            raise ValueError("Неверный API ключ OpenAI. Проверьте правильность OPENAI_API_KEY в файле .env")
        elif "429" in error_msg or "rate limit" in error_msg.lower():
            raise ValueError("Превышен лимит запросов. Попробуйте позже.")
        else:
            raise Exception(f"Ошибка при обращении к ChatGPT: {error_msg}")

