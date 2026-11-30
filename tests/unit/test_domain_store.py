import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from agent_world_foundry.models import DomainModel
from agent_world_foundry.runtime.domain_store import create_domain_store


def test_fixture_tables_enforce_references_and_unique_ids(
    atlas_world_dir: Path,
) -> None:
    domain = DomainModel.model_validate_json(
        (atlas_world_dir / "domain_model.json").read_bytes()
    )

    with closing(create_domain_store(domain)) as db:
        db.execute("INSERT INTO customers (id, name) VALUES (?, ?)", ("C17", "Sam Lee"))
        insert_order = "INSERT INTO orders (id, customer_id, status) VALUES (?, ?, ?)"
        db.execute(insert_order, ("O81", "C17", "paid"))

        with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
            db.execute(insert_order, ("O82", "missing", "paid"))
        with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
            db.execute(insert_order, ("O81", "C17", "paid"))
        with pytest.raises(sqlite3.IntegrityError, match="NOT NULL"):
            db.execute(insert_order, ("O82", None, "paid"))
        with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
            db.execute(insert_order, ("O82", "C17", "unlisted"))

        assert db.execute(
            "SELECT id, customer_id, status, note FROM orders"
        ).fetchall() == [("O81", "C17", "paid", None)]


def test_sqlite_types_and_enum_text_are_preserved() -> None:
    enum_value = "supplier's choice\0✓"
    domain = DomainModel.model_validate(
        {
            "entities": {
                "group": {
                    "fields": {
                        "select": {
                            "type": "enum",
                            "required": False,
                            "values": [enum_value],
                        },
                        "active": {"type": "boolean", "required": True},
                        "amount": {"type": "number", "required": True},
                        "quantity": {"type": "integer", "required": True},
                    }
                }
            }
        }
    )

    with closing(create_domain_store(domain)) as db:
        insert = 'INSERT INTO "group" (id, "select", active, amount, quantity) VALUES (?, ?, ?, ?, ?)'
        db.execute(insert, ("A", enum_value, True, 2.5, 3))
        with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
            db.execute(insert, ("B", None, 2, 2.5, 3))
        with pytest.raises(sqlite3.IntegrityError, match="INTEGER"):
            db.execute(insert, ("B", None, False, 2.5, 3.5))
        assert db.execute(
            'SELECT "select", active, amount, quantity FROM "group"'
        ).fetchall() == [(enum_value, 1, 2.5, 3)]
