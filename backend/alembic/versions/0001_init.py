"""Initial DAC schema."""

from alembic import op
import sqlalchemy as sa


# Идентификатор миграции
revision = "0001"

# Предыдущая миграция отсутствует,
# поскольку данная миграция является первой
down_revision = None

branch_labels = None
depends_on = None


# Применение миграции
def upgrade():
    # 1. СОЗДАНИЕ ТАБЛИЦЫ USERS

    op.create_table(
        "users",

        # Первичный ключ
        sa.Column(
            "id",
            sa.Integer,
            primary_key=True,
        ),

        # Логин пользователя
        sa.Column(
            "login",
            sa.String(32),
            nullable=False,
        ),

        # Хэш пароля
        sa.Column(
            "password_hash",
            sa.Text,
            nullable=False,
        ),

        # Дата создания учётной записи
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),

        # Запрет повторяющихся логинов
        sa.UniqueConstraint(
            "login",
            name="uq_users_login",
        ),
    )


    # 2. СОЗДАНИЕ ТАБЛИЦЫ RESOURCES

    op.create_table(
        "resources",

        # Первичный ключ ресурса
        sa.Column(
            "id",
            sa.Integer,
            primary_key=True,
        ),

        # Внешний ключ владельца
        sa.Column(
            "owner_id",
            sa.Integer,
            sa.ForeignKey(
                "users.id",
                ondelete="CASCADE",
            ),
            nullable=False,
        ),

        # Название ресурса
        sa.Column(
            "title",
            sa.String(120),
            nullable=False,
        ),

        # Содержимое ресурса
        sa.Column(
            "content",
            sa.Text,
            nullable=False,
        ),
    )


    # 3. СОЗДАНИЕ ТАБЛИЦЫ RESOURCE_PERMISSIONS

    op.create_table(
        "resource_permissions",

        # Пользователь, которому назначены права
        sa.Column(
            "user_id",
            sa.Integer,
            sa.ForeignKey(
                "users.id",
                ondelete="CASCADE",
            ),
            primary_key=True,
        ),

        # Ресурс, на который назначены права
        sa.Column(
            "resource_id",
            sa.Integer,
            sa.ForeignKey(
                "resources.id",
                ondelete="CASCADE",
            ),
            primary_key=True,
        ),

        # Право чтения
        sa.Column(
            "can_read",
            sa.Boolean,
            nullable=False,
        ),

        # Право изменения
        sa.Column(
            "can_update",
            sa.Boolean,
            nullable=False,
        ),

        # Право удаления
        sa.Column(
            "can_delete",
            sa.Boolean,
            nullable=False,
        ),
    )


# Отмена миграции
def downgrade():

    # Удаляем таблицы в обратном порядке,
    # учитывая зависимости внешних ключей
    op.drop_table("resource_permissions")
    op.drop_table("resources")
    op.drop_table("users")
