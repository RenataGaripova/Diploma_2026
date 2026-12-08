"""
Company isolation in the database itself.

Django has no composite foreign keys, so CompanyScopedMixin.clean() was the
only guard: a plain save() could link, for example, a warehouse of company A
with a product of company B. Here PostgreSQL gets:

- composite foreign keys (x_id, company_id) -> parent(id, company_id) for
  every link to an object that belongs to a company. The parents have
  UniqueConstraint(id, company) declared in their Meta.
- a trigger for the columns that may point to the platform admin (he has no
  company, so a composite key can not match him): the user must have no
  company or the row's company.

NULL in an optional column skips the check (MATCH SIMPLE), as intended.
SQLite (quick local runs) is skipped: the rules live in PostgreSQL only.
"""

# Django modules
from django.db import migrations

# child table, column, parent table
COMPOSITE_LINKS = (
    ("users_customuser", "warehouse_id", "companies_warehouse"),
    ("users_invitation", "warehouse_id", "companies_warehouse"),
    ("users_invitation", "accepted_user_id", "users_customuser"),
    ("products_product", "category_id", "products_category"),
    ("products_product", "created_by_id", "users_customuser"),
    ("inventory_stock", "product_id", "products_product"),
    ("inventory_stock", "warehouse_id", "companies_warehouse"),
    ("inventory_stockmovement", "product_id", "products_product"),
    ("inventory_stockmovement", "warehouse_id", "companies_warehouse"),
    ("inventory_stockmovement", "reservation_id", "reservations_reservation"),
    ("inventory_stockmovement", "created_by_id", "users_customuser"),
    ("reservations_reservation", "product_id", "products_product"),
    ("reservations_reservation", "source_warehouse_id", "companies_warehouse"),
    (
        "reservations_reservation",
        "destination_warehouse_id",
        "companies_warehouse",
    ),
    ("reservations_reservation", "requested_by_id", "users_customuser"),
    ("reservations_reservation", "reviewed_by_id", "users_customuser"),
    ("reservations_reservation", "shipped_by_id", "users_customuser"),
    ("reservations_reservation", "received_by_id", "users_customuser"),
    ("reservations_reservation", "closed_by_id", "users_customuser"),
    ("purchases_purchaserequest", "product_id", "products_product"),
    (
        "purchases_purchaserequest",
        "destination_warehouse_id",
        "companies_warehouse",
    ),
    ("purchases_purchaserequest", "requested_by_id", "users_customuser"),
    ("purchases_purchaserequest", "reviewed_by_id", "users_customuser"),
    ("notifications_notification", "user_id", "users_customuser"),
    (
        "notifications_notification",
        "reservation_id",
        "reservations_reservation",
    ),
    (
        "notifications_notification",
        "purchase_request_id",
        "purchases_purchaserequest",
    ),
    ("history_history", "warehouse_id", "companies_warehouse"),
    ("history_history", "employee_id", "users_customuser"),
    ("history_history", "product_id", "products_product"),
    ("history_history", "reservation_id", "reservations_reservation"),
    ("history_history", "purchase_request_id", "purchases_purchaserequest"),
)

# columns that may point to the platform admin (company NULL)
USER_OR_PLATFORM_ADMIN = (
    ("history_history", "user_id"),
    ("users_invitation", "created_by_id"),
    ("users_customuser", "created_by_id"),
)


def fk_name(table: str, column: str) -> str:
    """Constraint name, e.g. cfk_inventory_stock_product_id."""
    return f"cfk_{table}_{column}"[:63]


CHECK_USER_FUNCTION = """
CREATE OR REPLACE FUNCTION smartstock_check_user_company() RETURNS trigger AS $$
DECLARE
    linked_user_id bigint;
    user_company_id bigint;
BEGIN
    EXECUTE format('SELECT ($1).%I', TG_ARGV[0]) USING NEW INTO linked_user_id;
    IF linked_user_id IS NULL OR NEW.company_id IS NULL THEN
        RETURN NEW;
    END IF;
    SELECT company_id INTO user_company_id
        FROM users_customuser WHERE id = linked_user_id;
    IF user_company_id IS NOT NULL AND user_company_id <> NEW.company_id THEN
        RAISE EXCEPTION 'user % belongs to another company', linked_user_id
            USING ERRCODE = 'foreign_key_violation';
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;
"""


def forward(apps, schema_editor) -> None:
    """Adds composite foreign keys and triggers (PostgreSQL only)."""
    if schema_editor.connection.vendor != "postgresql":
        return
    for table, column, parent in COMPOSITE_LINKS:
        schema_editor.execute(
            f"ALTER TABLE {table} ADD CONSTRAINT {fk_name(table, column)} "
            f"FOREIGN KEY ({column}, company_id) "
            f"REFERENCES {parent} (id, company_id) "
            "DEFERRABLE INITIALLY IMMEDIATE"
        )
    # plain cursor: the function body contains '%' that must not be read
    # as query placeholders
    with schema_editor.connection.cursor() as cursor:
        cursor.execute(CHECK_USER_FUNCTION)
    for table, column in USER_OR_PLATFORM_ADMIN:
        schema_editor.execute(
            f"CREATE TRIGGER trg_{table}_{column}_company "
            f"BEFORE INSERT OR UPDATE OF {column}, company_id ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION "
            f"smartstock_check_user_company('{column}')"
        )


def backward(apps, schema_editor) -> None:
    """Removes what forward() added."""
    if schema_editor.connection.vendor != "postgresql":
        return
    for table, column in USER_OR_PLATFORM_ADMIN:
        schema_editor.execute(
            f"DROP TRIGGER IF EXISTS trg_{table}_{column}_company ON {table}"
        )
    schema_editor.execute(
        "DROP FUNCTION IF EXISTS smartstock_check_user_company()"
    )
    for table, column, _parent in COMPOSITE_LINKS:
        schema_editor.execute(
            f"ALTER TABLE {table} DROP CONSTRAINT IF EXISTS "
            f"{fk_name(table, column)}"
        )


class Migration(migrations.Migration):
    """Database-level company isolation."""

    dependencies = [
        ("history", "0002_remove_history_chk_history_event_target_and_more"),
        ("companies", "0002_warehouse_uq_warehouse_id_company"),
        ("users", "0003_customuser_uq_user_id_company"),
        ("products", "0002_category_uq_category_id_company_and_more"),
        ("inventory", "0002_stock_min_quantity_and_more"),
        ("reservations", "0002_reservation_still_needed_at_and_more"),
        ("purchases", "0002_purchaserequest_uq_purchase_id_company"),
        ("notifications", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(forward, backward),
    ]
