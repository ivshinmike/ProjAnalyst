"""
Веб-приложение для анализа Excel, CSV и PDF файлов.
Позволяет загружать файлы, просматривать данные, анализировать и визуализировать их.
"""

from flask import Flask, render_template, request, jsonify
from werkzeug.exceptions import RequestEntityTooLarge
import os
import pandas as pd
import numpy as np
import json
from werkzeug.utils import secure_filename
import pdfplumber

# Импорт модуля Яндекс.GPT с обработкой ошибок
try:
    from yandex_gpt import init_yandex_gpt, get_yandex_analysis
    YANDEX_GPT_AVAILABLE = True
except ImportError as e:
    print(f"Предупреждение: модуль yandex_gpt не найден. Функция анализа через Яндекс.GPT будет недоступна. {e}")
    YANDEX_GPT_AVAILABLE = False
    init_yandex_gpt = None
    get_yandex_analysis = None
except Exception as e:
    print(f"Предупреждение: ошибка при импорте модуля yandex_gpt. {e}")
    YANDEX_GPT_AVAILABLE = False
    init_yandex_gpt = None
    get_yandex_analysis = None

# Импорт модуля ChatGPT с обработкой ошибок
try:
    from chatgpt_api import init_chatgpt, get_chatgpt_analysis, is_chatgpt_initialized
    CHATGPT_AVAILABLE = True
except ImportError as e:
    print(f"Предупреждение: модуль chatgpt_api не найден. Функция анализа через ChatGPT будет недоступна. {e}")
    CHATGPT_AVAILABLE = False
    init_chatgpt = None
    get_chatgpt_analysis = None
    is_chatgpt_initialized = None
except Exception as e:
    print(f"Предупреждение: ошибка при импорте модуля chatgpt_api. {e}")
    CHATGPT_AVAILABLE = False
    init_chatgpt = None
    get_chatgpt_analysis = None
    is_chatgpt_initialized = None

app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['MAX_CONTENT_LENGTH'] = 500 * 1024 * 1024  # 500MB max file size
app.config['SECRET_KEY'] = 'your-secret-key-here'

# Создаем папку для загрузок, если её нет
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

ALLOWED_EXTENSIONS = {'xlsx', 'xls', 'csv', 'pdf'}


def allowed_file(filename):
    """Проверяет, разрешено ли расширение файла"""
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def detect_delimiter(file_path, sample_size=1024):
    """Автоматически определяет разделитель в CSV файле"""
    import csv
    
    # Пробуем разные кодировки
    encodings = ['utf-8', 'cp1251', 'latin-1', 'iso-8859-1']
    sample = None
    
    for encoding in encodings:
        try:
            with open(file_path, 'r', encoding=encoding) as f:
                sample = f.read(sample_size)
            break
        except UnicodeDecodeError:
            continue
    
    if sample is None:
        # Если не удалось прочитать, пробуем с ошибками
        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            sample = f.read(sample_size)
    
    # Пробуем разные разделители
    delimiters = [',', ';', '\t', '|']
    best_delimiter = ','
    max_fields = 0
    
    for delimiter in delimiters:
        reader = csv.reader([sample], delimiter=delimiter)
        try:
            row = next(reader)
            if len(row) > max_fields:
                max_fields = len(row)
                best_delimiter = delimiter
        except:
            continue
    
    return best_delimiter


def detect_data_types(df):
    """Определяет типы данных для каждого столбца"""
    import warnings
    
    types = {}
    for col in df.columns:
        col_data = df[col].dropna()
        
        if len(col_data) == 0:
            types[col] = 'empty'
            continue
        
        # Проверяем, является ли столбец числовым
        if pd.api.types.is_numeric_dtype(df[col]):
            types[col] = 'numeric'
        # Проверяем, является ли столбец датой
        elif pd.api.types.is_datetime64_any_dtype(df[col]):
            types[col] = 'date'
        else:
            # Пробуем преобразовать в дату (подавляем warnings)
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    pd.to_datetime(col_data.head(10), errors='raise', infer_datetime_format=False)
                types[col] = 'date'
            except:
                types[col] = 'string'
    
    return types


