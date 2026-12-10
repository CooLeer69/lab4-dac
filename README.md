# ЛР № 4. Вариант 2 — DAC

Регистрация пользователей и дискреционная модель доступа.

Стек: React, Vite, TypeScript, FastAPI, SQLAlchemy,
PostgreSQL 16, Alembic, Argon2id, Docker Compose.

## Запуск

Требования: Docker Desktop, Docker Compose, Git.
Команды выполняются в PowerShell из корня проекта.

```powershell
# Проверка инструментов
docker --version
docker compose version
git --version

# Создание .env при первом запуске
if (-not (Test-Path .env)) {
    function New-HexSecret {
        $b = New-Object byte[] 32
        $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
        $rng.GetBytes($b)
        $rng.Dispose()
        return ([BitConverter]::ToString($b)).Replace('-','').ToLowerInvariant()
    }
    $dbPass = New-HexSecret
    $key = New-HexSecret
    (Get-Content .env.example -Raw).Replace('CHANGE_DB_PASSWORD',$dbPass).Replace('CHANGE_TO_RANDOM_HEX_64_CHARS',$key) | Set-Content .env -Encoding ASCII
}

# Сборка и запуск сервисов
docker compose up --build -d

# Проверка состояния контейнеров
docker compose ps

# Проверка backend и БД (ожидается {"status":"ok"})
curl.exe http://localhost:8000/api/health
```

- Регистрация и интерфейс: http://localhost:5173/register
- Swagger UI: http://localhost:8000/docs
- Health: http://localhost:8000/api/health

Миграция `alembic upgrade head` выполняется при запуске
backend. Существующий `.env` не перезаписывать.

## Структура проекта

| Путь | Назначение |
|---|---|
| `frontend/src/main.tsx` | Интерфейс регистрации, входа и DAC |
| `frontend/vite.config.js` | Прокси API |
| `backend/main.py` | API, JWT, хэширование, DAC, логи |
| `backend/db.py` | Модели и сессия БД |
| `backend/alembic/versions/0001_init.py` | Миграция |
| `backend/tests/test_api.py` | Автотесты |
| `frontend/Dockerfile`, `backend/Dockerfile` | Сборка образов |
| `docker-compose.yml` | Сервисы frontend, backend, db и том БД |
| `.env.example` | Шаблон конфигурации |

## API

| Метод | Маршрут | Назначение | Успех |
|---|---|---|---|
| GET | `/api/health` | Проверка БД | 200 |
| POST | `/api/register` | Регистрация | 201 |
| POST | `/api/login` | Получение JWT | 200 |
| POST | `/api/resources` | Создание ресурса | 201 |
| GET | `/api/resources/{rid}` | Чтение | 200 |
| PUT | `/api/resources/{rid}` | Изменение | 200 |
| DELETE | `/api/resources/{rid}` | Удаление | 200 |
| PUT | `/api/resources/{rid}/permissions` | Выдача прав владельцем | 200 |

400 — недопустимая операция;
401 — нет действительной аутентификации;
403 — нет права;
404 — объект не найден;
409 — логин занят;
422 — ошибка валидации.

Логин: 3–32 символа (A–Z, a–z, 0–9, ., _, -),
с учётом регистра.

Пароль: 8–128 символов, заглавная и строчная латинские
буквы, цифра и спецсимвол (не пробел).

## Проверка через UI

Создать пользователей `owner`, `reader`, `stranger`
с учебным паролем `LabTest!2026`.

| Действие | Ожидаемый код |
|---|---|
| Регистрация | 201 |
| Повторный логин | 409 |
| Слабый пароль или неверный логин | 422 |
| owner создаёт ресурс | 201 |
| owner выдаёт reader право чтения | 200 |
| reader читает ресурс | 200 |
| reader изменяет или удаляет ресурс без прав | 403 |
| stranger читает ресурс | 403 |
| reader выдаёт права | 403 |
| owner добавляет reader право изменения, reader изменяет ресурс | 200 |
| owner добавляет reader право удаления, reader удаляет ресурс | 200 |
| Чтение после удаления | 404 |

Использовать ID созданного ресурса.

Права `can_read`, `can_update`, `can_delete` независимы;
выдача заменяет прежний набор; все `false` отзывают доступ.
Владелец имеет все права.

## Проверка API через curl

Git Bash; для извлечения JWT и ID нужен Python 3 (`python`).
Используются отдельные учебные логины.

