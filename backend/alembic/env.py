# Импорт контекста Alembic
from alembic import context

# Импорт подключения к базе данных и ORM-моделей
from db import engine, Base


# Автономный режим:
# формирование SQL-команд без непосредственного
# подключения к базе данных
if context.is_offline_mode():

    context.configure(
        url=engine.url.render_as_string(
            hide_password=False
        ),

        # Метаданные таблиц SQLAlchemy
        target_metadata=Base.metadata,

        # Подстановка значений в генерируемый SQL
        literal_binds=True,
    )

    # Выполнение миграций в транзакции
    with context.begin_transaction():
        context.run_migrations()


# Обычный режим:
# непосредственное изменение базы данных
else:

    # Открываем соединение с базой данных
    with engine.connect() as conn:

        context.configure(
            connection=conn,
            target_metadata=Base.metadata,
        )

        # Выполняем миграции в транзакции
        with context.begin_transaction():
            context.run_migrations()