def get_analytics(df):
    """Вычисляет базовую аналитику по данным"""
    analytics = {}
    
    def convert_to_native(value):
        """Конвертирует NumPy/Pandas типы в стандартные Python типы"""
        if pd.isna(value):
            return None
        if isinstance(value, (np.integer, np.int64, np.int32, np.int16, np.int8)):
            return int(value)
        if isinstance(value, (np.floating, np.float64, np.float32, np.float16)):
            return float(value)
        if hasattr(value, 'item'):
            return value.item()
        return value
    
    for col in df.columns:
        col_data = df[col].dropna()
        
        analytics[col] = {
            'unique_count': int(df[col].nunique()),
            'total_count': int(len(df[col])),
            'null_count': int(df[col].isna().sum()),
            'type': detect_data_types(df)[col]
        }
        
        # Если столбец числовой, добавляем сумму и другие статистики
        if pd.api.types.is_numeric_dtype(df[col]):
            analytics[col]['sum'] = convert_to_native(df[col].sum())
            analytics[col]['mean'] = convert_to_native(df[col].mean())
            analytics[col]['min'] = convert_to_native(df[col].min())
            analytics[col]['max'] = convert_to_native(df[col].max())
    
    return analytics


def suggest_charts(df, data_types):
    """Предлагает типы диаграмм на основе данных"""
    charts = []
    
    numeric_cols = [col for col, dtype in data_types.items() if dtype == 'numeric']
    date_cols = [col for col, dtype in data_types.items() if dtype == 'date']
    string_cols = [col for col, dtype in data_types.items() if dtype == 'string']
    
    # Bar chart: числовой столбец + категориальный (приоритет категориям)
    if numeric_cols and string_cols:
        # Создаем bar charts для всех подходящих комбинаций
        for str_col in string_cols:
            unique_count = df[str_col].nunique()
            # Ограничиваем количество категорий для читаемости
            if 2 <= unique_count <= 50:  # От 2 до 50 категорий
                for num_col in numeric_cols[:5]:  # Берем до 5 числовых столбцов
                    charts.append({
                        'type': 'bar',
                        'category': str_col,
                        'value': num_col,
                        'title': f'{num_col} по {str_col}'
                    })
    
    # Line chart: дата + числовое значение (только если нет bar charts или мало категорий)
    if date_cols and numeric_cols and len(charts) < 3:
        for date_col in date_cols[:1]:  # Берем первую дату
            for num_col in numeric_cols[:2]:  # Берем первые 2 числовых столбца
                charts.append({
                    'type': 'line',
                    'category': date_col,
                    'value': num_col,
                    'title': f'{num_col} по времени'
                })
    
    return charts


