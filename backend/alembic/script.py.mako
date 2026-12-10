"""${message}"""

# Средства изменения структуры базы данных
from alembic import op

# Типы данных SQLAlchemy
import sqlalchemy as sa

# Дополнительные импорты
${imports if imports else ""}


# Идентификатор текущей миграции
revision = ${repr(up_revision)}

# Идентификатор предыдущей миграции
down_revision = ${repr(down_revision)}

# Метки веток миграций
branch_labels = ${repr(branch_labels)}

# Зависимости миграции
depends_on = ${repr(depends_on)}


# Применение миграции
def upgrade():
    ${upgrades if upgrades else "pass"}


# Отмена миграции
def downgrade():
    ${downgrades if downgrades else "pass"}
