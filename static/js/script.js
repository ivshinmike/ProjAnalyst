// Глобальные переменные
let currentData = null;
let currentFilename = null;
let currentStartRow = 0;
let charts = {};

// Инициализация
document.addEventListener('DOMContentLoaded', function() {
    // Проверяем загрузку Chart.js
    if (typeof Chart === 'undefined') {
        console.warn('Chart.js не загружен. Диаграммы будут недоступны.');
        // Можно показать предупреждение пользователю
        const chartsSection = document.getElementById('chartsSection');
        if (chartsSection) {
            chartsSection.innerHTML = '<p style="color: red;">Chart.js не загружен. Проверьте подключение к интернету.</p>';
        }
    }
    
    const fileInput = document.getElementById('fileInput');
    const loadMoreBtn = document.getElementById('loadMoreBtn');
    
    fileInput.addEventListener('change', handleFileUpload);
    loadMoreBtn.addEventListener('click', loadMoreRows);
    
    const chartSelect = document.getElementById('chartSelect');
    if (chartSelect) {
        chartSelect.addEventListener('change', handleChartSelection);
    }
    
    // Обработчик кнопки скачивания PDF
    const downloadPdfBtn = document.getElementById('downloadPdfBtn');
    if (downloadPdfBtn) {
        downloadPdfBtn.addEventListener('click', generatePDF);
    }
});

// Обработка загрузки файла
async function handleFileUpload(event) {
    const file = event.target.files[0];
    if (!file) return;
    
    const fileName = document.getElementById('fileName');
    fileName.textContent = `Загружается: ${file.name}...`;
    
    const formData = new FormData();
    formData.append('file', file);
    
    try {
        const response = await fetch('/upload', {
            method: 'POST',
            body: formData
        });
        
        if (!response.ok) {
            const errorText = await response.text();
            let errorMsg = 'Ошибка при загрузке файла';
            try {
                const errorJson = JSON.parse(errorText);
                errorMsg = errorJson.error || errorMsg;
            } catch (e) {
                errorMsg = errorText || errorMsg;
            }
            alert('Ошибка: ' + errorMsg);
            fileName.textContent = '';
            console.error('Ошибка загрузки:', errorMsg);
            return;
        }
        
        const result = await response.json();
        
        if (result.error) {
            alert('Ошибка: ' + result.error);
            fileName.textContent = '';
            console.error('Ошибка в ответе:', result.error);
            return;
        }
        
        // Сохраняем данные
        currentData = result;
        currentFilename = result.filename;
        currentStartRow = result.data.length;
        
        // Отображаем имя файла
        fileName.textContent = `Загружен: ${file.name}`;
        
        // Показываем секции
        document.getElementById('dataSection').style.display = 'block';
        document.getElementById('analyticsSection').style.display = 'block';
        document.getElementById('chartsSection').style.display = 'block';
        document.getElementById('aiSection').style.display = 'block';
        
        // Отображаем данные
        displayTable(result.data, result.columns);
        
        // Отображаем аналитику
        displayAnalytics(result.analytics);
        
        // Настраиваем диаграммы
        setupCharts(result.suggested_charts);
        
        // Обновляем информацию о строках
        updateRowsInfo(0, result.data.length, result.total_rows);
        
        // Показываем кнопку экспорта PDF после завершения анализа
        document.getElementById('exportSection').style.display = 'block';
        
        // Запрашиваем анализ от нейросети (выполняем асинхронно, не блокируя основной поток)
        requestAIAnalysis(result.filename).catch(error => {
            console.error('Ошибка при запросе анализа от нейросети:', error);
            // Секция уже видима, ошибка будет отображена внутри
        });
        
    } catch (error) {
        console.error('Ошибка при загрузке файла:', error);
        alert('Ошибка при загрузке файла: ' + error.message);
        fileName.textContent = '';
    }
}

