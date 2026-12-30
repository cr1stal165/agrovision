"""Small SQLite repository for camera configurations and application settings."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from PySide6.QtCore import QStandardPaths


class Store:
    def __init__(self) -> None:
        root = Path(QStandardPaths.writableLocation(QStandardPaths.AppDataLocation)) / "AgroVision"
        root.mkdir(parents=True, exist_ok=True)
        self.path = root / "agrovision.sqlite3"
        with sqlite3.connect(self.path) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS cameras (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
                    location TEXT NOT NULL, source_type TEXT NOT NULL, source TEXT NOT NULL,
                    loop INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
            """)

    def cameras(self) -> list[dict]:
        with sqlite3.connect(self.path) as db:
            db.row_factory = sqlite3.Row
            return [dict(row) for row in db.execute("SELECT * FROM cameras ORDER BY id")]

    def add_camera(self, values: dict) -> int:
        with sqlite3.connect(self.path) as db:
            cursor = db.execute("INSERT INTO cameras(name,location,source_type,source,loop) VALUES(?,?,?,?,?)",
                                (values["name"], values["location"], values["source_type"], values["source"], int(values.get("loop", False))))
            return int(cursor.lastrowid)

    def update_camera(self, camera_id: int, values: dict) -> None:
        with sqlite3.connect(self.path) as db:
            db.execute("UPDATE cameras SET name=?,location=?,source_type=?,source=?,loop=? WHERE id=?",
                       (values["name"], values["location"], values["source_type"], values["source"], int(values.get("loop", False)), camera_id))

    def delete_camera(self, camera_id: int) -> None:
        with sqlite3.connect(self.path) as db:
            db.execute("DELETE FROM cameras WHERE id=?", (camera_id,))

    def get_settings(self) -> dict:
        with sqlite3.connect(self.path) as db:
            return {key: json.loads(value) for key, value in db.execute("SELECT key,value FROM settings")}

    def set_settings(self, values: dict) -> None:
        with sqlite3.connect(self.path) as db:
            db.executemany("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)",
                           [(key, json.dumps(value, ensure_ascii=False)) for key, value in values.items()])