def extract_table_from_pdf(filepath, page_number=0):
    """
    Извлекает первую таблицу из PDF файла
    
    Args:
        filepath: Путь к PDF файлу
        page_number: Номер страницы (по умолчанию 0 - первая страница)
    
    Returns:
        pandas.DataFrame: DataFrame с данными таблицы
    """
    try:
        with pdfplumber.open(filepath) as pdf:
            # Проверяем, что страница существует
            if len(pdf.pages) == 0:
                raise ValueError('PDF файл не содержит страниц')
            
            if page_number >= len(pdf.pages):
                page_number = 0  # Используем первую страницу, если указанная не существует
            
            page = pdf.pages[page_number]
            
            # Ищем все таблицы на странице
            tables = page.extract_tables()
            
            if not tables or len(tables) == 0:
                raise ValueError('На странице не найдено таблиц')
            
            # Берем первую таблицу
            first_table = tables[0]
            
            if not first_table or len(first_table) == 0:
                raise ValueError('Первая таблица пуста')
            
            # Преобразуем таблицу в DataFrame
            # Первая строка - заголовки
            if len(first_table) > 1:
                headers = first_table[0]
                data = first_table[1:]
                
                # Очищаем заголовки от None и создаем уникальные имена колонок
                clean_headers = []
                for i, header in enumerate(headers):
                    if header is None or (isinstance(header, str) and header.strip() == ''):
                        clean_headers.append(f'Column_{i+1}')
                    else:
                        clean_headers.append(str(header).strip())
                
                # Убеждаемся, что все заголовки уникальны
                unique_headers = []
                header_counts = {}
                for header in clean_headers:
                    if header in header_counts:
                        header_counts[header] += 1
                        unique_headers.append(f"{header}_{header_counts[header]}")
                    else:
                        header_counts[header] = 0
                        unique_headers.append(header)
                
                # Создаем DataFrame
                df = pd.DataFrame(data, columns=unique_headers)
                
                # Удаляем полностью пустые строки
                df = df.dropna(how='all')
                
                # Удаляем полностью пустые столбцы
                df = df.dropna(axis=1, how='all')
                
                if len(df) == 0:
                    raise ValueError('Таблица не содержит данных')
                
                # Конвертируем типы данных - пытаемся преобразовать строки в числа
                for col in df.columns:
                    # Пропускаем полностью пустые столбцы
                    if df[col].isna().all():
                        continue
                    
                    # Пробуем преобразовать в числовой тип
                    try:
                        # Преобразуем в строку, удаляем пробелы, заменяем запятые на точки
                        # Удаляем нечисловые символы кроме точки, минуса и пробелов для тысяч
                        col_str = df[col].astype(str).str.strip()
                        
                        # Удаляем пробелы (разделители тысяч) и заменяем запятые на точки
                        col_cleaned = col_str.str.replace(' ', '').str.replace(',', '.')
                        
                        # Пробуем преобразовать в числовой тип
                        numeric_values = pd.to_numeric(col_cleaned, errors='coerce')
                        
                        # Если более 70% значений успешно преобразованы в числа, считаем столбец числовым
                        non_null_before = df[col].notna().sum()
                        if non_null_before > 0:
                            non_null_after = numeric_values.notna().sum()
                            conversion_rate = non_null_after / non_null_before
                            
                            if conversion_rate >= 0.7:
                                df[col] = numeric_values
                    except Exception:
                        # Если не удалось преобразовать, оставляем как есть
                        pass
                
                return df
            else:
                raise ValueError('Таблица содержит только заголовки, данных нет')
                
    except pdfplumber.PDFSyntaxError as e:
        raise ValueError(f'Ошибка чтения PDF файла: {str(e)}')
    except Exception as e:
        raise ValueError(f'Ошибка при извлечении таблицы из PDF: {str(e)}')


@app.errorhandler(RequestEntityTooLarge)
def handle_file_too_large(e):
    """Обработчик ошибки превышения размера файла"""
    return jsonify({'error': 'Файл слишком большой. Максимальный размер: 500MB'}), 413


@app.route('/')
def index():
    """Главная страница"""
    return render_template('index.html')


