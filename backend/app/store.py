"""Durable module records; a write transaction holds its snapshot through validation."""

from contextlib import closing, contextmanager
from contextvars import ContextVar
import json
import os
from pathlib import Path
import sqlite3

from app.seed import SEED_ROWS
from app.provenance_seed import ensure_provenance

SETTINGS_MODULE = "__settings__"


class Store:
    def __init__(self):
        self.path = Path(os.environ.get("WORKBENCH_DB", "runtime/workbench.sqlite3"))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # 活动事务栈：同一线程里嵌套的 edit() 复用同一条连接与事务，
        # 仅切换当前模块，避免两条连接互相 BEGIN IMMEDIATE 造成锁库。
        self.active = ContextVar("workbench_transaction", default=None)
        with closing(self.connect()) as db, db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS modules (name TEXT PRIMARY KEY, records TEXT NOT NULL)"
            )
            db.executemany(
                "INSERT OR IGNORE INTO modules VALUES (?,?)",
                [
                    (name, json.dumps(rows, ensure_ascii=False))
                    for name, rows in SEED_ROWS.items()
                ],
            )
            # 应用级设置（例如新入口是否回滚为旧字段），与业务模块分表存放。
            db.execute(
                "CREATE TABLE IF NOT EXISTS app_settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)"
            )
            db.executemany(
                "INSERT OR IGNORE INTO app_settings VALUES (?,?)",
                [
                    ("new_entry_enabled", "true"),
                    ("correction_seq", "2"),
                    ("recalc_seq", "3"),
                ],
            )
            # 旧版数据分析的自由文本来源描述，在这里迁移成可回查的观测引用。
            # 迁移保持幂等：只补缺、不改写已经存在的引用与结论。
            for module in ("behavior_observe", "data_analysis"):
                rows = self.read(db, module)
                rows = ensure_provenance(module, rows)
                db.execute(
                    "UPDATE modules SET records=? WHERE name=?",
                    (json.dumps(rows, ensure_ascii=False), module),
                )

    def connect(self):
        return sqlite3.connect(self.path, timeout=10)

    @contextmanager
    def edit(self, module):
        """写事务。嵌套调用复用外层连接，仅切换当前模块并在退出时恢复。"""
        active = self.active.get()
        if active is not None:
            db, previous_module, records = active
            if module == previous_module:
                yield
                return
            # 先落盘旧模块改动，再把同一连接切到新模块。
            if previous_module != SETTINGS_MODULE:
                db.execute(
                    "UPDATE modules SET records=? WHERE name=?",
                    (json.dumps(records, ensure_ascii=False), previous_module),
                )
            token = self.active.set((db, module, self.read(db, module)))
            try:
                yield
                if module != SETTINGS_MODULE:
                    db.execute(
                        "UPDATE modules SET records=? WHERE name=?",
                        (json.dumps(self.active.get()[2], ensure_ascii=False), module),
                    )
            finally:
                self.active.reset(token)
            return

        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            records = self.read(db, module)
            token = self.active.set((db, module, records))
            try:
                yield
                if module != SETTINGS_MODULE:
                    db.execute(
                        "UPDATE modules SET records=? WHERE name=?",
                        (json.dumps(records, ensure_ascii=False), module),
                    )
            finally:
                self.active.reset(token)

    @contextmanager
    def edit_settings(self):
        """设置项写事务：复用同一套连接/事务机制。"""
        with self.edit(SETTINGS_MODULE):
            yield

    @staticmethod
    def read(db, module):
        row = db.execute(
            "SELECT records FROM modules WHERE name=?", (module,)
        ).fetchone()
        return json.loads(row[0]) if row else []

    def get_setting(self, key: str, default: str = "") -> str:
        active = self.active.get()
        if active is not None:
            db = active[0]
        else:
            db = self.connect()
        try:
            row = db.execute(
                "SELECT value FROM app_settings WHERE key=?", (key,)
            ).fetchone()
            return row[0] if row else default
        finally:
            if active is None:
                db.close()

    def set_setting(self, key: str, value: str) -> None:
        active = self.active.get()
        if active is None:
            with self.edit_settings():
                self.set_setting(key, value)
            return
        db = active[0]
        db.execute(
            "INSERT INTO app_settings(key, value) VALUES(?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
        )

    def next_seq(self, key: str) -> int:
        """取递增序号；必须处于写事务内（模块或设置事务均可）。"""
        active = self.active.get()
        if active is None:
            raise RuntimeError("next_seq 必须在写事务内调用")
        db = active[0]
        current = int(self.get_setting(key, "0"))
        current += 1
        db.execute(
            "INSERT INTO app_settings(key, value) VALUES(?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, str(current)),
        )
        return current

    def module_names(self):
        return sorted(SEED_ROWS)

    def rows(self, module):
        active = self.active.get()
        if active:
            db, current, records = active
            if current == module:
                return records
            return self.read(db, module)
        with closing(self.connect()) as db:
            return self.read(db, module)

    def find(self, module, entry_id):
        return next((row for row in self.rows(module) if row["id"] == entry_id), None)

    def overview(self):
        with closing(self.connect()) as db:
            modules = []
            for key, encoded in db.execute(
                "SELECT name, records FROM modules ORDER BY name"
            ):
                rows = json.loads(encoded)
                modules.append(
                    dict(
                        name=key,
                        created=len(rows),
                        pending=sum(bool(r.get("pending")) for r in rows),
                        abnormal=sum(bool(r.get("abnormal")) for r in rows),
                    )
                )
        cards = [{"label": "业务模块", "value": len(modules)}]
        for field, label in [
            ("created", "记录总数"),
            ("pending", "待处理"),
            ("abnormal", "异常量"),
        ]:
            cards.append({"label": label, "value": sum(row[field] for row in modules)})
        return {"cards": cards, "modules": modules}


store = Store()
