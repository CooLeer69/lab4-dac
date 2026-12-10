# Базовый образ Node.js 22 на основе Alpine Linux
FROM node:22-alpine

# Рабочая директория внутри контейнера
WORKDIR /app

# Копирование списка зависимостей
COPY package.json .

# Установка JavaScript-библиотек
RUN npm install --no-audit --no-fund

# Копирование исходного кода
COPY . .

# Проверка TypeScript и сборка приложения
RUN npm run build

# Запуск сервера Vite
CMD ["npm", "run", "dev"]
