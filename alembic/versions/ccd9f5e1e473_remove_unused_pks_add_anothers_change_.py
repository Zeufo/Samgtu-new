"""remove unused PKs, add anothers, change name from last_time_active to the registration_time

Revision ID: ccd9f5e1e473
Revises: baa81d5aa2b3
Create Date: 2026-12-11 21:27:19.646699

"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "ccd9f5e1e473"
down_revision: Union[str, Sequence[str], None] = "baa81d5aa2b3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Старый FK (в т.ч. NOT VALID) мешает менять типы и удалять UNIQUE на group_id.
    op.execute("""
        DO $$
        DECLARE r record;
        BEGIN
            FOR r IN
                SELECT conname
                FROM pg_constraint
                WHERE conrelid = 'users'::regclass
                  AND confrelid = 'all_groups'::regclass
                  AND contype = 'f'
            LOOP
                EXECUTE format('ALTER TABLE users DROP CONSTRAINT %I', r.conname);
            END LOOP;
        END $$;
    """)

    # 1. Чистим возможные дубли в schedule, пока ещё есть db_id
    op.execute("""
        DELETE FROM schedule a
        USING schedule b
        WHERE a.week_num = b.week_num
          AND a.group_id = b.group_id
          AND a.db_id < b.db_id;
    """)

    # 2. Снимаем старые UNIQUE-ограничения (теперь они станут PK)
    op.drop_constraint("all_groups_group_id_key", "all_groups", type_="unique")
    op.drop_constraint("users_user_id_key", "users", type_="unique")

    # 3. Меняем тип group_id с BIGINT на Integer (без autoincrement)
    op.alter_column(
        "all_groups",
        "group_id",
        existing_type=sa.BIGINT(),
        type_=sa.Integer(),
        existing_nullable=False,
        autoincrement=False,
    )
    op.alter_column(
        "users", "group_id", existing_type=sa.BIGINT(), type_=sa.Integer(), existing_nullable=False
    )

    # 3.1. user_id — Telegram id, гарантируем BIGINT (в Integer такие id не влезают)
    op.alter_column(
        "users",
        "user_id",
        existing_type=sa.Integer(),
        type_=sa.BigInteger(),
        existing_nullable=False,
    )

    # 4. Удаляем старые колонки db_id (вместе с ними в Postgres удалятся старые *_pkey) и in_use
    op.drop_column("all_groups", "db_id")
    op.drop_column("all_groups", "in_use")
    op.drop_column("schedule", "db_id")
    op.drop_column("users", "db_id")

    # 5. Создаём новые Primary Key (в schedule — week_num ПЕРВЫЙ!)
    op.create_primary_key("pk_all_groups", "all_groups", ["group_id"])
    op.create_primary_key("pk_users", "users", ["user_id"])
    op.create_primary_key("pk_schedule", "schedule", ["week_num", "group_id"])

    # 6. Переименовываем колонку в users с сохранением всех данных
    op.alter_column(
        "users",
        "last_time_active",
        new_column_name="registration_time",
        existing_type=sa.String(),
        existing_nullable=False,
    )

    # 7. Создаём ForeignKey с явным именем
    op.create_foreign_key(
        "fk_users_group_id_all_groups", "users", "all_groups", ["group_id"], ["group_id"]
    )


def downgrade() -> None:
    # user_id намеренно остаётся BIGINT: Telegram id может переполнить Integer.
    # 1. Удаляем внешний ключ по его имени
    op.drop_constraint("fk_users_group_id_all_groups", "users", type_="foreignkey")

    # 2. Возвращаем UNIQUE-ограничения на user_id и group_id
    op.create_unique_constraint("users_user_id_key", "users", ["user_id"])
    op.create_unique_constraint("all_groups_group_id_key", "all_groups", ["group_id"])

    # 3. Переименовываем registration_time обратно в last_time_active
    op.alter_column(
        "users",
        "registration_time",
        new_column_name="last_time_active",
        existing_type=sa.String(),
        existing_nullable=False,
    )

    # 4. Снимаем новые Primary Key
    op.drop_constraint("pk_schedule", "schedule", type_="primary")
    op.drop_constraint("pk_users", "users", type_="primary")
    op.drop_constraint("pk_all_groups", "all_groups", type_="primary")

    # 5. Возвращаем db_id как настоящий SERIAL PRIMARY KEY
    #    (создаст *_db_id_seq, *_pkey и сам пронумерует существующие строки)
    op.execute("ALTER TABLE users ADD COLUMN db_id SERIAL PRIMARY KEY;")
    op.execute("ALTER TABLE schedule ADD COLUMN db_id SERIAL PRIMARY KEY;")
    op.execute("ALTER TABLE all_groups ADD COLUMN db_id SERIAL PRIMARY KEY;")

    # 6. Возвращаем колонку in_use (с временным дефолтом, чтобы не упало на непустой таблице, и сразу убираем дефолт)
    op.add_column(
        "all_groups",
        sa.Column("in_use", sa.BOOLEAN(), server_default=sa.text("true"), nullable=False),
    )
    op.alter_column("all_groups", "in_use", server_default=None)

    # 7. Возвращаем тип BIGINT для group_id
    op.alter_column(
        "users",
        "group_id",
        existing_type=sa.Integer(),
        type_=sa.BIGINT(),
        existing_nullable=False,
    )
    op.alter_column(
        "all_groups",
        "group_id",
        existing_type=sa.Integer(),
        type_=sa.BIGINT(),
        existing_nullable=False,
        autoincrement=False,
    )