// Отображение таблицы
function displayTable(data, columns) {
    const tableHead = document.getElementById('tableHead');
    const tableBody = document.getElementById('tableBody');
    
    // Очищаем таблицу
    tableHead.innerHTML = '';
    tableBody.innerHTML = '';
    
    // Создаем заголовки
    const headerRow = document.createElement('tr');
    columns.forEach(col => {
        const th = document.createElement('th');
        th.textContent = col;
        headerRow.appendChild(th);
    });
    tableHead.appendChild(headerRow);
    
    // Создаем строки данных
    data.forEach(row => {
        const tr = document.createElement('tr');
        columns.forEach(col => {
            const td = document.createElement('td');
            let value = row[col];
            
            // Форматируем значения
            if (value === null || value === undefined) {
                value = '';
            } else if (typeof value === 'number') {
                // Форматируем числа
                if (Number.isInteger(value)) {
                    value = value.toLocaleString('ru-RU');
                } else {
                    value = value.toLocaleString('ru-RU', { maximumFractionDigits: 2 });
                }
            } else if (typeof value === 'string' && value.length > 50) {
                value = value.substring(0, 50) + '...';
            }
            
            td.textContent = value;
            tr.appendChild(td);
        });
        tableBody.appendChild(tr);
    });
}

// Загрузка дополнительных строк
async function loadMoreRows() {
    if (!currentFilename) return;
    
    const loadMoreBtn = document.getElementById('loadMoreBtn');
    loadMoreBtn.disabled = true;
    loadMoreBtn.textContent = 'Загрузка...';
    
    try {
        const response = await fetch('/load_more', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                filename: currentFilename,
                start_row: currentStartRow,
                rows_count: 100
            })
        });
        
        const result = await response.json();
        
        if (result.error) {
            alert('Ошибка: ' + result.error);
            return;
        }
        
        // Добавляем новые строки в таблицу
        const tableBody = document.getElementById('tableBody');
        const columns = currentData.columns;
        
        result.data.forEach(row => {
            const tr = document.createElement('tr');
            columns.forEach(col => {
                const td = document.createElement('td');
                let value = row[col];
                
                if (value === null || value === undefined) {
                    value = '';
                } else if (typeof value === 'number') {
                    if (Number.isInteger(value)) {
                        value = value.toLocaleString('ru-RU');
                    } else {
                        value = value.toLocaleString('ru-RU', { maximumFractionDigits: 2 });
                    }
                } else if (typeof value === 'string' && value.length > 50) {
                    value = value.substring(0, 50) + '...';
                }
                
                td.textContent = value;
                tr.appendChild(td);
            });
            tableBody.appendChild(tr);
        });
        
        currentStartRow = result.end_row;
        updateRowsInfo(0, result.end_row, currentData.total_rows);
        
        // Отключаем кнопку, если больше нет данных
        if (!result.has_more) {
            loadMoreBtn.disabled = true;
            loadMoreBtn.textContent = 'Все данные загружены';
        } else {
            loadMoreBtn.disabled = false;
            loadMoreBtn.textContent = 'Показать ещё 100 строк';
        }
        
    } catch (error) {
        console.error('Ошибка при загрузке данных:', error);
        alert('Ошибка при загрузке данных: ' + error.message);
    } finally {
        if (loadMoreBtn.textContent === 'Загрузка...') {
            loadMoreBtn.disabled = false;
            loadMoreBtn.textContent = 'Показать ещё 100 строк';
        }
    }
}

// Обновление информации о строках
function updateRowsInfo(start, end, total) {
    const rowsInfo = document.getElementById('rowsInfo');
    rowsInfo.textContent = `Показано строк: ${start + 1}-${end} из ${total}`;
}

// Отображение аналитики
function displayAnalytics(analytics) {
    const analyticsContent = document.getElementById('analyticsContent');
    analyticsContent.innerHTML = '';
    
    Object.keys(analytics).forEach(column => {
        const stats = analytics[column];
        const card = document.createElement('div');
        card.className = 'analytics-card';
        
        let html = `<h3>${column}</h3>`;
        html += `<div class="analytics-item"><span class="analytics-label">Тип:</span><span class="analytics-value">${getTypeName(stats.type)}</span></div>`;
        html += `<div class="analytics-item"><span class="analytics-label">Уникальных значений:</span><span class="analytics-value">${stats.unique_count}</span></div>`;
        html += `<div class="analytics-item"><span class="analytics-label">Всего записей:</span><span class="analytics-value">${stats.total_count}</span></div>`;
        html += `<div class="analytics-item"><span class="analytics-label">Пустых значений:</span><span class="analytics-value">${stats.null_count}</span></div>`;
        
        if (stats.sum !== undefined) {
            html += `<div class="analytics-item"><span class="analytics-label">Сумма:</span><span class="analytics-value">${formatNumber(stats.sum)}</span></div>`;
        }
        if (stats.mean !== undefined) {
            html += `<div class="analytics-item"><span class="analytics-label">Среднее:</span><span class="analytics-value">${formatNumber(stats.mean)}</span></div>`;
        }
        if (stats.min !== undefined) {
            html += `<div class="analytics-item"><span class="analytics-label">Минимум:</span><span class="analytics-value">${formatNumber(stats.min)}</span></div>`;
        }
        if (stats.max !== undefined) {
            html += `<div class="analytics-item"><span class="analytics-label">Максимум:</span><span class="analytics-value">${formatNumber(stats.max)}</span></div>`;
        }
        
        card.innerHTML = html;
        analyticsContent.appendChild(card);
    });
}

