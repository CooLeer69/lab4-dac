import os

# Настройки тестового окружения по умолчанию.
# Уже установленные переменные не перезаписываются.
os.environ.setdefault(
    "DATABASE_URL",
    "sqlite://",
)

os.environ.setdefault(
    "SECRET_KEY",
    "test-only-secret-key-not-for-deployment",
)

# Библиотека тестирования
import pytest

# HTTP-клиент для проверки FastAPI
from fastapi.testclient import TestClient

# Средства работы с базой данных
from sqlalchemy import create_engine, select, event
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

# Модели и зависимости приложения
from db import Base, User, get_db
from main import app, ph


# ПОДГОТОВКА ТЕСТОВОГО ОКРУЖЕНИЯ

@pytest.fixture
def api():

    # Создаём отдельную базу SQLite в оперативной памяти.
    # Рабочая база PostgreSQL не используется тестами.
    engine = create_engine(
        "sqlite://",
        connect_args={
            "check_same_thread": False
        },
        poolclass=StaticPool,
    )


    # Включаем поддержку внешних ключей SQLite
    @event.listens_for(engine, "connect")
    def fk(conn, record):
        conn.execute(
            "PRAGMA foreign_keys=ON"
        )


    # Создаём необходимые таблицы
    Base.metadata.create_all(engine)


    # Подменяем зависимость подключения к базе данных
    def override():

        with Session(engine) as db:
            yield db


    # Теперь запросы приложения будут обращаться
    # к отдельной тестовой базе данных
    app.dependency_overrides[get_db] = override


    # Создаём тестовый HTTP-клиент
    with TestClient(app) as c:
        yield c, engine


    # После теста удаляем подмену зависимости
    app.dependency_overrides.clear()

    # Освобождаем подключение
    engine.dispose()


# Учебный пароль для тестов.
# Не используется как секрет промышленной системы.
PWD = "LabTest!2026"


# ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ

# Регистрация пользователя
def reg(c, name, password=PWD):

    return c.post(
        "/api/register",
        json={
            "login": name,
            "password": password,
        },
    )


# Регистрация и вход с получением JWT
def auth(c, name):

    # Проверяем успешную регистрацию
    assert reg(c, name).status_code == 201

    # Выполняем вход
    response = c.post(
        "/api/login",
        json={
            "login": name,
            "password": PWD,
        },
    )

    assert response.status_code == 200

    # Формируем заголовок аутентификации
    return {
        "Authorization":
            "Bearer " + response.json()["access_token"]
    }


# Подготовка трёх пользователей и одного ресурса
def setup(c):

    # Владелец ресурса
    owner = auth(c, "owner")

    # Пользователь, которому будут выдавать права
    reader = auth(c, "reader")

    # Пользователь без разрешений
    stranger = auth(c, "stranger")

    # Создание ресурса владельцем
    r = c.post(
        "/api/resources",
        headers=owner,
        json={
            "title": "DAC",
            "content": "demo",
        },
    )

    assert r.status_code == 201

    # Возвращаем адрес ресурса и заголовки пользователей
    return (
        f"/api/resources/{r.json()['id']}",
        owner,
        reader,
        stranger,
    )


# ТЕСТ 1. УСПЕШНАЯ РЕГИСТРАЦИЯ

def test_registration(api):

    c, e = api

    # Регистрируем пользователя
    r = reg(c, "owner")

    # Проверяем успешный статус
    assert r.status_code == 201

    # Пароль не должен содержаться в ответе
    assert "password" not in str(r.json())

    # Проверяем запись в базе данных
    with Session(e) as db:

        u = db.scalar(
            select(User).where(
                User.login == "owner"
            )
        )

        # Проверяем использование Argon2id
        # и соответствие хэша исходному паролю
        assert (
            u.password_hash.startswith("$argon2id$")
            and ph.verify(u.password_hash, PWD)
        )


# ТЕСТ 2. ПОВТОРНАЯ РЕГИСТРАЦИЯ

def test_duplicate(api):

    c, _ = api

    # Первая регистрация проходит успешно
    assert reg(c, "owner").status_code == 201

    # Повторный логин должен вызвать конфликт
    assert reg(c, "owner").status_code == 409


# ТЕСТ 3. СЛАБЫЙ ПАРОЛЬ

