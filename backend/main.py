# Стандартные библиотеки Python
import json
import logging
import os
import re

from datetime import datetime, timezone, timedelta

# Библиотеки для JWT и хэширования паролей
import jwt

from argon2 import PasswordHasher, Type
from argon2.exceptions import VerificationError

# Средства FastAPI
from fastapi import (
    FastAPI,
    Depends,
    HTTPException,
    Request,
)

from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from fastapi.security import (
    HTTPBearer,
    HTTPAuthorizationCredentials,
)

# Валидация входных данных
from pydantic import (
    BaseModel,
    Field,
    SecretStr,
    field_validator,
)

# Работа с базой данных
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

# ORM-модели и сессия базы данных
from db import User, Resource, Permission, get_db


# 1. НАСТРОЙКА БЕЗОПАСНОСТИ

# В приложении поддерживается только Argon2id
if os.environ.get("HASH_SCHEME", "argon2id") != "argon2id":
    raise RuntimeError("Only argon2id is supported")


# Секретный ключ для подписания JWT
KEY = os.environ["SECRET_KEY"]


# Запрет запуска с коротким или шаблонным ключом
if len(KEY) < 32 or KEY.startswith("CHANGE_"):
    raise RuntimeError(
        "Set a random SECRET_KEY (at least 32 characters)"
    )


# Создание объекта для хэширования паролей
ph = PasswordHasher(

    # Количество проходов алгоритма
    time_cost=int(
        os.getenv("ARGON2_TIME_COST", "3")
    ),

    # Объём используемой памяти в КиБ
    memory_cost=int(
        os.getenv("ARGON2_MEMORY_COST", "65536")
    ),

    # Степень параллелизма
    parallelism=int(
        os.getenv("ARGON2_PARALLELISM", "4")
    ),

    # Используемая разновидность Argon2
    type=Type.ID,
)


# 2. СТРУКТУРИРОВАННОЕ ЛОГИРОВАНИЕ

# Создание логгера приложения
logger = logging.getLogger("lab4")

# Минимальный уровень журналирования
logger.setLevel(logging.INFO)

# Вывод событий в стандартный поток
handler = logging.StreamHandler()

# Событие уже формируется в JSON,
# поэтому дополнительное оформление не требуется
handler.setFormatter(
    logging.Formatter("%(message)s")
)

logger.addHandler(handler)

# Предотвращение передачи событий
# родительским логгерам
logger.propagate = False


# Универсальная функция регистрации событий
def audit(event, level="INFO", **fields):

    logger.log(
        getattr(logging, level),

        json.dumps(
            {
                # Время события в UTC
                "time": datetime.now(
                    timezone.utc
                ).isoformat(),

                # Уровень важности события
                "level": level,

                # Название события
                "event": event,

                # Дополнительные параметры события
                **fields,
            },
            ensure_ascii=False,
        ),
    )


# 3. СОЗДАНИЕ FASTAPI-ПРИЛОЖЕНИЯ

app = FastAPI(
    title="Lab 4 | DAC",
    version="1.0",
    debug=False,
)


# Получение Bearer-токена из заголовка Authorization
bearer = HTTPBearer(auto_error=False)

# 4. МОДЕЛИ ВХОДНЫХ ДАННЫХ

# Модель данных для входа пользователя
class Credentials(BaseModel):

    login: str

    # SecretStr маскирует пароль при представлении
    # объекта модели, но не заменяет хэширование
    password: SecretStr


# Модель регистрации с дополнительной валидацией
class Registration(Credentials):

    # Проверка корректности логина
    @field_validator("login")
    @classmethod
    def valid_login(cls, v):

        # Разрешены:
        # латинские буквы, цифры, точка,
        # подчёркивание и дефис
        if not re.fullmatch(
            r"[A-Za-z0-9._-]{3,32}",
            v,
        ):
            raise ValueError(
                "Логин: 3–32 символа A–Z, "
                "a–z, 0–9, . _ -"
            )

        return v


    # Проверка сложности пароля
    @field_validator("password")
    @classmethod
    def strong_password(cls, v):

        # Получение исходной строки пароля
        p = v.get_secret_value()

        # Требования:
        # 8–128 символов;
        # минимум одна заглавная буква;
        # минимум одна строчная буква;
        # минимум одна цифра;
        # минимум один специальный символ.
        if not (
            8 <= len(p) <= 128
            and re.search(r"[A-Z]", p)
            and re.search(r"[a-z]", p)
            and re.search(r"[0-9]", p)
            and re.search(r"[^A-Za-z0-9\s]", p)
        ):
            raise ValueError(
                "Пароль: 8–128 символов, "
                "заглавная, строчная, цифра и спецсимвол"
            )

        return v


# Модель создания и изменения ресурса
class ResourceData(BaseModel):

    title: str = Field(
        min_length=1,
        max_length=120,
    )

    content: str = Field(
        max_length=10000,
    )


# Модель назначения прав доступа
class Grant(BaseModel):

    # Логин получателя разрешений
    login: str = Field(
        min_length=3,
        max_length=32,
    )

    # По умолчанию все права отсутствуют
    can_read: bool = False
    can_update: bool = False
    can_delete: bool = False


