"""Opt-in, text-only local snapshots. Never store media paths, frames or face vectors."""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import datetime
import json
from pathlib import Path
import sqlite3

from .subtitles import MAX_CUES, MAX_SNAPSHOT_BYTES, Cue, check_snapshot, decode_rows, ordered


@dataclass(frozen=True)
class Entry:
    id: int
    created: str
    title: str
    count: int

    def __post_init__(self):
        if (type(self.id) is not int or type(self.count) is not int or not 1 <= self.count <= MAX_CUES
                or not isinstance(self.title, str) or not 1 <= len(self.title) <= 160
                or not self.title.isprintable() or not isinstance(self.created, str)
                or not 1 <= len(self.created) <= 40):
            raise ValueError("Thông tin phiên lưu bị hỏng.")
        datetime.fromisoformat(self.created)


class History:
    def __init__(self, directory: Path):
        self.path = directory / "lipvision.sqlite3"

    @contextmanager
    def _db(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.path.is_symlink():
            raise ValueError("Không mở liên kết thay cho cơ sở dữ liệu.")
        db = sqlite3.connect(self.path, timeout=0.4)
        try:
            with db:
                db.execute("PRAGMA trusted_schema=OFF")
                db.execute("PRAGMA secure_delete=ON")
                db.execute("""CREATE TABLE IF NOT EXISTS sessions (
                    id INTEGER PRIMARY KEY, created TEXT NOT NULL, title TEXT NOT NULL,
                    count INTEGER NOT NULL, content TEXT NOT NULL)""")
                yield db
        finally:
            db.close()

    def save(self, title: str, cues: list[Cue]) -> int:
        if not cues:
            raise ValueError("Không có phụ đề để lưu.")
        title = " ".join(title.split())
        if not 1 <= len(title) <= 160 or not title.isprintable():
            raise ValueError("Tên phiên cần từ 1 đến 160 ký tự.")
        now = datetime.now().astimezone().isoformat(timespec="seconds")
        content = json.dumps([asdict(c) for c in ordered(cues)], ensure_ascii=False, allow_nan=False)
        check_snapshot(cues, content)
        with self._db() as db:
            return db.execute("INSERT INTO sessions(created,title,count,content) VALUES (?,?,?,?)",
                              (now, title, len(cues), content)).lastrowid

    def entries(self) -> list[Entry]:
        if not self.path.exists():
            return []
        with self._db() as db:
            rows = db.execute("SELECT id,created,title,count FROM sessions ORDER BY id DESC")
            return [Entry(*row) for row in rows]

    def load(self, key: int) -> list[Cue]:
        with self._db() as db:
            result = db.execute("SELECT content,count FROM sessions WHERE id=? AND typeof(content)='text' "
                                "AND length(CAST(content AS BLOB))<=?", (key, MAX_SNAPSHOT_BYTES)).fetchone()
        if result is None:
            raise ValueError("Không tìm thấy phiên hợp lệ.")
        try:
            cues = decode_rows(json.loads(result[0]))
            if len(cues) != result[1]:
                raise ValueError("Số đoạn không khớp.")
            return cues
        except (ValueError, TypeError, KeyError, RecursionError, OverflowError) as exc:
            raise ValueError("Dữ liệu phiên bị hỏng.") from exc

    def delete(self, key: int):
        with self._db() as db:
            db.execute("DELETE FROM sessions WHERE id=?", (key,))

    def clear(self):
        if self.path.exists():
            with self._db() as db:
                db.execute("DELETE FROM sessions")
