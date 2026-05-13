"""
小红书实时热点分析工具 — 主入口
"""

import sys
import time
import threading
from config import get_run_keywords, SCAN_INTERVAL_MINUTES
from fetcher import Fetcher, list_profiles, setup_profiles, ensure_chromium
from analyzer import analyze
from storage import (
    init_db, save_hotspot_snapshot,
    save_previous_run, load_previous_run, delete_previous_run,
    get_previous_run_info, cleanup_old_data,
    save_raw_batch,
)
from ui import launch_ui


class HotspotEngine:
    """热点分析引擎 — 串联采集、分析、存储"""

    def __init__(self, app):
        self.app = app
        self.fetcher = Fetcher()
        self.running = False
        self._lock = threading.Lock()

    def run_once(self):
        """执行一次完整的采集→分析→存储→展示流程"""
        if not self._lock.acquire(blocking=False):
            return
        try:
            self.running = True

            # 验证 profile
            if not self.fetcher.profiles:
                self.app.on_error("没有登录状态，请用 python main.py --setup 初始化")
                return
            if not self.fetcher._valid_profiles:
                results = self.fetcher.validate_accounts()
                valid_count = sum(1 for _, ok in results if ok)
                if valid_count == 0:
                    self.app.on_error("所有登录态已失效，请运行 python main.py --setup 重新登录")
                    return

            # 加载上次运行数据
            previous_run_freq = load_previous_run()
            previous_info = get_previous_run_info()

            # 采集
            collect_data = self.fetcher.collect_all(get_run_keywords())

            # 分析
            analysis = analyze(collect_data, previous_run_freq)

            # 保存原始数据
            raw_records = []
            for kw, suggestions in collect_data.get("suggests", {}).items():
                for s in suggestions:
                    raw_records.append({
                        "source_type": "search_suggest",
                        "keyword": kw,
                        "content": s,
                        "account_name": "",
                    })
            for acc_name, notes in collect_data.get("homefeeds", {}).items():
                for n in notes:
                    raw_records.append({
                        "source_type": "homefeed",
                        "keyword": n.get("title", ""),
                        "content": n.get("content", ""),
                        "account_name": acc_name,
                        "extra": str(n.get("engage", {})),
                    })
            save_raw_batch(raw_records)

            # 保存热点快照
            save_hotspot_snapshot("search", analysis["search_hotspots"])
            platform_for_db = [(w, s) for w, s, _ in analysis["platform_hotspots"]]
            save_hotspot_snapshot("platform", platform_for_db)
            if analysis["trending_hotspots"]:
                trending_for_db = [(w, f) for w, f, _ in analysis["trending_hotspots"]]
                save_hotspot_snapshot("trending", trending_for_db)

            # 跨运行增量
            if analysis["current_freq"]:
                delete_previous_run()
                save_previous_run(analysis["current_freq"])

            # 清理旧数据
            cleanup_old_data(7)

            # 通知 UI
            analysis["previous_info"] = previous_info
            self.app.on_collect_done(analysis)

        except Exception as e:
            import traceback
            traceback.print_exc()
            self.app.on_error(f"采集失败: {e}")
        finally:
            self._lock.release()
            self.running = False

    def start_auto_refresh(self):
        """启动定时自动刷新"""
        def _loop():
            while True:
                time.sleep(SCAN_INTERVAL_MINUTES * 60)
                if not self.running:
                    self.run_once()

        t = threading.Thread(target=_loop, daemon=True)
        t.start()


def main():
    # 首次运行自动下载浏览器（如果还没有）
    if not ensure_chromium():
        print("浏览器组件下载失败，请检查网络后重试。")
        return

    # 初始化数据库
    init_db()

    # 检查是否需要 setup
    profiles = list_profiles()
    if not profiles:
        print("未检测到登录状态，进入首次设置...")
        profiles = setup_profiles()
        if not profiles:
            print("未创建任何 profile，退出。")
            print("之后可运行: python main.py --setup")
            return

    # 启动 UI
    root, app = launch_ui(None, None)

    # 创建引擎
    engine = HotspotEngine(app)

    # 连接 UI 回调
    app.collector = engine.run_once

    # 初次自动采集
    root.after(500, engine.run_once)
    # 后台定时刷新
    engine.start_auto_refresh()

    def on_close():
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", on_close)
    root.mainloop()


if __name__ == "__main__":
    if "--setup" in sys.argv:
        setup_profiles()
        print("设置完成。运行 python main.py 启动分析。")
    else:
        main()