// Форматирование чисел
function formatNumber(num) {
    if (Number.isInteger(num)) {
        return num.toLocaleString('ru-RU');
    }
    return num.toLocaleString('ru-RU', { maximumFractionDigits: 2 });
}

// Получение названия типа
function getTypeName(type) {
    const typeNames = {
        'numeric': 'Число',
        'date': 'Дата',
        'string': 'Строка',
        'empty': 'Пусто'
    };
    return typeNames[type] || type;
}

// Запрос анализа от нейросети
async function requestAIAnalysis(filename) {
    console.log('Запрос анализа от нейросети для файла:', filename);
    
    const aiSection = document.getElementById('aiSection');
    
    if (!aiSection) {
        console.error('Элемент aiSection не найден');
        return;
    }
    
    // Убеждаемся, что секция видима
    aiSection.style.display = 'block';
    console.log('Секция aiSection сделана видимой');
    
    const aiPlaceholder = aiSection.querySelector('.ai-placeholder');
    
    if (!aiPlaceholder) {
        console.error('Элемент .ai-placeholder не найден');
        return;
    }
    
    // Показываем индикатор загрузки
    aiPlaceholder.innerHTML = '<div style="text-align: center; padding: 20px;"><span style="font-size: 18px;">⏳</span><br>Загрузка анализа от нейросети...</div>';
    console.log('Индикатор загрузки установлен');
    
    try {
        const response = await fetch('/analyze_ai', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                filename: filename,
                model: 'auto'  // 'auto', 'yandex', или 'chatgpt'
            })
        });
        
        if (!response.ok) {
            const errorText = await response.text();
            let errorMsg = 'Ошибка при получении анализа';
            try {
                const errorJson = JSON.parse(errorText);
                errorMsg = errorJson.error || errorMsg;
            } catch (e) {
                errorMsg = errorText || errorMsg;
            }
            
            // Убеждаемся, что секция видима
            if (aiSection) {
                aiSection.style.display = 'block';
            }
            // Показываем сообщение об ошибке
            if (aiPlaceholder) {
                aiPlaceholder.innerHTML = `<div style="color: #d32f2f; padding: 20px;">
                    <strong>Ошибка:</strong> ${escapeHtml(errorMsg)}<br>
                    <small>Проверьте настройки LLM (OPENAI_API_KEY или YANDEX_FOLDER_ID/YANDEX_API_KEY) в файле .env или обратитесь к администратору.</small>
                </div>`;
            }
            console.error('Ошибка при получении анализа:', errorMsg);
            return;
        }
        
        const result = await response.json();
        
        if (result.error) {
            // Убеждаемся, что секция видима
            if (aiSection) {
                aiSection.style.display = 'block';
            }
            if (aiPlaceholder) {
                aiPlaceholder.innerHTML = `<div style="color: #d32f2f; padding: 20px;">
                    <strong>Ошибка:</strong> ${escapeHtml(result.error)}
                    ${result.suggestion ? `<br><small>${escapeHtml(result.suggestion)}</small>` : ''}
                </div>`;
            }
            console.error('Ошибка в ответе:', result.error);
            return;
        }
        
        if (result.success && result.analysis) {
            // Отображаем анализ от нейросети
            displayAIAnalysis(result.analysis, result.model);
        } else {
            // Убеждаемся, что секция видима
            if (aiSection) {
                aiSection.style.display = 'block';
            }
            if (aiPlaceholder) {
                aiPlaceholder.innerHTML = '<div style="color: #d32f2f; padding: 20px;">Не удалось получить анализ. Попробуйте перезагрузить страницу.</div>';
            }
        }
        
    } catch (error) {
        console.error('Ошибка при запросе анализа:', error);
        // Убеждаемся, что секция видима, даже если произошла ошибка
        if (aiSection) {
            aiSection.style.display = 'block';
        }
        if (aiPlaceholder) {
            aiPlaceholder.innerHTML = `<div style="color: #d32f2f; padding: 20px;">
                <strong>Ошибка:</strong> ${escapeHtml(error.message)}<br>
                <small>Убедитесь, что сервер запущен и LLM (ChatGPT или Яндекс.GPT) настроен правильно.</small>
            </div>`;
        }
    }
}