@app.route('/upload', methods=['POST'])
def upload_file():
    """Обработка загрузки файла"""
    if 'file' not in request.files:
        return jsonify({'error': 'Файл не найден'}), 400
    
    file = request.files['file']
    
    if file.filename == '':
        return jsonify({'error': 'Файл не выбран'}), 400
    
    if not allowed_file(file.filename):
        return jsonify({'error': 'Неподдерживаемый формат файла. Используйте .xlsx, .xls, .csv или .pdf'}), 400
    
    delimiter = None
    try:
        filename = secure_filename(file.filename)
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(filepath)
        
        # Читаем файл в зависимости от расширения
        if filename.endswith('.csv'):
            try:
                delimiter = detect_delimiter(filepath)
                # Пробуем разные кодировки для CSV
                encodings = ['utf-8', 'cp1251', 'latin-1', 'iso-8859-1']
                df = None
                last_error = None
                
                for encoding in encodings:
                    try:
                        # Пробуем с определенным разделителем
                        try:
                            df = pd.read_csv(filepath, sep=delimiter, encoding=encoding, 
                                            on_bad_lines='skip', low_memory=False)
                        except (TypeError, ValueError) as e:
                            # Для старых версий pandas без on_bad_lines
                            try:
                                df = pd.read_csv(filepath, sep=delimiter, encoding=encoding, 
                                                error_bad_lines=False, warn_bad_lines=False, low_memory=False)
                            except (TypeError, ValueError):
                                # Для самых новых версий pandas
                                df = pd.read_csv(filepath, sep=delimiter, encoding=encoding, 
                                                low_memory=False)
                        
                        if df is not None and len(df) > 0:
                            break
                    except UnicodeDecodeError as e:
                        last_error = e
                        continue
                    except Exception as e:
                        last_error = e
                        # Пробуем с автоматическим определением разделителя
                        try:
                            try:
                                df = pd.read_csv(filepath, encoding=encoding, 
                                                on_bad_lines='skip', low_memory=False)
                            except (TypeError, ValueError):
                                try:
                                    df = pd.read_csv(filepath, encoding=encoding, 
                                                    error_bad_lines=False, warn_bad_lines=False, low_memory=False)
                                except (TypeError, ValueError):
                                    df = pd.read_csv(filepath, encoding=encoding, low_memory=False)
                            if df is not None and len(df) > 0:
                                break
                        except:
                            continue
                
                if df is None or len(df) == 0:
                    # Если не удалось прочитать, пробуем с автоопределением
                    try:
                        try:
                            df = pd.read_csv(filepath, encoding='utf-8', 
                                            on_bad_lines='skip', low_memory=False)
                        except (TypeError, ValueError):
                            try:
                                df = pd.read_csv(filepath, encoding='utf-8', 
                                                error_bad_lines=False, warn_bad_lines=False, low_memory=False)
                            except (TypeError, ValueError):
                                df = pd.read_csv(filepath, encoding='utf-8', low_memory=False)
                    except Exception as e:
                        try:
                            try:
                                df = pd.read_csv(filepath, sep=None, engine='python', 
                                                encoding='utf-8', 
                                                on_bad_lines='skip', low_memory=False)
                            except (TypeError, ValueError):
                                try:
                                    df = pd.read_csv(filepath, sep=None, engine='python', 
                                                    encoding='utf-8', 
                                                    error_bad_lines=False, warn_bad_lines=False, low_memory=False)
                                except (TypeError, ValueError):
                                    df = pd.read_csv(filepath, sep=None, engine='python', 
                                                    encoding='utf-8', low_memory=False)
                        except Exception as e2:
                            return jsonify({'error': f'Не удалось прочитать CSV файл. Ошибка: {str(e2)}'}), 500
                
                if df is None or len(df) == 0:
                    return jsonify({'error': 'Файл пустой или не удалось распознать данные'}), 400
                    
            except Exception as e:
                return jsonify({'error': f'Ошибка при чтении CSV файла: {str(e)}'}), 500
        elif filename.endswith('.pdf'):
            try:
                df = extract_table_from_pdf(filepath, page_number=0)
            except ValueError as e:
                return jsonify({'error': str(e)}), 400
            except Exception as e:
                return jsonify({'error': f'Ошибка при чтении PDF файла: {str(e)}'}), 500
        else:
            try:
                df = pd.read_excel(filepath)
            except Exception as e:
                return jsonify({'error': f'Ошибка при чтении Excel файла: {str(e)}'}), 500
        
        if df is None or len(df) == 0:
            return jsonify({'error': 'Файл пустой'}), 400
        
        # Определяем типы данных
        data_types = detect_data_types(df)
        
        # Получаем аналитику
        analytics = get_analytics(df)
        
        # Предлагаем диаграммы
        charts = suggest_charts(df, data_types)
        
        # Конвертируем DataFrame в JSON (первые 100 строк)
        df_sample = df.head(100)
        # Конвертируем NumPy типы в стандартные Python типы
        data_json = df_sample.to_dict(orient='records')
        # Обрабатываем каждый словарь, конвертируя типы
        for record in data_json:
            for key, value in record.items():
                if pd.isna(value):
                    record[key] = None
                elif isinstance(value, (pd.Int64Dtype, pd.Int32Dtype, pd.Int16Dtype, pd.Int8Dtype)):
                    record[key] = int(value) if not pd.isna(value) else None
                elif isinstance(value, (pd.Float64Dtype, pd.Float32Dtype)):
                    record[key] = float(value) if not pd.isna(value) else None
                elif hasattr(value, 'item'):  # NumPy scalar types
                    record[key] = value.item()
                elif isinstance(value, (np.integer, np.int64, np.int32)):
                    record[key] = int(value)
                elif isinstance(value, (np.floating, np.float64, np.float32)):
                    record[key] = float(value)
                elif isinstance(value, pd.Timestamp):
                    record[key] = value.isoformat()
        
        columns = list(df.columns)
        
        # Сохраняем полный DataFrame для последующей загрузки
        full_data_path = os.path.join(app.config['UPLOAD_FOLDER'], f'{filename}_full.json')
        try:
            # Используем default_handler для конвертации типов
            df.to_json(full_data_path, orient='records', date_format='iso', force_ascii=False, 
                      default_handler=str)
        except Exception as e:
            # Если не удалось сохранить в JSON, используем pickle
            import pickle
            pickle_path = os.path.join(app.config['UPLOAD_FOLDER'], f'{filename}_full.pkl')
            df.to_pickle(pickle_path)
        
        return jsonify({
            'success': True,
            'filename': filename,
            'columns': columns,
            'data': data_json,
            'total_rows': int(len(df)),
            'analytics': analytics,
            'data_types': data_types,
            'suggested_charts': charts,
            'delimiter': delimiter if filename.endswith('.csv') else None
        })
    
    except Exception as e:
        import traceback
        error_details = traceback.format_exc()
        print(f"Ошибка при обработке файла: {error_details}")
        return jsonify({'error': f'Ошибка при обработке файла: {str(e)}'}), 500