# 5. ОБРАБОТКА ОШИБОК ВАЛИДАЦИИ

@app.exception_handler(RequestValidationError)
async def validation_error(
    request: Request,
    exc: RequestValidationError,
):

    # Не включаем в журнал и ответ:
    # exc.body, исходные значения полей,
    # полный текст ошибок с входными данными.

    # Определяем поля с ошибками
    fields = {
        e["loc"][-1]
        for e in exc.errors()
        if e.get("loc")
    }

    # Записываем безопасное событие в журнал
    audit(
        "validation_error",
        "ERROR",
        path=request.url.path,
    )

    # Формируем понятное сообщение клиенту
    if "login" in fields:
        message = (
            "Логин: 3–32 символа, латиница, "
            "цифры, точка, _ или -"
        )

    elif "password" in fields:
        message = (
            "Пароль: 8–128 символов, "
            "заглавная, строчная, цифра и спецсимвол"
        )

    else:
        message = "Некорректные данные запроса"

    # HTTP 422 — ошибка валидации
    return JSONResponse(
        status_code=422,
        content={"detail": message},
    )


# 6. ПРОВЕРКА РАБОТОСПОСОБНОСТИ

@app.get("/api/health")
def health(
    db: Session = Depends(get_db),
):

    # Простой SQL-запрос для проверки базы данных
    db.execute(text("SELECT 1"))

    # Если запрос выполнен успешно,
    # сервер возвращает положительный статус
    return {"status": "ok"}


# 7. РЕГИСТРАЦИЯ ПОЛЬЗОВАТЕЛЯ

@app.post("/api/register", status_code=201)
def register(
    data: Registration,
    db: Session = Depends(get_db),
):

    # Проверяем, существует ли пользователь
    # с таким логином
    if db.scalar(
        select(User).where(
            User.login == data.login
        )
    ):

        audit(
            "registration_conflict",
            "INFO",
            login=data.login,
        )

        # HTTP 409 — конфликт
        raise HTTPException(
            409,
            "Логин уже занят",
        )

    # Создаём пользователя.
    # Пароль преобразуется в хэш Argon2id.
    # Случайная соль генерируется автоматически.
    user = User(
        login=data.login,
        password_hash=ph.hash(
            data.password.get_secret_value()
        ),
    )

    # Добавляем пользователя в сессию
    db.add(user)

    try:

        # Сохраняем изменения в базе данных
        db.commit()

    except IntegrityError:

        # Обрабатываем нарушение уникальности
        # при конкурентных попытках регистрации
        db.rollback()

        audit(
            "registration_conflict",
            "INFO",
            login=data.login,
        )

        raise HTTPException(
            409,
            "Логин уже занят",
        )

    # Записываем событие успешной регистрации
    # без исходного пароля
    audit(
        "registration_success",
        login=user.login,
        user_id=user.id,
    )

    # Возвращаем ответ со статусом HTTP 201
    return {
        "message": "user создан",
        "id": user.id,
        "login": user.login,
    }


# 8. АУТЕНТИФИКАЦИЯ ПОЛЬЗОВАТЕЛЯ

@app.post("/api/login")
def login(
    data: Credentials,
    db: Session = Depends(get_db),
):

    # Проверяем максимальную длину учётных данных
    if (
        len(data.password.get_secret_value()) > 128
        or len(data.login) > 32
    ):
        raise HTTPException(
            401,
            "Неверный логин или пароль",
        )

    # Поиск пользователя по логину
    user = db.scalar(
        select(User).where(
            User.login == data.login
        )
    )

    try:

        # Проверяем пароль относительно
        # сохранённого хэша Argon2id
        if user is None or not ph.verify(
            user.password_hash,
            data.password.get_secret_value(),
        ):
            raise HTTPException(
                401,
                "Неверный логин или пароль",
            )

    except VerificationError:

        raise HTTPException(
            401,
            "Неверный логин или пароль",
        )

    # Создаём подписанный JWT
    token = jwt.encode(
        {
            # Идентификатор пользователя
            "sub": str(user.id),

            # Срок действия токена — один час
            "exp": datetime.now(timezone.utc)
            + timedelta(hours=1),
        },

        # Секретный ключ
        KEY,

        # Алгоритм подписи
        algorithm="HS256",
    )

    # Передаём токен клиенту
    return {
        "access_token": token,
        "token_type": "bearer",
        "login": user.login,
    }


# 9. ПРОВЕРКА JWT

def current_user(
    auth: HTTPAuthorizationCredentials | None
    = Depends(bearer),

    db: Session = Depends(get_db),
):

    try:

        # Запрос без токена не допускается
        if auth is None:
            raise ValueError()

        # Проверка подписи JWT и срока действия
        payload = jwt.decode(
            auth.credentials,
            KEY,
            algorithms=["HS256"],
            options={
                "require": ["sub", "exp"]
            },
        )

        # Получение пользователя из базы данных
        user = db.get(
            User,
            int(payload["sub"]),
        )

        if user is None:
            raise ValueError()

        # Возвращаем аутентифицированного пользователя
        return user

    except (
        jwt.InvalidTokenError,
        ValueError,
        TypeError,
        KeyError,
    ):

        # HTTP 401 — отсутствует действительная
        # аутентификация
        raise HTTPException(
            401,
            "Требуется вход",
            headers={
                "WWW-Authenticate": "Bearer"
            },
        )