// Отображение анализа от нейросети
function displayAIAnalysis(analysis, modelName = null) {
    const aiSection = document.getElementById('aiSection');
    const aiPlaceholder = aiSection.querySelector('.ai-placeholder');
    
    if (!aiPlaceholder) {
        console.error('Элемент .ai-placeholder не найден');
        return;
    }
    
    // Форматируем текст, заменяя переносы строк на <br>
    const formattedAnalysis = escapeHtml(analysis).replace(/\n/g, '<br>');
    
    // Добавляем информацию о модели, если она указана
    const modelInfo = modelName ? `<div style="margin-bottom: 10px; padding: 8px; background-color: #e8f0f8; border-left: 4px solid #0066cc; color: #666; font-size: 0.9em;">
        <strong>Модель:</strong> ${escapeHtml(modelName)}
    </div>` : '';
    
    aiPlaceholder.innerHTML = `${modelInfo}<div style="padding: 20px; line-height: 1.6; white-space: pre-wrap;">
        ${formattedAnalysis}
    </div>`;
}

// Настройка диаграмм
function setupCharts(suggestedCharts) {
    const chartSelect = document.getElementById('chartSelect');
    chartSelect.innerHTML = '<option value="">-- Выберите диаграмму --</option>';
    
    if (!suggestedCharts || suggestedCharts.length === 0) {
        chartSelect.innerHTML += '<option value="" disabled>Нет доступных диаграмм</option>';
        return;
    }
    
    suggestedCharts.forEach((chart, index) => {
        const option = document.createElement('option');
        option.value = index;
        option.textContent = chart.title;
        chartSelect.appendChild(option);
    });
    
    // Сохраняем предложенные диаграммы
    window.suggestedCharts = suggestedCharts;
}