@app.route('/load_more', methods=['POST'])
def load_more():
    """Загружает следующие N строк данных"""
    data = request.get_json()
    filename = data.get('filename')
    start_row = data.get('start_row', 0)
    rows_count = data.get('rows_count', 100)
    
    if not filename:
        return jsonify({'error': 'Имя файла не указано'}), 400
    
    try:
        full_data_path_json = os.path.join(app.config['UPLOAD_FOLDER'], f'{filename}_full.json')
        full_data_path_pkl = os.path.join(app.config['UPLOAD_FOLDER'], f'{filename}_full.pkl')
        
        # Пробуем загрузить из JSON или pickle
        df = None
        if os.path.exists(full_data_path_json):
            try:
                df = pd.read_json(full_data_path_json, orient='records')
            except Exception:
                # Если не удалось прочитать JSON, пробуем pickle
                if os.path.exists(full_data_path_pkl):
                    import pickle
                    df = pd.read_pickle(full_data_path_pkl)
        elif os.path.exists(full_data_path_pkl):
            import pickle
            df = pd.read_pickle(full_data_path_pkl)
        else:
            return jsonify({'error': 'Файл данных не найден'}), 404
        
        if df is None or len(df) == 0:
            return jsonify({'error': 'Файл данных пустой'}), 404
        
        # Берем нужный диапазон строк
        end_row = min(start_row + rows_count, len(df))
        df_slice = df.iloc[start_row:end_row]
        
        # Конвертируем в словарь и обрабатываем типы
        data_json = df_slice.to_dict(orient='records')
        # Конвертируем NumPy типы в стандартные Python типы
        for record in data_json:
            for key, value in record.items():
                if pd.isna(value):
                    record[key] = None
                elif hasattr(value, 'item'):  # NumPy scalar types
                    record[key] = value.item()
                elif isinstance(value, (np.integer, np.int64, np.int32, np.int16, np.int8)):
                    record[key] = int(value)
                elif isinstance(value, (np.floating, np.float64, np.float32, np.float16)):
                    record[key] = float(value)
                elif isinstance(value, pd.Timestamp):
                    record[key] = value.isoformat()
        
        return jsonify({
            'success': True,
            'data': data_json,
            'start_row': int(start_row),
            'end_row': int(end_row),
            'has_more': end_row < len(df)
        })
    
    except Exception as e:
        import traceback
        error_details = traceback.format_exc()
        print(f"Ошибка при загрузке данных: {error_details}")
        return jsonify({'error': f'Ошибка при загрузке данных: {str(e)}'}), 500


