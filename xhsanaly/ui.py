"""
Tkinter 可视化界面 — 三 Tab 热点展示
"""

import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime


# ---------- 颜色方案 ----------

COLOR_BG = "#f5f5f5"
COLOR_HOT_HIGH = "#e74c3c"    # 热度高
COLOR_HOT_MID = "#e67e22"     # 热度中
COLOR_HOT_LOW = "#2ecc71"     # 热度一般
COLOR_GROWTH_UP = "#e74c3c"
COLOR_GROWTH_NEW = "#3498db"
COLOR_TEXT = "#2c3e50"
COLOR_TAG_BG = "#ecf0f1"
FONT_TITLE = ("Microsoft YaHei", 18, "bold")
FONT_HEADER = ("Microsoft YaHei", 12, "bold")
FONT_BODY = ("Microsoft YaHei", 10)
FONT_KEYWORD = ("Microsoft YaHei", 11)
FONT_SMALL = ("Microsoft YaHei", 9)


# ---------- 主窗口 ----------

class HotspotApp:
    """小红书热点分析 — 主界面"""

    def __init__(self, root, collector_callback, status_callback):
        self.root = root
        self.collector = collector_callback      # 回调：触发一次采集+分析
        self.get_status = status_callback         # 回调：获取状态文本

        self.root.title("小红书实时热点分析")
        self.root.geometry("900x650")
        self.root.minsize(780, 500)
        self.root.configure(bg=COLOR_BG)

        # 样式
        self._setup_style()

        # 构建界面
        self._build_header()
        self._build_notebook()
        self._build_footer()

    # ---------- 样式 ----------

    def _setup_style(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TNotebook", background=COLOR_BG, borderwidth=0)
        style.configure("TNotebook.Tab", font=FONT_HEADER, padding=[20, 8],
                        background="#ddd", foreground=COLOR_TEXT)
        style.map("TNotebook.Tab",
                  background=[("selected", "#fff")],
                  foreground=[("selected", COLOR_HOT_HIGH)])
        style.configure("TFrame", background=COLOR_BG)
        style.configure("TLabel", background=COLOR_BG, font=FONT_BODY)
        style.configure("TButton", font=FONT_BODY, padding=[12, 6])

    # ---------- 顶部 ----------

    def _build_header(self):
        frame = tk.Frame(self.root, bg="#fff", bd=0, highlightthickness=0)
        frame.pack(fill=tk.X, padx=0, pady=0)

        inner = tk.Frame(frame, bg="#fff")
        inner.pack(padx=20, pady=12, fill=tk.X)

        self.title_label = tk.Label(
            inner, text="小红书实时热点分析",
            font=FONT_TITLE, fg=COLOR_HOT_HIGH, bg="#fff"
        )
        self.title_label.pack(side=tk.LEFT)

        self.status_frame = tk.Frame(inner, bg="#fff")
        self.status_frame.pack(side=tk.RIGHT)

        self.status_icon = tk.Label(self.status_frame, text="●", font=("", 12), bg="#fff")
        self.status_icon.pack(side=tk.LEFT, padx=(0, 5))

        self.status_label = tk.Label(
            self.status_frame, text="就绪",
            font=FONT_SMALL, fg="#999", bg="#fff"
        )
        self.status_label.pack(side=tk.LEFT)

        self.time_label = tk.Label(
            self.status_frame, text="",
            font=FONT_SMALL, fg="#999", bg="#fff"
        )
        self.time_label.pack(side=tk.LEFT, padx=(15, 0))

    # ----------主体 Tab ----------

    def _build_notebook(self):
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=15, pady=(10, 5))

        # Tab 1: 搜索热点
        self.tab_search = self._create_tab("🔍  搜索热点")
        self.notebook.add(self.tab_search, text="  搜索热点  ")

        # Tab 2: 平台热点
        self.tab_platform = self._create_tab("📊  平台热点")
        self.notebook.add(self.tab_platform, text="  平台热点  ")

        # Tab 3: 增量热点（对比上次运行）
        self.tab_trending = self._create_tab("对比上次运行")
        self.notebook.add(self.tab_trending, text="  增量热点  ")

    def _create_tab(self, description):
        """创建统一的 Tab 内容框架"""
        outer = tk.Frame(self.notebook, bg=COLOR_BG)
        # 滚动区域
        canvas = tk.Canvas(outer, bg=COLOR_BG, highlightthickness=0)
        scrollbar = ttk.Scrollbar(outer, orient=tk.VERTICAL, command=canvas.yview)
        scroll_frame = tk.Frame(canvas, bg=COLOR_BG)

        scroll_frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=scroll_frame, anchor="nw", tags="inner")
        canvas.configure(yscrollcommand=scrollbar.set)

        # mousewheel 滚动
        def _on_mousewheel(event):
            canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

        canvas.bind("<Enter>", lambda e: canvas.bind_all("<MouseWheel>", _on_mousewheel))
        canvas.bind("<Leave>", lambda e: canvas.unbind_all("<MouseWheel>"))

        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        # 存储引用
        outer.scroll_frame = scroll_frame
        outer.description = description
        return outer

    # ---------- 底部 ----------

    def _build_footer(self):
        footer = tk.Frame(self.root, bg="#fff")
        footer.pack(fill=tk.X, padx=0, pady=0)

        inner = tk.Frame(footer, bg="#fff")
        inner.pack(padx=20, pady=10, fill=tk.X)

        # 说明文字
        info = tk.Label(
            inner,
            text="数据来源：小红书搜索联想词 + 多账号首页推荐流",
            font=FONT_SMALL, fg="#999", bg="#fff"
        )
        info.pack(side=tk.LEFT)

        # 刷新按钮
        self.refresh_btn = ttk.Button(
            inner, text="立即刷新",
            command=self._on_refresh
        )
        self.refresh_btn.pack(side=tk.RIGHT)

    # ---------- 数据刷新 ----------

    def _on_refresh(self):
        """用户手动刷新"""
        self.refresh_btn.config(state=tk.DISABLED, text="采集中...")
        self.set_status("采集中...", "orange")
        self.root.update()
        self.collector()

    def on_collect_done(self, results):
        """采集完成回调（由 main 线程调用）"""
        self.refresh_btn.config(state=tk.NORMAL, text="立即刷新")
        self.set_status("在线", "#2ecc71")
        self.time_label.config(text=datetime.now().strftime("最后更新: %H:%M:%S"))
        self._render_search_tab(results.get("search_hotspots", []))
        self._render_platform_tab(results.get("platform_hotspots", []))
        self._render_trending_tab(
            results.get("trending_hotspots", []),
            results.get("has_history", False),
            results.get("previous_info", "未知"),
        )

    def on_error(self, msg):
        """错误回调"""
        self.refresh_btn.config(state=tk.NORMAL, text="立即刷新")
        self.set_status(msg, "red")

    # ---------- 渲染 ----------

    def _render_search_tab(self, hotspots):
        frame = self.tab_search.scroll_frame
        for w in frame.winfo_children():
            w.destroy()

        if not hotspots:
            tk.Label(frame, text='暂无数据，请先点击「立即刷新」',
                     font=FONT_BODY, fg="#999", bg=COLOR_BG).pack(pady=30)
            return

        desc = tk.Label(frame, text="搜索联想词高频热点",
                        font=FONT_HEADER, fg=COLOR_TEXT, bg=COLOR_BG)
        desc.pack(anchor="w", pady=(10, 8))

        self._render_word_grid(frame, hotspots, is_platform=False)

    def _render_platform_tab(self, hotspots):
        frame = self.tab_platform.scroll_frame
        for w in frame.winfo_children():
            w.destroy()

        if not hotspots:
            tk.Label(frame, text='暂无数据，请先点击「立即刷新」',
                     font=FONT_BODY, fg="#999", bg=COLOR_BG).pack(pady=30)
            return

        desc = tk.Label(frame, text=f"多账号首页推荐流交叉高频词（覆盖账号数越多权重越高）",
                        font=FONT_HEADER, fg=COLOR_TEXT, bg=COLOR_BG)
        desc.pack(anchor="w", pady=(10, 8))

        self._render_word_grid(frame, hotspots, is_platform=True)

    def _render_trending_tab(self, hotspots, has_history, previous_info):
        frame = self.tab_trending.scroll_frame
        for w in frame.winfo_children():
            w.destroy()

        if not has_history:
            tk.Label(frame, text="首次运行，暂无历史数据",
                     font=FONT_BODY, fg="#999", bg=COLOR_BG).pack(pady=10)
            tk.Label(frame, text="下次运行时将自动对比本次数据，生成增量热点",
                     font=FONT_SMALL, fg="#bbb", bg=COLOR_BG).pack(pady=5)
            return

        if not hotspots:
            tk.Label(frame, text="本次与上次运行相比，无显著上升关键词",
                     font=FONT_BODY, fg="#999", bg=COLOR_BG).pack(pady=30)
            return

        desc = tk.Label(frame,
                        text=f"对比上次运行 ({previous_info})，增长率最高的关键词",
                        font=FONT_HEADER, fg=COLOR_TEXT, bg=COLOR_BG)
        desc.pack(anchor="w", pady=(10, 8))

        # 增量热点用特殊渲染
        for i, item in enumerate(hotspots):
            if len(item) == 3:
                word, freq, growth = item
            else:
                word, freq = item[0], item[1]
                growth = 0

            row = tk.Frame(frame, bg="#fff" if i % 2 == 0 else COLOR_BG)
            row.pack(fill=tk.X, pady=1)

            # 排名
            rank_label = tk.Label(row, text=f"#{i + 1}", font=FONT_SMALL,
                                  fg="#999", bg=row["bg"], width=4)
            rank_label.pack(side=tk.LEFT, padx=(10, 5))

            # 关键词
            kw_label = tk.Label(row, text=word, font=FONT_KEYWORD,
                                fg=COLOR_TEXT, bg=row["bg"])
            kw_label.pack(side=tk.LEFT)

            # 当前频次
            freq_label = tk.Label(row, text=f"当前 {freq} 次",
                                  font=FONT_SMALL, fg="#666", bg=row["bg"])
            freq_label.pack(side=tk.RIGHT, padx=(0, 10))

            # 增长箭头
            color = COLOR_GROWTH_NEW if growth == float(freq) else COLOR_GROWTH_UP
            arrow = "↑" if growth > 0 else "→"
            growth_label = tk.Label(row, text=f"{arrow} {growth:.1f}x",
                                    font=FONT_SMALL, fg=color, bg=row["bg"])
            growth_label.pack(side=tk.RIGHT, padx=(0, 5))

    def _render_word_grid(self, frame, items, is_platform=False):
        """通用的关键词网格布局"""
        if not items:
            return

        max_freq = max(item[1] for item in items) if items else 1

        grid = tk.Frame(frame, bg=COLOR_BG)
        grid.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        col = 0
        row_idx = 0
        for i, item in enumerate(items):
            if is_platform and len(item) >= 3:
                word, score, accounts = item[0], item[1], item[2]
                freq = score
            else:
                word, freq = item[0], item[1]
                accounts = None

            # 颜色强度
            ratio = freq / max_freq if max_freq > 0 else 0
            if ratio >= 0.7:
                color = COLOR_HOT_HIGH
                font_weight = "bold"
            elif ratio >= 0.4:
                color = COLOR_HOT_MID
                font_weight = "normal"
            else:
                color = COLOR_HOT_LOW
                font_weight = "normal"

            card = tk.Frame(grid, bg="#fff", bd=1, relief=tk.SOLID,
                            highlightbackground="#e0e0e0", highlightthickness=1)
            card.grid(row=row_idx, column=col, padx=4, pady=3, sticky="nsew")

            # 关键词
            kw = tk.Label(card, text=word,
                          font=(FONT_KEYWORD[0], FONT_KEYWORD[1], font_weight),
                          fg=color, bg="#fff", padx=8, pady=3)
            kw.pack()

            # 频次
            info_text = f"{int(freq)}"
            if accounts:
                info_text += f" · {accounts}号"
            info = tk.Label(card, text=info_text,
                            font=FONT_SMALL, fg="#999", bg="#fff")
            info.pack(pady=(0, 3))

            col += 1
            if col >= 5:
                col = 0
                row_idx += 1

    # ---------- 状态 ----------

    def set_status(self, text, color):
        self.status_label.config(text=text, fg=color)
        self.status_icon.config(fg=color)


def launch_ui(collector_callback, status_callback):
    """启动 Tkinter 主窗口"""
    root = tk.Tk()
    app = HotspotApp(root, collector_callback, status_callback)

    # 初次自动刷新在 main.py 中调度，这里只创建界面
    def safe_collect():
        try:
            collector_callback()
        except Exception as e:
            root.after(0, lambda: app.on_error(str(e)))

    # 导出给 main 使用
    root._app = app
    root._safe_collect = safe_collect

    return root, app
