# Импорт переменных окружения
import os

# Типы данных и средства SQLAlchemy
from sqlalchemy import (
    create_engine,
    ForeignKey,
    String,
    Text,
    Boolean,
    DateTime,
    func,
)

from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    mapped_column,
    sessionmaker,
)


# Базовый класс для всех ORM-моделей
class Base(DeclarativeBase):
    pass


# Таблица зарегистрированных пользователей
class User(Base):

    __tablename__ = "users"

    # Уникальный идентификатор пользователя
    id: Mapped[int] = mapped_column(primary_key=True)

    # Уникальный логин, максимум 32 символа
    login: Mapped[str] = mapped_column(
        String(32),
        unique=True,
    )

    # Хэш пароля, а не исходный пароль
    password_hash: Mapped[str] = mapped_column(Text)

    # Дата и время регистрации
    created_at = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


# Таблица защищаемых ресурсов
class Resource(Base):

    __tablename__ = "resources"

    # Уникальный идентификатор ресурса
    id: Mapped[int] = mapped_column(primary_key=True)

    # Идентификатор владельца ресурса
    owner_id: Mapped[int] = mapped_column(
        ForeignKey(
            "users.id",
            ondelete="CASCADE",
        )
    )

    # Название ресурса
    title: Mapped[str] = mapped_column(String(120))

    # Содержимое ресурса
    content: Mapped[str] = mapped_column(Text)


# Таблица дискреционных разрешений
class Permission(Base):

    __tablename__ = "resource_permissions"

    # Идентификатор пользователя, которому выданы права
    user_id: Mapped[int] = mapped_column(
        ForeignKey(
            "users.id",
            ondelete="CASCADE",
        ),
        primary_key=True,
    )

    # Идентификатор защищаемого ресурса
    resource_id: Mapped[int] = mapped_column(
        ForeignKey(
            "resources.id",
            ondelete="CASCADE",
        ),
        primary_key=True,
    )

    # Разрешение чтения
    can_read: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
    )

    # Разрешение изменения
    can_update: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
    )

    # Разрешение удаления
    can_delete: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
    )


# Создание подключения к базе данных
engine = create_engine(
    os.environ["DATABASE_URL"],

    # Проверка соединения перед его использованием
    pool_pre_ping=True,

    # Скрытие значений параметров SQL-запросов
    # в диагностическом выводе SQLAlchemy
    hide_parameters=True,
)


# Фабрика сессий базы данных
SessionLocal = sessionmaker(
    bind=engine,
    expire_on_commit=False,
)


# Получение сессии для обработки HTTP-запроса
def get_db():

    # Сессия автоматически закрывается
    # после завершения обработки запроса
    with SessionLocal() as db:
        yield db