@app.route('/get_chart_data', methods=['POST'])
def get_chart_data():
    """Возвращает данные для построения диаграммы"""
    data = request.get_json()
    filename = data.get('filename')
    chart_type = data.get('chart_type')
    category_col = data.get('category')
    value_col = data.get('value')
    
    if not all([filename, chart_type, category_col, value_col]):
        return jsonify({'error': 'Недостаточно параметров'}), 400
    
    try:
        full_data_path_json = os.path.join(app.config['UPLOAD_FOLDER'], f'{filename}_full.json')
        full_data_path_pkl = os.path.join(app.config['UPLOAD_FOLDER'], f'{filename}_full.pkl')
        
        # Пробуем загрузить из JSON или pickle
        df = None
        if os.path.exists(full_data_path_json):
            try:
                df = pd.read_json(full_data_path_json, orient='records')
            except Exception:
                # Если не удалось прочитать JSON, пробуем pickle
                if os.path.exists(full_data_path_pkl):
                    import pickle
                    df = pd.read_pickle(full_data_path_pkl)
        elif os.path.exists(full_data_path_pkl):
            import pickle
            df = pd.read_pickle(full_data_path_pkl)
        else:
            return jsonify({'error': 'Файл данных не найден'}), 404
        
        if df is None or len(df) == 0:
            return jsonify({'error': 'Файл данных пустой'}), 404
        
        # Подготавливаем данные для диаграммы
        if chart_type == 'bar':
            # Группируем по категории и суммируем значения
            chart_data = df.groupby(category_col)[value_col].sum().reset_index()
            chart_data = chart_data.sort_values(by=value_col, ascending=False)
        elif chart_type == 'line':
            # Сортируем по категории (дате)
            chart_data = df[[category_col, value_col]].copy()
            chart_data = chart_data.sort_values(by=category_col)
            # Преобразуем дату в строку для JSON
            if pd.api.types.is_datetime64_any_dtype(chart_data[category_col]):
                chart_data[category_col] = chart_data[category_col].dt.strftime('%Y-%m-%d')
        else:
            return jsonify({'error': 'Неподдерживаемый тип диаграммы'}), 400
        
        # Конвертируем списки, заменяя NumPy типы на стандартные Python типы
        labels = chart_data[category_col].tolist()
        values = chart_data[value_col].tolist()
        
        # Конвертируем типы
        def convert_list(values_list):
            result = []
            for val in values_list:
                if pd.isna(val):
                    result.append(None)
                elif hasattr(val, 'item'):
                    result.append(val.item())
                elif isinstance(val, (np.integer, np.int64, np.int32, np.int16, np.int8)):
                    result.append(int(val))
                elif isinstance(val, (np.floating, np.float64, np.float32, np.float16)):
                    result.append(float(val))
                elif isinstance(val, pd.Timestamp):
                    result.append(val.isoformat())
                else:
                    result.append(val)
            return result
        
        labels = convert_list(labels)
        values = convert_list(values)
        
        return jsonify({
            'success': True,
            'labels': labels,
            'values': values
        })
    
    except Exception as e:
        return jsonify({'error': f'Ошибка при подготовке данных: {str(e)}'}), 500


