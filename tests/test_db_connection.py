from __future__ import annotations

import unittest
from unittest import mock

import psycopg2.extensions

from src.utils import db


class DatabaseConnectionTest(unittest.TestCase):
    def test_bundled_server_uri_selects_database_without_path_concatenation(self):
        bundled = mock.Mock()
        bundled.get_uri.side_effect = lambda database: (
            f"postgresql://postgres:@127.0.0.1:62350/{database}"
        )
        with mock.patch.object(db, "server", return_value=bundled):
            self.assertEqual(
                db.dsn("enterprise360"),
                "postgresql://postgres:@127.0.0.1:62350/enterprise360",
            )
            self.assertEqual(
                db.dsn(),
                "postgresql://postgres:@127.0.0.1:62350/postgres",
            )

    def test_explicit_dsn_preserves_connection_options_and_overrides_database(self):
        configured = (
            "postgresql://reader:secret@db.example.test:6543/original"
            "?sslmode=require"
        )
        with mock.patch.dict("os.environ", {"E360_DSN": configured}):
            parsed = psycopg2.extensions.parse_dsn(db.dsn("enterprise360"))

        self.assertEqual(parsed["dbname"], "enterprise360")
        self.assertEqual(parsed["host"], "db.example.test")
        self.assertEqual(parsed["port"], "6543")
        self.assertEqual(parsed["sslmode"], "require")
        self.assertEqual(parsed["password"], "secret")

    def test_existing_database_is_preserved_and_admin_connection_uses_postgres(self):
        conn = mock.MagicMock()
        cursor = conn.cursor.return_value.__enter__.return_value
        cursor.fetchone.return_value = (1,)

        with (
            mock.patch.object(db, "dsn", return_value="system-database-dsn") as dsn,
            mock.patch.object(db.psycopg2, "connect", return_value=conn) as connect,
        ):
            db.ensure_database("enterprise360")

        dsn.assert_called_once_with("postgres")
        connect.assert_called_once_with("system-database-dsn")
        self.assertTrue(conn.autocommit)
        cursor.execute.assert_called_once_with(
            "SELECT 1 FROM pg_database WHERE datname = %s", ("enterprise360",)
        )
        conn.close.assert_called_once_with()

    def test_missing_database_is_created_with_a_quoted_identifier(self):
        conn = mock.MagicMock()
        cursor = conn.cursor.return_value.__enter__.return_value
        cursor.fetchone.return_value = None
        database_name = 'name";--'

        with (
            mock.patch.object(db, "dsn", return_value="system-database-dsn"),
            mock.patch.object(db.psycopg2, "connect", return_value=conn),
            mock.patch("psycopg2.sql.SQL") as sql_factory,
            mock.patch("psycopg2.sql.Identifier") as identifier_factory,
        ):
            db.ensure_database(database_name)

        identifier_factory.assert_called_once_with(database_name)
        sql_factory.assert_called_once_with("CREATE DATABASE {}")
        sql_factory.return_value.format.assert_called_once_with(
            identifier_factory.return_value
        )
        self.assertEqual(cursor.execute.call_count, 2)
        conn.close.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
