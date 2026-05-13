"""
SQLite 存储模块 — 原始数据 + 跨运行增量快照
"""

import json
import os
import sqlite3
import time
from config import DB_PATH, PREVIOUS_RUN_FILE


def get_conn():
    """获取数据库连接（自动创建文件）"""
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=5000")
    return conn


def init_db():
    """初始化数据库表"""
    conn = get_conn()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS raw_data (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source_type TEXT NOT NULL,
            account_name TEXT DEFAULT '',
            keyword TEXT DEFAULT '',
            content TEXT DEFAULT '',
            extra TEXT DEFAULT '',
            fetch_time REAL NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_source_type ON raw_data(source_type);
        CREATE INDEX IF NOT EXISTS idx_fetch_time ON raw_data(fetch_time);

        CREATE TABLE IF NOT EXISTS hotspot_snapshot (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            snapshot_type TEXT NOT NULL,
            keyword TEXT NOT NULL,
            frequency INTEGER DEFAULT 0,
            growth_rate REAL DEFAULT 0.0,
            snapshot_time REAL NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_snapshot_type ON hotspot_snapshot(snapshot_type);
        CREATE INDEX IF NOT EXISTS idx_snapshot_time ON hotspot_snapshot(snapshot_time);
    """)
    conn.commit()
    conn.close()


# ---------- 写入 ----------

def save_raw_batch(records):
    """批量保存原始数据"""
    if not records:
        return
    conn = get_conn()
    now = time.time()
    rows = []
    for r in records:
        rows.append((
            r.get("source_type", ""),
            r.get("account_name", ""),
            r.get("keyword", ""),
            r.get("content", ""),
            r.get("extra", ""),
            now,
        ))
    conn.executemany(
        "INSERT INTO raw_data (source_type, account_name, keyword, content, extra, fetch_time) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        rows,
    )
    conn.commit()
    conn.close()


def save_hotspot_snapshot(snapshot_type, word_freq_list):
    """保存一份热点快照"""
    if not word_freq_list:
        return
    conn = get_conn()
    now = time.time()
    rows = [(snapshot_type, w, int(f), 0.0, now) for w, f in word_freq_list]
    conn.executemany(
        "INSERT INTO hotspot_snapshot (snapshot_type, keyword, frequency, growth_rate, snapshot_time) "
        "VALUES (?, ?, ?, ?, ?)",
        rows,
    )
    conn.commit()
    conn.close()


# ---------- 跨运行增量对比 ----------

def save_previous_run(word_freq):
    """
    保存本次运行的词频到 previous_run.json，供下次启动对比。
    word_freq: {word: freq, ...}  当前窗口合并后的词频表
    """
    data = {
        "saved_at": time.time(),
        "saved_at_str": time.strftime("%Y-%m-%d %H:%M:%S"),
        "word_freq": word_freq,
    }
    with open(PREVIOUS_RUN_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def load_previous_run():
    """
    加载上次运行的词频数据。
    返回: {word: freq, ...}  或空 dict（首次运行）
    """
    if not os.path.exists(PREVIOUS_RUN_FILE):
        return {}
    try:
        with open(PREVIOUS_RUN_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data.get("word_freq", {})
    except (json.JSONDecodeError, KeyError):
        return {}


def delete_previous_run():
    """增量对比完成后删除上次快照（已无用）"""
    if os.path.exists(PREVIOUS_RUN_FILE):
        os.remove(PREVIOUS_RUN_FILE)


def get_previous_run_info():
    """获取上次运行的时间描述"""
    if not os.path.exists(PREVIOUS_RUN_FILE):
        return "无历史数据"
    try:
        with open(PREVIOUS_RUN_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data.get("saved_at_str", "未知时间")
    except Exception:
        return "未知时间"


# ---------- 查询 ----------

def get_latest_snapshot(snapshot_type):
    """获取最新一份快照（用于 UI 展示当前结果）"""
    conn = get_conn()
    rows = conn.execute(
        "SELECT keyword, frequency FROM hotspot_snapshot "
        "WHERE snapshot_type = ? "
        "AND snapshot_time = (SELECT MAX(snapshot_time) FROM hotspot_snapshot WHERE snapshot_type = ?) "
        "ORDER BY frequency DESC",
        (snapshot_type, snapshot_type),
    ).fetchall()
    conn.close()
    return [(r[0], r[1]) for r in rows]


def get_latest_trending():
    """获取最新一份增量快照（含增长率）"""
    conn = get_conn()
    rows = conn.execute(
        "SELECT keyword, frequency, growth_rate FROM hotspot_snapshot "
        "WHERE snapshot_type = 'trending' "
        "AND snapshot_time = (SELECT MAX(snapshot_time) FROM hotspot_snapshot WHERE snapshot_type = 'trending') "
        "ORDER BY growth_rate DESC",
    ).fetchall()
    conn.close()
    return [(r[0], r[1], r[2]) for r in rows]


def cleanup_old_data(days=7):
    """清理 N 天前的旧数据"""
    conn = get_conn()
    cutoff = time.time() - days * 86400
    conn.execute("DELETE FROM raw_data WHERE fetch_time < ?", (cutoff,))
    conn.execute("DELETE FROM hotspot_snapshot WHERE snapshot_time < ?", (cutoff,))
    conn.execute("PRAGMA optimize")
    conn.commit()
    conn.close()


if __name__ == "__main__":
    init_db()
    print(f"数据库已初始化: {DB_PATH}")
    prev = load_previous_run()
    print(f"上次运行词频: {len(prev)} 个词")
