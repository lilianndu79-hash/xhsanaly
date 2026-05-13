"""
小红书热点分析工具 — 全局配置
"""

import os
import sys

# 项目根目录（源码运行 = 脚本目录，exe 运行 = exe 所在目录）
if getattr(sys, 'frozen', False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# --- Profile 配置（替代旧 accounts.json） ---
PROFILES_DIR = os.path.join(BASE_DIR, "profiles")

# --- 采集配置 ---
HOME_FEED_COUNT = 100          # 每个账号抓取的首页笔记数
SCROLL_WAIT = 3.5              # 每次滚动后等待加载的秒数
MAX_SCROLLS = 20               # 最多滚动次数
SCAN_INTERVAL_MINUTES = 10     # 运行期间自动刷新间隔（分钟）
HEADLESS = True               # 采集时是否无头模式；调试时可设为 False
REQUEST_INTERVAL = 45          # 同一账号最小请求间隔（秒）

# --- 搜索关键词 ---
# 搜索联想词用：空字符串获取泛热点，其余为用户关注领域
SEARCH_KEYWORDS = [
    "",                # 泛热点（空搜索）
    # 过敏相关
    "过敏",
    "鼻炎",
    "过敏性鼻炎",
    "花粉过敏",
    "鼻塞",
    "打喷嚏",
    # 社会新闻
    "社会新闻",
    "民生",
    "今日热点",
    "最新新闻",
    "最新政策",
]
SEARCH_KEYWORDS_PER_RUN = 12    # 每次运行搜索几个关键词（=总数则不做轮换）
SEARCH_INTERVAL = 25            # 两次搜索之间的间隔秒数
_ROTATION_FILE = os.path.join(BASE_DIR, "rotation.txt")

def get_run_keywords():
    """轮换关键词：每次运行取下一组，分散搜索压力"""
    total = len(SEARCH_KEYWORDS)
    per_run = SEARCH_KEYWORDS_PER_RUN
    if per_run >= total:
        return list(SEARCH_KEYWORDS)

    # 读取上次轮次
    counter = 0
    if os.path.exists(_ROTATION_FILE):
        try:
            with open(_ROTATION_FILE, "r") as f:
                counter = int(f.read().strip())
        except Exception:
            pass

    start = (counter * per_run) % total
    result = []
    for i in range(per_run):
        result.append(SEARCH_KEYWORDS[(start + i) % total])

    # 写入下一轮次
    with open(_ROTATION_FILE, "w") as f:
        f.write(str(counter + 1))

    return result

# --- 分析配置 ---
MIN_FREQ_THRESHOLD = 5         # 参与增量排名的最低频次
TOP_N_DISPLAY = 30             # UI 展示的热点数量
STOP_WORDS_FILE = os.path.join(BASE_DIR, "stopwords.txt")

# 默认停用词（无需外部文件即可使用）
DEFAULT_STOP_WORDS = set([
    "的", "了", "在", "是", "我", "有", "和", "就", "不", "人", "都", "一",
    "一个", "上", "也", "很", "到", "说", "要", "去", "你", "会", "着",
    "没有", "看", "好", "自己", "这", "他", "她", "它", "们", "那", "些",
    "什么", "怎么", "如何", "为什么", "因为", "所以", "但是", "然而",
    "可以", "这个", "那个", "哪个", "如果", "虽然", "不过", "还是",
    "已经", "正在", "之后", "以前", "以后", "时候", "真的", "觉得",
    "知道", "想", "让", "把", "被", "给", "跟", "对", "从", "为了",
    "吗", "呢", "吧", "啊", "哦", "嗯", "哈", "呀",
    "1", "2", "3", "4", "5", "6", "7", "8", "9", "0",
])

# --- 数据库 ---
DB_PATH = os.path.join(BASE_DIR, "hotspot.db")
# 上一次运行快照（用于跨运行增量对比）
PREVIOUS_RUN_FILE = os.path.join(BASE_DIR, "previous_run.json")

# --- API 端点 ---
API_SEARCH_SUGGEST = "https://edith.xiaohongshu.com/api/sns/web/v1/search/suggest"
API_HOME_FEED = "https://edith.xiaohongshu.com/api/sns/web/v1/homefeed"

# --- 反检测脚本（注入到每个页面） ---
INIT_SCRIPT = """
Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
Object.defineProperty(navigator, 'plugins', {get: () => [1, 2, 3, 4, 5]});
Object.defineProperty(navigator, 'languages', {get: () => ['zh-CN', 'zh']});
const originalQuery = window.navigator.permissions.query;
window.navigator.permissions.query = (parameters) => (
    parameters.name === 'notifications' ?
    Promise.resolve({state: Notification.permission}) :
    originalQuery(parameters)
);
"""