# 10. ПОЛУЧЕНИЕ РЕСУРСА

def resource(db, rid):

    # Поиск ресурса по идентификатору
    r = db.get(Resource, rid)

    # HTTP 404 — ресурс отсутствует
    if r is None:
        raise HTTPException(
            404,
            "Ресурс не найден",
        )

    return r


# 11. ПРОВЕРКА ДИСКРЕЦИОННЫХ РАЗРЕШЕНИЙ

def require(db, r, user, action):

    # Владелец имеет все права на свой ресурс
    if r.owner_id == user.id:
        return

    # Поиск записи разрешений по составному ключу:
    # идентификатор пользователя + ID ресурса
    p = db.get(
        Permission,
        (user.id, r.id),
    )

    # Формируем название требуемого разрешения:
    # read   -> can_read
    # update -> can_update
    # delete -> can_delete
    if not p or not getattr(
        p,
        "can_" + action,
    ):

        # Регистрируем отказ в доступе
        audit(
            "access_denied",
            user_id=user.id,
            resource_id=r.id,
            action=action,
        )

        # HTTP 403 — пользователь аутентифицирован,
        # но не имеет необходимого разрешения
        raise HTTPException(
            403,
            "Доступ запрещён: нет права " + action,
        )


# 12. ПРЕОБРАЗОВАНИЕ РЕСУРСА В JSON

def serialize(r):

    return {
        "id": r.id,
        "owner_id": r.owner_id,
        "title": r.title,
        "content": r.content,
    }


# 13. СОЗДАНИЕ РЕСУРСА

@app.post("/api/resources", status_code=201)
def create(
    data: ResourceData,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):

    # Владелец определяется сервером из JWT,
    # а не передаётся пользователем в теле запроса
    r = Resource(
        owner_id=user.id,
        title=data.title,
        content=data.content,
    )

    db.add(r)
    db.commit()

    # HTTP 201 — ресурс создан
    return serialize(r)


# 14. ЧТЕНИЕ РЕСУРСА

@app.get("/api/resources/{rid}")
def read(
    rid: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):

    # Получаем ресурс
    r = resource(db, rid)

    # Проверяем право чтения
    require(db, r, user, "read")

    # Возвращаем содержимое только после проверки
    return serialize(r)


# 15. ИЗМЕНЕНИЕ РЕСУРСА

@app.put("/api/resources/{rid}")
def update(
    rid: int,
    data: ResourceData,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):

    r = resource(db, rid)

    # Проверяем право изменения
    require(db, r, user, "update")

    # Изменяем название и содержимое
    r.title = data.title
    r.content = data.content

    # Сохраняем изменения
    db.commit()

    return serialize(r)


# 16. УДАЛЕНИЕ РЕСУРСА

@app.delete("/api/resources/{rid}")
def delete(
    rid: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):

    r = resource(db, rid)

    # Проверяем право удаления
    require(db, r, user, "delete")

    # Удаляем ресурс из базы данных
    db.delete(r)
    db.commit()

    return {
        "message": "Ресурс удалён"
    }


# 17. ВЫДАЧА И ИЗМЕНЕНИЕ ПРАВ ДОСТУПА


@app.put("/api/resources/{rid}/permissions")
def grant(
    rid: int,
    data: Grant,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):

    r = resource(db, rid)

    # Только владелец может управлять разрешениями
    if r.owner_id != user.id:
        raise HTTPException(
            403,
            "Только владелец может выдавать права",
        )

    # Находим пользователя — получателя прав
    target = db.scalar(
        select(User).where(
            User.login == data.login
        )
    )

    # Если получатель не существует
    if target is None:
        raise HTTPException(
            404,
            "Пользователь не найден",
        )

    # Владельцу не требуется выдавать права самому себе
    if target.id == user.id:
        raise HTTPException(
            400,
            "Владелец уже имеет все права",
        )

    # Проверяем наличие существующей записи разрешений
    p = db.get(
        Permission,
        (target.id, rid),
    )

    # Если запись отсутствует, создаём её
    if p is None:

        p = Permission(
            user_id=target.id,
            resource_id=rid,
        )

        db.add(p)

    # Устанавливаем конкретные права.
    # Значение False также позволяет отозвать право.
    p.can_read = data.can_read
    p.can_update = data.can_update
    p.can_delete = data.can_delete

    # Сохраняем изменения
    db.commit()

    # Регистрируем изменение разрешений
    audit(
        "permissions_changed",
        owner_id=user.id,
        user_id=target.id,
        resource_id=rid,
    )

    # Возвращаем фактически сохранённые права
    return {
        "message": "Права сохранены",
        "login": target.login,
        "resource_id": rid,
        "can_read": p.can_read,
        "can_update": p.can_update,
        "can_delete": p.can_delete,
    }