// Обработка выбора диаграммы
async function handleChartSelection(event) {
    const chartIndex = event.target.value;
    if (!chartIndex || !window.suggestedCharts) return;
    
    const chart = window.suggestedCharts[parseInt(chartIndex)];
    if (!chart) return;
    
    // Удаляем предыдущую диаграмму того же типа
    if (charts[chart.type]) {
        charts[chart.type].destroy();
    }
    
    try {
        // Загружаем данные для диаграммы
        const response = await fetch('/get_chart_data', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                filename: currentFilename,
                chart_type: chart.type,
                category: chart.category,
                value: chart.value
            })
        });
        
        if (!response.ok) {
            const errorText = await response.text();
            let errorMsg = 'Ошибка при загрузке данных для диаграммы';
            try {
                const errorJson = JSON.parse(errorText);
                errorMsg = errorJson.error || errorMsg;
            } catch (e) {
                errorMsg = errorText || errorMsg;
            }
            alert('Ошибка: ' + errorMsg);
            console.error('Ошибка HTTP:', response.status, errorMsg);
            return;
        }
        
        const result = await response.json();
        
        if (result.error) {
            alert('Ошибка: ' + result.error);
            console.error('Ошибка в ответе:', result.error);
            return;
        }
        
        if (!result.labels || !result.values) {
            alert('Ошибка: неверный формат данных для диаграммы');
            console.error('Неверный формат данных:', result);
            return;
        }
        
        // Проверяем, что Chart.js загружен
        if (typeof Chart === 'undefined') {
            alert('Ошибка: Chart.js не загружен. Проверьте подключение к интернету.');
            console.error('Chart.js не найден в глобальной области видимости');
            return;
        }
        
        // Создаем контейнер для диаграммы
        const chartsContainer = document.getElementById('chartsContainer');
        if (!chartsContainer) {
            console.error('Контейнер для диаграмм не найден');
            alert('Ошибка: контейнер для диаграмм не найден');
            return;
        }
        
        const chartId = `chart-${chart.type}-${Date.now()}`;
        
        // Удаляем старые диаграммы
        chartsContainer.innerHTML = '';
        
        const chartWrapper = document.createElement('div');
        chartWrapper.className = 'chart-wrapper';
        chartWrapper.innerHTML = `
            <div class="chart-title">${chart.title}</div>
            <div class="chart-canvas">
                <canvas id="${chartId}"></canvas>
            </div>
        `;
        chartsContainer.appendChild(chartWrapper);
        
        // Получаем элемент canvas
        const canvasElement = document.getElementById(chartId);
        if (!canvasElement) {
            console.error('Элемент canvas не найден:', chartId);
            alert('Ошибка: не удалось создать элемент для диаграммы');
            return;
        }
        
        // Создаем диаграмму
        const ctx = canvasElement.getContext('2d');
        if (!ctx) {
            console.error('Не удалось получить контекст canvas');
            alert('Ошибка: не удалось получить контекст для рисования');
            return;
        }
        
        const chartConfig = {
            type: chart.type === 'bar' ? 'bar' : 'line',
            data: {
                labels: result.labels,
                datasets: [{
                    label: chart.value,
                    data: result.values,
                    backgroundColor: chart.type === 'bar' ? 'rgba(0, 102, 204, 0.6)' : 'rgba(0, 102, 204, 0.2)',
                    borderColor: 'rgba(0, 102, 204, 1)',
                    borderWidth: 2,
                    fill: chart.type === 'line'
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {
                        display: true,
                        position: 'top'
                    }
                },
                scales: chart.type === 'bar' ? {
                    y: {
                        beginAtZero: true
                    }
                } : {
                    y: {
                        beginAtZero: false
                    }
                }
            }
        };
        
        try {
            charts[chart.type] = new Chart(ctx, chartConfig);
        } catch (error) {
            console.error('Ошибка при создании диаграммы:', error);
            alert('Ошибка при создании диаграммы: ' + error.message);
        }
        
    } catch (error) {
        console.error('Ошибка при создании диаграммы:', error);
        alert('Ошибка при создании диаграммы: ' + error.message);
    }
}