@app.route('/analyze_ai', methods=['POST'])
def analyze_ai():
    """Отправляет первые 15 строк таблицы в LLM для анализа"""
    data = request.get_json()
    filename = data.get('filename')
    model_type = data.get('model', 'auto')  # 'yandex', 'chatgpt', или 'auto'
    
    if not filename:
        return jsonify({'error': 'Имя файла не указано'}), 400
    
    # Проверяем доступность моделей
    if model_type == 'yandex' and (not YANDEX_GPT_AVAILABLE or get_yandex_analysis is None):
        return jsonify({
            'error': 'Модуль Яндекс.GPT недоступен',
            'suggestion': 'Проверьте установку зависимостей и настройки YANDEX_FOLDER_ID и YANDEX_API_KEY в файле .env'
        }), 503
    
    if model_type == 'chatgpt':
        if not CHATGPT_AVAILABLE or get_chatgpt_analysis is None:
            return jsonify({
                'error': 'Модуль ChatGPT недоступен',
                'suggestion': 'Проверьте установку зависимостей (pip install openai) и настройки OPENAI_API_KEY в файле .env'
            }), 503
        # Проверяем, что клиент был успешно инициализирован
        if not (is_chatgpt_initialized and is_chatgpt_initialized()):
            return jsonify({
                'error': 'ChatGPT клиент не инициализирован',
                'suggestion': 'Проверьте настройки OPENAI_API_KEY в файле .env. Убедитесь, что ключ правильный и не содержит placeholder значений.'
            }), 503
    
    if model_type == 'auto':
        # Выбираем доступную модель (приоритет ChatGPT, затем YandexGPT)
        # Проверяем не только доступность модуля, но и успешность инициализации
        if CHATGPT_AVAILABLE and is_chatgpt_initialized and is_chatgpt_initialized():
            model_type = 'chatgpt'
        elif YANDEX_GPT_AVAILABLE and get_yandex_analysis:
            # Для Яндекс.GPT проверяем через попытку вызова (в get_yandex_analysis есть проверка)
            model_type = 'yandex'
        else:
            return jsonify({
                'error': 'Ни одна модель LLM недоступна',
                'suggestion': 'Проверьте настройки OPENAI_API_KEY или YANDEX_FOLDER_ID и YANDEX_API_KEY в файле .env'
            }), 503
    
    try:
        # Загружаем полный DataFrame
        full_data_path_json = os.path.join(app.config['UPLOAD_FOLDER'], f'{filename}_full.json')
        full_data_path_pkl = os.path.join(app.config['UPLOAD_FOLDER'], f'{filename}_full.pkl')
        
        df = None
        if os.path.exists(full_data_path_json):
            try:
                df = pd.read_json(full_data_path_json, orient='records')
            except Exception:
                if os.path.exists(full_data_path_pkl):
                    import pickle
                    df = pd.read_pickle(full_data_path_pkl)
        elif os.path.exists(full_data_path_pkl):
            import pickle
            df = pd.read_pickle(full_data_path_pkl)
        else:
            return jsonify({'error': 'Файл данных не найден'}), 404
        
        if df is None or len(df) == 0:
            return jsonify({'error': 'Файл данных пустой'}), 404
        
        # Берем первые 15 строк
        df_sample = df.head(15)
        
        # Форматируем данные как таблицу для отправки в GPT
        # Конвертируем в строку с табуляцией для читаемости
        table_lines = []
        
        # Заголовки
        headers = list(df_sample.columns)
        table_lines.append('\t'.join(str(h) for h in headers))
        
        # Данные
        for _, row in df_sample.iterrows():
            row_values = []
            for col in headers:
                value = row[col]
                if pd.isna(value):
                    row_values.append('')
                elif isinstance(value, (pd.Timestamp,)):
                    row_values.append(str(value))
                else:
                    row_values.append(str(value))
            table_lines.append('\t'.join(row_values))
        
        table_text = '\n'.join(table_lines)
        
        # Получаем анализ от выбранной модели
        try:
            if model_type == 'yandex':
                analysis = get_yandex_analysis(table_text)
                used_model = 'YandexGPT'
            elif model_type == 'chatgpt':
                analysis = get_chatgpt_analysis(table_text)
                used_model = 'ChatGPT'
            else:
                return jsonify({'error': f'Неизвестная модель: {model_type}'}), 400
            
            return jsonify({
                'success': True,
                'analysis': analysis,
                'model': used_model
            })
        except ValueError as e:
            # Ошибка конфигурации
            if model_type == 'yandex':
                suggestion = 'Проверьте настройки YANDEX_FOLDER_ID и YANDEX_API_KEY в файле .env'
            else:
                suggestion = 'Проверьте настройки OPENAI_API_KEY в файле .env'
            return jsonify({
                'error': str(e),
                'suggestion': suggestion
            }), 503
        except Exception as e:
            # Другие ошибки API
            return jsonify({
                'error': f'Ошибка при получении анализа от {model_type}: {str(e)}'
            }), 500
    
    except Exception as e:
        import traceback
        error_details = traceback.format_exc()
        print(f"Ошибка при анализе данных: {error_details}")
        return jsonify({'error': f'Ошибка при анализе данных: {str(e)}'}), 500


if __name__ == '__main__':
    # Инициализируем Яндекс.GPT при старте приложения
    if YANDEX_GPT_AVAILABLE and init_yandex_gpt:
        print("Инициализация Яндекс.GPT...")
        init_yandex_gpt()
    else:
        print("Яндекс.GPT недоступен.")
    
    # Инициализируем ChatGPT при старте приложения
    if CHATGPT_AVAILABLE and init_chatgpt:
        print("Инициализация ChatGPT...")
        chatgpt_init_result = init_chatgpt()
        if chatgpt_init_result:
            print("✓ ChatGPT успешно инициализирован")
        else:
            print("⚠ ChatGPT не инициализирован (проверьте OPENAI_API_KEY в .env)")
    else:
        print("ChatGPT недоступен.")
    
    # Проверяем, что хотя бы одна модель доступна
    if (not YANDEX_GPT_AVAILABLE or not init_yandex_gpt) and (not CHATGPT_AVAILABLE or not init_chatgpt):
        print("⚠ Предупреждение: ни одна модель LLM не доступна. Функция анализа будет отключена.")
    
    app.run(debug=True, host='0.0.0.0', port=5000)

