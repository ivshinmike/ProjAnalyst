"""
Модуль для работы с Яндекс.GPT API.
Используется для анализа табличных данных через нейросеть.
"""

import os
import logging
from dotenv import load_dotenv

# Загружаем переменные окружения
load_dotenv()

# Настройка логирования
logger = logging.getLogger(__name__)

# Глобальная переменная для SDK
yandex_sdk = None


def init_yandex_gpt():
    """
    Инициализирует клиент YandexGPT.
    Вызывается при старте приложения.
    """
    global yandex_sdk
    
    # Получаем учетные данные из переменных окружения
    folder_id = os.getenv("YANDEX_FOLDER_ID")
    api_key = os.getenv("YANDEX_API_KEY")
    
    if not folder_id or folder_id == "<идентификатор_каталога>":
        logger.warning(
            "YANDEX_FOLDER_ID не найден в переменных окружения. "
            "YandexGPT будет недоступен."
        )
        return False
    
    if not api_key or api_key == "<API-ключ>":
        logger.warning(
            "YANDEX_API_KEY не найден в переменных окружения. "
            "YandexGPT будет недоступен."
        )
        return False
    
    try:
        from yandex_cloud_ml_sdk import YCloudML
        
        logger.info("Инициализация Yandex Cloud ML SDK...")
        yandex_sdk = YCloudML(
            folder_id=folder_id,
            auth=api_key,
        )
        logger.info("Yandex Cloud ML SDK успешно инициализирован")
        return True
    except ImportError:
        logger.error("Модуль yandex_cloud_ml_sdk не установлен. Установите его: pip install yandex-cloud-ml-sdk")
        return False
    except Exception as e:
        logger.error(f"Ошибка при инициализации YandexGPT: {e}", exc_info=True)
        logger.warning("YandexGPT будет недоступен")
        return False


def get_yandex_analysis(table_data_text, system_prompt=None):
    """
    Получает аналитический ответ от YandexGPT на основе табличных данных.
    
    Args:
        table_data_text: Текстовое представление первых 15 строк таблицы
        system_prompt: Системный промпт (опционально, используется по умолчанию)
    
    Returns:
        str: Ответ от YandexGPT
    
    Raises:
        ValueError: Если SDK не инициализирован или получен пустой ответ
        Exception: При ошибке обращения к API
    """
    global yandex_sdk
    
    if yandex_sdk is None:
        raise ValueError("YandexGPT SDK не инициализирован. Проверьте настройки YANDEX_FOLDER_ID и YANDEX_API_KEY в файле .env")
    
    # Системный промпт по умолчанию
    if system_prompt is None:
        system_prompt = (
            "Ты - аналитическая система с большим опытом. "
            "Твоя задача - анализировать табличные данные, делать выводы и находить аномалии или интересные тенденции."
        )
    
    # Формируем пользовательское сообщение
    user_message = f"Вот первые 15 строк таблицы:\n{table_data_text}"
    
    # Используем модель yandexgpt
    model = yandex_sdk.models.completions("yandexgpt")
    
    # Формируем сообщения с системным промптом
    messages = [
        {
            "role": "system",
            "text": system_prompt,
        },
        {
            "role": "user",
            "text": user_message,
        },
    ]
    
    try:
        logger.info(f"Отправка запроса в YandexGPT для анализа таблицы (длина данных: {len(table_data_text)} символов)...")
        
        # Используем отложенную генерацию
        operation = model.configure(temperature=0.5).run_deferred(messages)
        
        # Ожидаем результат
        logger.info("Ожидание завершения операции...")
        result = operation.wait()
        
        # Извлекаем текст ответа
        answer = None
        
        # Пробуем разные способы извлечения текста
        try:
            # Вариант 1: Проверяем наличие alternatives
            if hasattr(result, 'alternatives') and len(result.alternatives) > 0:
                alternative = result.alternatives[0]
                
                # Пробуем прямой доступ к text
                if hasattr(alternative, 'text'):
                    answer = alternative.text
                    logger.info("✅ Текст найден через alternative.text")
                else:
                    # Пробуем получить через другие атрибуты
                    for attr_name in ['message', 'content', 'text']:
                        if hasattr(alternative, attr_name):
                            attr_value = getattr(alternative, attr_name)
                            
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
                logger.warning("Не удалось найти текст в стандартных атрибутах. Используется str(result)")
        
        if not answer or (isinstance(answer, str) and answer.strip() == ""):
            logger.error("Получен пустой ответ от YandexGPT")
            raise ValueError("Получен пустой ответ от YandexGPT")
        
        logger.info(f"Ответ получен (длина: {len(answer)} символов)")
        return answer
        
    except Exception as e:
        logger.error(f"Ошибка при получении ответа от YandexGPT: {e}", exc_info=True)
        raise