// Генерация PDF отчёта
async function generatePDF() {
    const downloadPdfBtn = document.getElementById('downloadPdfBtn');
    const pdfLoading = document.getElementById('pdfLoading');
    
    // Показываем индикатор загрузки
    downloadPdfBtn.style.display = 'none';
    pdfLoading.style.display = 'flex';
    
    try {
        // Проверяем наличие html2pdf
        if (typeof html2pdf === 'undefined') {
            throw new Error('Библиотека html2pdf не загружена');
        }
        
        // Заголовок отчёта
        const reportDate = new Date().toLocaleDateString('ru-RU', {
            year: 'numeric',
            month: 'long',
            day: 'numeric'
        });
        
        // Создаём контейнер для PDF
        const pdfContainer = document.createElement('div');
        pdfContainer.id = 'pdfContainer';
        pdfContainer.style.cssText = 'width: 210mm; padding: 20mm; background: white; font-family: Georgia, "Times New Roman", serif; color: #333;';
        document.body.appendChild(pdfContainer);
        
        // Формируем имя файла без расширения для отображения
        let displayFilename = currentFilename || 'Неизвестный файл';
        if (currentFilename) {
            const parts = currentFilename.split('.');
            if (parts.length > 1) {
                parts.pop(); // Убираем расширение
                displayFilename = parts.join('.');
            }
        }
        
        let pdfHTML = `
            <div style="text-align: center; margin-bottom: 30px; border-bottom: 3px solid #0066cc; padding-bottom: 20px;">
                <h1 style="color: #0066cc; font-size: 28px; margin-bottom: 10px;">Анализатор данных</h1>
                <p style="color: #666; font-size: 14px;">Отчёт от ${reportDate}</p>
                <p style="color: #666; font-size: 14px; margin-top: 5px;">Файл: ${escapeHtml(displayFilename)}</p>
            </div>
        `;
        
        // Таблица данных
        const dataSection = document.getElementById('dataSection');
        if (dataSection && dataSection.style.display !== 'none') {
            const table = document.getElementById('dataTable');
            if (table) {
                pdfHTML += '<div style="margin-bottom: 30px;">';
                pdfHTML += '<h2 style="color: #0066cc; font-size: 20px; margin-bottom: 15px; border-bottom: 2px solid #0066cc; padding-bottom: 8px;">Данные</h2>';
                
                // Клонируем таблицу и стилизуем для PDF
                const tableClone = table.cloneNode(true);
                const tableHTML = tableClone.outerHTML
                    .replace(/style="[^"]*"/g, '')
                    .replace(/<table/g, '<table style="width: 100%; border-collapse: collapse; font-size: 10px; margin-bottom: 20px;"')
                    .replace(/<th/g, '<th style="padding: 8px; background-color: #0066cc; color: white; border: 1px solid #0052a3; text-align: left; font-weight: bold;"')
                    .replace(/<td/g, '<td style="padding: 6px; border: 1px solid #e0e0e0;"');
                
                pdfHTML += '<div style="overflow-x: auto;">' + tableHTML + '</div>';
                pdfHTML += '</div>';
            }
        }
        
        // Аналитика
        const analyticsSection = document.getElementById('analyticsSection');
        if (analyticsSection && analyticsSection.style.display !== 'none') {
            const analyticsContent = document.getElementById('analyticsContent');
            if (analyticsContent) {
                pdfHTML += '<div style="margin-bottom: 30px; page-break-inside: avoid;">';
                pdfHTML += '<h2 style="color: #0066cc; font-size: 20px; margin-bottom: 15px; border-bottom: 2px solid #0066cc; padding-bottom: 8px;">Базовая аналитика</h2>';
                
                // Клонируем контент аналитики
                const analyticsClone = analyticsContent.cloneNode(true);
                const analyticsHTML = analyticsClone.innerHTML
                    .replace(/style="[^"]*"/g, '')
                    .replace(/<div class="analytics-card"/g, '<div style="padding: 15px; background-color: #f8f9fa; border: 1px solid #e0e0e0; border-radius: 5px; border-left: 4px solid #0066cc; margin-bottom: 15px;"')
                    .replace(/<h3/g, '<h3 style="color: #0066cc; margin-bottom: 10px; font-size: 16px;"')
                    .replace(/<div class="analytics-item"/g, '<div style="margin-bottom: 8px; padding: 5px 0; border-bottom: 1px solid #e0e0e0;"')
                    .replace(/<span class="analytics-label"/g, '<span style="font-weight: bold; color: #333; margin-right: 10px;"')
                    .replace(/<span class="analytics-value"/g, '<span style="color: #666;"');
                
                pdfHTML += '<div>' + analyticsHTML + '</div>';
                pdfHTML += '</div>';
            }
        }
        
        // Диаграммы
        const chartsSection = document.getElementById('chartsSection');
        if (chartsSection && chartsSection.style.display !== 'none') {
            const chartsContainer = document.getElementById('chartsContainer');
            if (chartsContainer) {
                const chartCanvases = chartsContainer.querySelectorAll('canvas');
                if (chartCanvases.length > 0) {
                    pdfHTML += '<div style="margin-bottom: 30px;">';
                    pdfHTML += '<h2 style="color: #0066cc; font-size: 20px; margin-bottom: 15px; border-bottom: 2px solid #0066cc; padding-bottom: 8px;">Визуализация</h2>';
                    
                    // Конвертируем каждый canvas в изображение
                    for (let i = 0; i < chartCanvases.length; i++) {
                        const canvas = chartCanvases[i];
                        const chartWrapper = canvas.closest('.chart-wrapper');
                        const chartTitle = chartWrapper ? chartWrapper.querySelector('.chart-title') : null;
                        
                        try {
                            const imageData = canvas.toDataURL('image/png');
                            const titleText = chartTitle ? chartTitle.textContent : `Диаграмма ${i + 1}`;
                            
                            pdfHTML += `
                                <div style="margin-bottom: 25px; page-break-inside: avoid;">
                                    <h3 style="color: #0066cc; font-size: 16px; margin-bottom: 10px; text-align: center;">${escapeHtml(titleText)}</h3>
                                    <div style="text-align: center;">
                                        <img src="${imageData}" style="max-width: 100%; height: auto;" />
                                    </div>
                                </div>
                            `;
                        } catch (error) {
                            console.error('Ошибка при конвертации диаграммы:', error);
                        }
                    }
                    
                    pdfHTML += '</div>';
                }
            }
        }
        
        // Анализ от нейросети
        const aiSection = document.getElementById('aiSection');
        if (aiSection && aiSection.style.display !== 'none') {
            const aiPlaceholder = aiSection.querySelector('.ai-placeholder');
            let aiContent = 'Анализ недоступен';
            
            if (aiPlaceholder) {
                // Извлекаем текст из элемента, убирая HTML разметку
                const aiDiv = aiPlaceholder.querySelector('div');
                if (aiDiv) {
                    aiContent = aiDiv.textContent || aiDiv.innerText || 'Анализ недоступен';
                } else {
                    aiContent = aiPlaceholder.textContent || aiPlaceholder.innerText || 'Анализ недоступен';
                }
            }
            
            pdfHTML += '<div style="margin-bottom: 30px; page-break-inside: avoid;">';
            pdfHTML += '<h2 style="color: #0066cc; font-size: 20px; margin-bottom: 15px; border-bottom: 2px solid #0066cc; padding-bottom: 8px;">Анализ от нейросети</h2>';
            pdfHTML += '<div style="padding: 20px; background-color: #f8f9fa; border: 1px solid #e0e0e0; border-radius: 5px; color: #666; white-space: pre-wrap; line-height: 1.6;">';
            pdfHTML += escapeHtml(aiContent);
            pdfHTML += '</div>';
            pdfHTML += '</div>';
        }
        
        // Вставляем HTML в контейнер
        pdfContainer.innerHTML = pdfHTML;
        
        // Ждем, пока контент отрендерится
        await new Promise(resolve => setTimeout(resolve, 500));
        
        // Формируем имя файла без расширения исходного файла
        let baseName = 'data';
        if (currentFilename) {
            // Убираем расширение из имени файла
            const parts = currentFilename.split('.');
            if (parts.length > 1) {
                parts.pop(); // Удаляем последнюю часть (расширение)
            }
            baseName = parts.join('.');
            // Удаляем недопустимые символы для имени файла
            baseName = baseName.replace(/[<>:"/\\|?*\x00-\x1f]/g, '_').trim();
            // Ограничиваем длину имени файла
            if (baseName.length > 50) {
                baseName = baseName.substring(0, 50);
            }
        }
        
        const dateStr = new Date().toISOString().split('T')[0];
        let pdfFilename = `report_${baseName}_${dateStr}`;
        // Гарантируем, что расширение .pdf есть
        if (!pdfFilename.toLowerCase().endsWith('.pdf')) {
            pdfFilename += '.pdf';
        }
        
        console.log('Генерация PDF с именем файла:', pdfFilename);
        
        // Настройки для html2pdf
        const opt = {
            margin: 10,
            filename: pdfFilename,
            image: { type: 'png', quality: 0.98 },
            html2canvas: { 
                scale: 2,
                useCORS: true,
                logging: false,
                backgroundColor: '#ffffff'
            },
            jsPDF: { 
                unit: 'mm', 
                format: 'a4', 
                orientation: 'portrait' 
            },
            pagebreak: { mode: ['avoid-all', 'css', 'legacy'] }
        };
        
        // Генерируем и скачиваем PDF
        console.log('Начинаем генерацию PDF...', opt);
        const pdfPromise = html2pdf().set(opt).from(pdfContainer).save();
        await pdfPromise;
        console.log('PDF успешно сгенерирован');
        
        // Удаляем контейнер
        document.body.removeChild(pdfContainer);
        
    } catch (error) {
        console.error('Ошибка при генерации PDF:', error);
        alert('Ошибка при генерации PDF: ' + error.message);
    } finally {
        // Скрываем индикатор загрузки и показываем кнопку
        pdfLoading.style.display = 'none';
        downloadPdfBtn.style.display = 'inline-flex';
    }
}

// Функция для экранирования HTML
function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