def test_weak_password(api):

    c, _ = api

    # Пароль не соответствует требованиям
    r = reg(c, "owner", "weak")

    # Ожидается ошибка валидации
    assert r.status_code == 422

    # Исходный пароль не должен попасть в ответ
    assert "weak" not in r.text


# ТЕСТ 4. НЕКОРРЕКТНЫЙ ЛОГИН

def test_invalid_login(api):

    c, _ = api

    # Логин содержит запрещённый пробел
    assert reg(
        c,
        "bad login",
    ).status_code == 422


# ТЕСТ 5. РАЗРЕШЁННОЕ ЧТЕНИЕ РЕСУРСА

def test_granted_read(api):

    c, _ = api

    path, owner, reader, _ = setup(c)

    # Владелец выдаёт право чтения
    assert c.put(
        path + "/permissions",
        headers=owner,
        json={
            "login": "reader",
            "can_read": True,
        },
    ).status_code == 200

    # Проверяем, что reader получает содержимое
    assert c.get(
        path,
        headers=reader,
    ).json()["content"] == "demo"


# ТЕСТ 6. ЗАПРЕЩЁННОЕ ЧТЕНИЕ РЕСУРСА

def test_denied_read(api):

    c, _ = api

    path, _, _, stranger = setup(c)

    # stranger не имеет разрешений
    r = c.get(
        path,
        headers=stranger,
    )

    # Проверяем отказ в доступе
    assert r.status_code == 403

    # Содержимое ресурса не должно быть раскрыто
    assert "content" not in r.json()


# ТЕСТ 7. НЕЗАВИСИМОСТЬ ПРАВ

def test_read_does_not_grant_update_or_delete(api):

    c, _ = api

    path, owner, reader, _ = setup(c)

    # Владелец разрешает только чтение
    c.put(
        path + "/permissions",
        headers=owner,
        json={
            "login": "reader",
            "can_read": True,
        },
    )

    # Проверяем запрет изменения
    assert c.put(
        path,
        headers=reader,
        json={
            "title": "X",
            "content": "X",
        },
    ).status_code == 403

    # Проверяем запрет удаления
    assert c.delete(
        path,
        headers=reader,
    ).status_code == 403


# ТЕСТ 8. ЗАПРЕТ ВЫДАЧИ ПРАВ НЕВЛАДЕЛЬЦЕМ

def test_non_owner_cannot_grant(api):

    c, _ = api

    path, _, reader, _ = setup(c)

    # reader пытается самостоятельно назначить права
    assert c.put(
        path + "/permissions",
        headers=reader,
        json={
            "login": "reader",
            "can_read": True,
        },
    ).status_code == 403


# ТЕСТ 9. ИЗМЕНЕНИЕ, ОТЗЫВ ПРАВ И УДАЛЕНИЕ

def test_update_delete_and_revoke(api):

    c, _ = api

    path, owner, reader, _ = setup(c)

    # Владелец разрешает чтение и изменение
    assert c.put(
        path + "/permissions",
        headers=owner,
        json={
            "login": "reader",
            "can_read": True,
            "can_update": True,
        },
    ).status_code == 200


    # reader изменяет содержимое
    assert c.put(
        path,
        headers=reader,
        json={
            "title": "DAC",
            "content": "changed",
        },
    ).status_code == 200


    # Владелец проверяет изменённое содержимое
    assert c.get(
        path,
        headers=owner,
    ).json()["content"] == "changed"


    # Владелец заменяет набор разрешений.
    # Теперь reader может только удалять ресурс.
    # Остальные права получают False.
    assert c.put(
        path + "/permissions",
        headers=owner,
        json={
            "login": "reader",
            "can_delete": True,
        },
    ).status_code == 200


    # Чтение после отзыва права запрещено
    assert c.get(
        path,
        headers=reader,
    ).status_code == 403


    # Удаление разрешено
    assert c.delete(
        path,
        headers=reader,
    ).status_code == 200


    # Удалённый ресурс больше не существует
    assert c.get(
        path,
        headers=owner,
    ).status_code == 404


# ТЕСТ 10. ЗАПРОС БЕЗ АУТЕНТИФИКАЦИИ

def test_unauthenticated(api):

    c, _ = api

    path, _, _, _ = setup(c)

    # Запрос выполняется без JWT
    assert c.get(
        path,
    ).status_code == 401