```bash
BASE=http://localhost:8000/api
SUFFIX=$(date +%s)
O=demo_owner_$SUFFIX
R=demo_reader_$SUFFIX
S=demo_stranger_$SUFFIX

# Регистрация
for name in "$O" "$R" "$S"; do
  curl -sS -X POST "$BASE/register" -H 'Content-Type: application/json' -d "{\"login\":\"$name\",\"password\":\"LabTest!2026\"}"
  echo
done

# Получение JWT
get_token() {
  curl -fsS -X POST "$BASE/login" -H 'Content-Type: application/json' -d "{\"login\":\"$1\",\"password\":\"LabTest!2026\"}" | python -c 'import json,sys; print(json.load(sys.stdin)["access_token"])'
}
OWNER=$(get_token "$O")
READER=$(get_token "$R")
STRANGER=$(get_token "$S")

# Создание ресурса и получение ID
RID=$(curl -fsS -X POST "$BASE/resources" -H "Authorization: Bearer $OWNER" -H 'Content-Type: application/json' -d '{"title":"Demo","content":"DAC test"}' | python -c 'import json,sys; print(json.load(sys.stdin)["id"])')

# Выдача права чтения (200)
curl -i -X PUT "$BASE/resources/$RID/permissions" -H "Authorization: Bearer $OWNER" -H 'Content-Type: application/json' -d "{\"login\":\"$R\",\"can_read\":true,\"can_update\":false,\"can_delete\":false}"

# Разрешённое чтение (200)
curl -i "$BASE/resources/$RID" -H "Authorization: Bearer $READER"

# Запрещённое чтение (403)
curl -i "$BASE/resources/$RID" -H "Authorization: Bearer $STRANGER"

# Изменение и удаление без прав (403)
curl -i -X PUT "$BASE/resources/$RID" -H "Authorization: Bearer $READER" -H 'Content-Type: application/json' -d '{"title":"New","content":"Changed"}'
curl -i -X DELETE "$BASE/resources/$RID" -H "Authorization: Bearer $READER"
```

## PostgreSQL и миграции

PowerShell:

```powershell
# Текущая ревизия миграции
docker compose exec backend alembic current

# Список таблиц и структура users
docker compose exec db psql -U labuser -d lab4 -c '\dt'
docker compose exec db psql -U labuser -d lab4 -c '\d users'

# Пользователи и формат хэшей
docker compose exec db psql -U labuser -d lab4 -c "SELECT id, login, left(password_hash, 9) AS scheme, length(password_hash) AS hash_length, created_at FROM users ORDER BY id;"

# Сравнение хэшей owner и reader при одинаковом пароле
docker compose exec db psql -U labuser -d lab4 -c "SELECT a.login,b.login,a.password_hash<>b.password_hash AS different_hashes FROM users a JOIN users b ON a.login='owner' AND b.login='reader';"

# Владельцы ресурсов
docker compose exec db psql -U labuser -d lab4 -c "SELECT r.id,r.title,u.login AS owner FROM resources r JOIN users u ON u.id=r.owner_id;"

# Назначенные права
docker compose exec db psql -U labuser -d lab4 -c "SELECT u.login,p.resource_id,p.can_read,p.can_update,p.can_delete FROM resource_permissions p JOIN users u ON u.id=p.user_id;"
```

Проверить таблицы ресурсов и прав до удаления
тестового ресурса.

## Логи и тесты

```powershell
# Журнал регистрации и контроля доступа
docker compose logs --tail 100 backend

# Автотесты регистрации и DAC
docker compose exec backend python -m pytest -v
```

События:

- registration_success
- registration_conflict
- validation_error
- access_denied
- permissions_changed

Ожидается `10 passed`; тесты используют отдельную
SQLite в памяти.

## Безопасность: что сделано

- Argon2id со случайной солью; time cost = 3,
  memory cost = 65536 КиБ, parallelism = 4.
- Уникальность логина в БД, серверная валидация,
  ORM SQLAlchemy.
- JWT HS256 с проверкой подписи и срока действия.
- Проверка владельца и отдельных прав на backend;
  запрет по умолчанию.
- Логи INFO и ERROR без исходных паролей.
- `.env` исключён из Git; порты frontend и backend
  доступны локально; порт БД не публикуется.

Учебный проект для локальной демонстрации.
Реальные пароли, JWT и секреты не публикуются.

## Управление контейнерами

```powershell
# Диагностика сервисов
docker compose ps -a
docker compose logs --tail 100 backend
docker compose logs --tail 50 db
docker compose logs --tail 50 frontend

# Остановка без удаления тома БД
docker compose down

# Повторный запуск
docker compose up -d
```

При изменении кода или зависимостей:
`docker compose up --build -d`.

## Git

```powershell
# Проверка ветки и истории
git status
git branch --show-current
git log --oneline --all --graph -10

# Сохранение изменений README в существующем репозитории
git add README.md
git commit -m "Update project documentation"
```

При настроенном удалённом репозитории: `git push`.
