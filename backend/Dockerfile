# Базовый образ с Python 3.12
FROM python:3.12-slim

# Рабочая папка приложения внутри контейнера
WORKDIR /app

# Копирование списка зависимостей
COPY requirements.txt .

# Установка необходимых Python-библиотек
RUN pip install --no-cache-dir -r requirements.txt

# Копирование исходного кода
COPY . .
