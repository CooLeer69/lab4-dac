// Импорт функции настройки Vite
import { defineConfig } from "vite";

// Экспорт конфигурации сервера
export default defineConfig({
    server: {
        // Порт клиентской части
        port: 5173,
        // Не выбирать другой порт автоматически,
        // если указанный порт уже занят
        strictPort: true,
        // Настройка проксирования API
        proxy: {
            // Все запросы, начинающиеся с /api,
            // перенаправляются на backend
            "/api": {
                // Адрес backend из окружения Docker.
                // При его отсутствии используется localhost.
                target:
                    process.env.API_TARGET
                    || "http://127.0.0.1:8000",
                // Изменение заголовка Host
                // в соответствии с целевым сервером
                changeOrigin: true,
            },
        },
    },
});
