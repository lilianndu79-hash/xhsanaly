"""
数据采集模块 — Playwright 浏览器自动化
搜索联想词 + 首页推荐流，多 Profile 支持
"""

import os
import time
import random
import json
import threading
from playwright.sync_api import sync_playwright
from config import (
    PROFILES_DIR, HEADLESS, INIT_SCRIPT,
    API_SEARCH_SUGGEST, API_HOME_FEED,
    HOME_FEED_COUNT, SCROLL_WAIT, MAX_SCROLLS,
    REQUEST_INTERVAL, SEARCH_INTERVAL,
)


# ============================================================
#  Chromium 自动检测 & 安装
# ============================================================

def _get_browser_cache_dir():
    home = os.path.expanduser("~")
    return os.path.join(home, "AppData", "Local", "ms-playwright")


def is_chromium_installed():
    """检查 Playwright 的 Chromium 是否已下载"""
    cache = _get_browser_cache_dir()
    if not os.path.isdir(cache):
        return False
    for entry in os.listdir(cache):
        if entry.startswith("chromium-"):
            return True
    return False


def ensure_chromium():
    """
    确保 Chromium 浏览器可用。
    若未安装，自动调用 playwright install chromium 下载（~150MB，仅一次）。
    """
    # 告诉 Playwright 去哪找浏览器（PyInstaller EXE 里需要）
    cache_dir = _get_browser_cache_dir()
    if os.path.isdir(cache_dir):
        os.environ["PLAYWRIGHT_BROWSERS_PATH"] = cache_dir

    if is_chromium_installed():
        return True

    print("\n" + "=" * 55)
    print("  首次运行 — 需下载浏览器组件 (~150MB)")
    print("  此操作仅需一次，请稍候...")
    print("=" * 55 + "\n")

    try:
        import sys
        old_argv = sys.argv
        sys.argv = ['playwright', 'install', 'chromium']
        try:
            from playwright.__main__ import main as pw_main
            pw_main()
        except SystemExit:
            pass
        finally:
            sys.argv = old_argv
        return is_chromium_installed()
    except Exception as e:
        print(f"\n  [!] 自动下载失败: {e}")
        print(f"  请手动运行: playwright install chromium")
        return False


# ============================================================
#  Profile 管理
# ============================================================

def list_profiles():
    """扫描 profiles 目录，返回有 storage_state.json 的 profile 名列表"""
    if not os.path.isdir(PROFILES_DIR):
        return []
    profiles = []
    for name in os.listdir(PROFILES_DIR):
        state_file = os.path.join(PROFILES_DIR, name, "storage_state.json")
        if os.path.isfile(state_file):
            profiles.append(name)
    return sorted(profiles)


def _state_path(name):
    return os.path.join(PROFILES_DIR, name, "storage_state.json")


def _profile_dir(name):
    return os.path.join(PROFILES_DIR, name)


def delete_profile(name):
    """删除一个 profile"""
    import shutil
    path = _profile_dir(name)
    if os.path.isdir(path):
        shutil.rmtree(path)
        return True
    return False


# ============================================================
#  Setup 引导 — 首次登录
# ============================================================

def setup_profiles():
    """交互式引导用户登录，创建 profile"""
    print("\n" + "=" * 60)
    print("  小红书热点分析 — 初始设置")
    print("  需要至少一个小红书账号来采集数据")
    print("=" * 60)

    os.makedirs(PROFILES_DIR, exist_ok=True)
    existing = list_profiles()

    if existing:
        print(f"\n已有 {len(existing)} 个 profile: {', '.join(existing)}")
        ans = input("是否添加新的 profile？(y/n，直接回车=跳过): ").strip().lower()
        if ans and ans != 'y':
            return existing

    pw = sync_playwright().start()

    try:
        while True:
            name = input("\n给这个 profile 起个名字 (如 '账号1'，直接回车结束): ").strip()
            if not name:
                break
            if name in list_profiles():
                overwrite = input(f"  '{name}' 已存在，覆盖？(y/n): ").strip().lower()
                if overwrite != 'y':
                    continue
                delete_profile(name)

            print(f"\n  正在启动浏览器...")
            browser = pw.chromium.launch(
                headless=False,
                args=[
                    '--disable-blink-features=AutomationControlled',
                    '--no-sandbox',
                    '--disable-dev-shm-usage',
                ],
            )
            context = browser.new_context(
                viewport={"width": 1280, "height": 800},
                locale="zh-CN",
            )
            page = context.new_page()
            page.add_init_script(INIT_SCRIPT)

            print(f"  → 打开小红书首页...")
            page.goto("https://www.xiaohongshu.com", wait_until="domcontentloaded", timeout=30000)

            print(f"\n  ╔══════════════════════════════════════╗")
            print(f"  ║  请在浏览器中 扫码 / 手机号登录    ║")
            print(f"  ║  登录成功后，回到此终端按 Enter    ║")
            print(f"  ╚══════════════════════════════════════╝")
            input()

            # 保存状态
            profile_path = _profile_dir(name)
            os.makedirs(profile_path, exist_ok=True)
            context.storage_state(path=_state_path(name))
            print(f"  ✓ Profile '{name}' 已保存到 {profile_path}")

            context.close()
            browser.close()

            again = input("\n继续添加下一个 profile？(y/n，直接回车=否): ").strip().lower()
            if again != 'y':
                break
    finally:
        pw.stop()

    profiles = list_profiles()
    print(f"\n设置完成！共 {len(profiles)} 个 profile: {', '.join(profiles)}")
    return profiles


# ============================================================
#  数据采集 — 搜索联想词
# ============================================================

def _parse_count(val):
    """解析数字，可能是字符串 '1.2万' 或 int"""
    if val is None:
        return 0
    if isinstance(val, (int, float)):
        return int(val)
    try:
        s = str(val).strip()
        if "万" in s:
            return int(float(s.replace("万", "")) * 10000)
        return int(s)
    except (ValueError, TypeError):
        return 0


def _extract_notes_from_response(data):
    """从 homefeed API 响应中提取笔记列表"""
    notes = []
    if not data.get("success") or not data.get("data"):
        return notes
    items = data["data"].get("items") or data["data"].get("notes") or []
    for item in items:
        note_card = item.get("note_card") or item
        title = note_card.get("display_title") or note_card.get("title") or ""
        desc = note_card.get("desc") or note_card.get("content") or ""
        tags = [
            t if isinstance(t, str) else (t.get("name") or t.get("tag") or "")
            for t in (note_card.get("tag_list") or note_card.get("tags") or [])
        ]
        interact = note_card.get("interact_info") or {}
        engage = {
            "liked": _parse_count(interact.get("liked_count")),
            "collected": _parse_count(interact.get("collected_count")),
            "comment": _parse_count(interact.get("comment_count")),
            "share": _parse_count(interact.get("share_count")),
        }
        notes.append({
            "title": title,
            "content": desc,
            "tags": tags,
            "engage": engage,
        })
    return notes


def fetch_search_suggest(page, keyword):
    """
    搜索热点采集。导航到搜索结果页，拦截搜索 API 响应。
    遇到验证码时自动等待扫码（检测页面跳转），无需手动操作。
    """
    if not keyword or not keyword.strip():
        return []

    captcha_triggered = False

    def _on_captcha(response):
        nonlocal captcha_triggered
        if "redcaptcha" in response.url or "captcha" in response.url:
            captcha_triggered = True

    page.on('response', _on_captcha)

    try:
        for attempt in range(3):
            captcha_triggered = False
            captured = []

            def _on_search(response):
                url = response.url
                if "/api/sns/web/v1/search" in url and response.status == 200:
                    try:
                        data = response.json()
                        if data.get("success") and data.get("data"):
                            captured.append(data)
                    except Exception:
                        pass

            page.on('response', _on_search)

            try:
                page.goto(
                    f"https://www.xiaohongshu.com/search_result?keyword={keyword}",
                    wait_until="domcontentloaded",
                    timeout=60000,
                )
                page.wait_for_timeout(5000)

                # 验证码出现 → 自动等待扫码，轮询检测页面恢复
                if captcha_triggered:
                    print(f"    验证码出现，请在浏览器中扫码 (自动等待)...")
                    for _ in range(18):  # 最多等 90 秒
                        time.sleep(5)
                        try:
                            cur = page.url
                            # 扫码成功后页面会跳转到正常页面
                            if "search_result" in cur or "explore" in cur:
                                print(f"    扫码成功，继续...")
                                break
                        except Exception:
                            pass
                    else:
                        print(f"    等待超时，跳过此关键词")
                        # 扫码超时也要尝试提取已有数据
                    page.wait_for_timeout(3000)

                titles = []
                for data in captured:
                    items = data["data"].get("items") or []
                    for item in items:
                        note = item.get("note_card") or item
                        title = note.get("display_title") or note.get("title") or ""
                        if title:
                            titles.append(title)

                if titles:
                    return titles

                if captcha_triggered and attempt < 2:
                    # 扫码后重试
                    continue

                if attempt < 2 and not captcha_triggered:
                    print(f"    [{keyword}] 无结果，{3 - attempt}秒后重试...")
                    page.wait_for_timeout(3000)

            finally:
                page.remove_listener('response', _on_search)

        return []

    except Exception as e:
        print(f"    [{keyword}] 失败: {e}")
        return []
    finally:
        page.remove_listener('response', _on_captcha)


# ============================================================
#  数据采集 — 首页推荐流
# ============================================================

def fetch_homefeed(page, count=HOME_FEED_COUNT):
    """
    拉取首页推荐流笔记列表。
    导航到 explore 页面，滚动触发 homefeed API 调用，拦截响应提取数据。
    """
    notes = []
    seen_ids = set()
    captured = []

    def on_response(response):
        if API_HOME_FEED in response.url and response.status == 200:
            try:
                data = response.json()
                captured.append(data)
            except Exception:
                pass

    page.on('response', on_response)

    try:
        page.goto("https://www.xiaohongshu.com/explore", wait_until="domcontentloaded", timeout=30000)
        page.wait_for_timeout(4000)
        _drain_captured(captured, notes, seen_ids)

        scrolls = 0
        while len(notes) < count and scrolls < MAX_SCROLLS:
            page.evaluate("window.scrollBy(0, window.innerHeight * 0.8)")
            page.wait_for_timeout(int(SCROLL_WAIT * 1000))
            _drain_captured(captured, notes, seen_ids)
            scrolls += 1
            page.wait_for_timeout(random.randint(200, 600))

        _drain_captured(captured, notes, seen_ids)

    except Exception as e:
        print(f"  [!] 首页推荐流采集失败: {e}")
    finally:
        try:
            page.remove_listener('response', on_response)
        except Exception:
            pass

    return notes[:count]


def _drain_captured(captured, notes, seen_ids):
    """将 intercepted 响应中的数据提取到 notes 列表"""
    while captured:
        data = captured.pop(0)
        new_notes = _extract_notes_from_response(data)
        for n in new_notes:
            nid = n.get("title", "") + n.get("content", "")[:50]
            if nid and nid not in seen_ids:
                seen_ids.add(nid)
                notes.append(n)


# ============================================================
#  Fetcher — 多 Profile 采集器
# ============================================================

class Fetcher:
    """采集器：多 Profile 轮换，频率控制"""

    def __init__(self):
        self.profiles = list_profiles()
        self._last_request = {}
        self._valid_profiles = set()

    def validate_accounts(self):
        """检测所有 profile 登录态是否有效（发轻量请求）"""
        if not self.profiles:
            return []
        results = []
        pw = sync_playwright().start()
        try:
            browser = pw.chromium.launch(
                headless=HEADLESS,
                args=[
                    '--disable-blink-features=AutomationControlled',
                    '--no-sandbox',
                    '--disable-dev-shm-usage',
                    '--disable-gpu',
                ],
            )
            for name in self.profiles:
                state_file = _state_path(name)
                context = browser.new_context(
                    storage_state=state_file,
                    viewport={"width": 1280, "height": 800},
                    locale="zh-CN",
                )
                page = context.new_page()
                page.add_init_script(INIT_SCRIPT)
                try:
                    page.goto("https://www.xiaohongshu.com", wait_until="domcontentloaded", timeout=20000)
                    ok = "/login" not in page.url
                    results.append((name, ok))
                    if ok:
                        self._valid_profiles.add(name)
                except Exception:
                    results.append((name, False))
                finally:
                    context.close()
        finally:
            browser.close()
            pw.stop()
        return results

    def _wait_if_needed(self, profile_name):
        """频率控制"""
        now = time.time()
        last = self._last_request.get(profile_name, 0)
        gap = now - last
        if gap < REQUEST_INTERVAL:
            wait = REQUEST_INTERVAL - gap + random.uniform(0, 5)
            time.sleep(wait)
        self._last_request[profile_name] = time.time()

    def fetch_all_suggests(self, keywords, browser, state_file):
        """对全部关键词执行搜索采集，每个关键词用独立的 page，挂了自动重建"""
        results = {}
        for kw in keywords:
            try:
                context = browser.new_context(
                    storage_state=state_file,
                    viewport={"width": 1280, "height": 800},
                    locale="zh-CN",
                )
                page = context.new_page()
                page.add_init_script(INIT_SCRIPT)
            except Exception:
                print(f"    [{kw}] 创建浏览器失败，跳过")
                results[kw] = []
                time.sleep(5 + random.random() * 3)
                continue

            suggestions = fetch_search_suggest(page, kw)
            results[kw] = suggestions
            try:
                context.close()
            except Exception:
                pass
            time.sleep(SEARCH_INTERVAL + random.random() * 10)
        return results

    def fetch_all_homefeeds(self, page):
        """对指定 page 拉取首页推荐流"""
        return fetch_homefeed(page, HOME_FEED_COUNT)

    def collect_all(self, keywords):
        """一次性采集全部数据（遍历所有 profile）"""
        suggest_data = {}
        homefeed_data = {}

        valid = [p for p in self.profiles if p in self._valid_profiles]
        if not valid:
            valid = self.profiles[:]

        if not valid:
            print("  [!] 没有可用 profile，请先运行设置: python main.py --setup")
            return {"suggests": {}, "homefeeds": {}}

        pw = sync_playwright().start()
        search_browser = None
        homefeed_browser = None

        try:
            # ---- 搜索采集：用有头浏览器，方便处理验证码 ----
            print("  [→] 搜索阶段 (有头模式，如弹出验证码请扫码)...")
            search_browser = pw.chromium.launch(
                headless=False,
                args=[
                    '--disable-blink-features=AutomationControlled',
                    '--no-sandbox',
                    '--disable-dev-shm-usage',
                ],
            )
            primary = valid[0]
            state_file = _state_path(primary)
            # 先测试 profile 是否有效
            test_ctx = search_browser.new_context(
                storage_state=state_file,
                viewport={"width": 1280, "height": 800},
                locale="zh-CN",
            )
            test_page = test_ctx.new_page()
            test_page.add_init_script(INIT_SCRIPT)
            try:
                test_page.goto("https://www.xiaohongshu.com", wait_until="domcontentloaded", timeout=30000)
                test_page.wait_for_timeout(2000)
            except Exception as e:
                print(f"  [!] 导航到首页失败 ({primary}): {e}")
            login_expired = "/login" in test_page.url
            test_ctx.close()

            if login_expired:
                print(f"  [!] Profile '{primary}' 登录态已失效，跳过搜索")
            else:
                self._wait_if_needed(primary)
                suggest_data = self.fetch_all_suggests(keywords, search_browser, state_file)

            search_browser.close()
            search_browser = None

            # ---- 首页推荐流：用无头浏览器 ----
            homefeed_browser = pw.chromium.launch(
                headless=HEADLESS,
                args=[
                    '--disable-blink-features=AutomationControlled',
                    '--no-sandbox',
                    '--disable-dev-shm-usage',
                    '--disable-gpu',
                ],
            )
            for name in valid:
                print(f"  [→] 采集首页推荐流: {name} ...")
                state_file = _state_path(name)
                context = homefeed_browser.new_context(
                    storage_state=state_file,
                    viewport={"width": 1280, "height": 800},
                    locale="zh-CN",
                )
                page = context.new_page()
                page.add_init_script(INIT_SCRIPT)

                try:
                    page.goto("https://www.xiaohongshu.com", wait_until="domcontentloaded", timeout=30000)
                    page.wait_for_timeout(2000)
                except Exception as e:
                    print(f"  [!] 导航到首页失败 ({name}): {e}")

                if "/login" in page.url:
                    print(f"  [!] Profile '{name}' 登录态已失效，跳过")
                    self._valid_profiles.discard(name)
                    context.close()
                    continue

                self._valid_profiles.add(name)
                self._wait_if_needed(name)
                notes = self.fetch_all_homefeeds(page)
                homefeed_data[name] = notes
                print(f"  [✓] {name}: 采集到 {len(notes)} 条笔记")
                context.close()

        finally:
            if search_browser:
                try:
                    search_browser.close()
                except Exception:
                    pass
            if homefeed_browser:
                try:
                    homefeed_browser.close()
                except Exception:
                    pass
            pw.stop()

        return {
            "suggests": suggest_data,
            "homefeeds": homefeed_data,
        }


# ============================================================
#  快捷测试
# ============================================================

if __name__ == "__main__":
    print("=" * 50)
    print("小红书数据采集 — 连通性测试 (Playwright)")
    print("=" * 50)

    profiles = list_profiles()
    if not profiles:
        print("\n没有找到 profile，进入设置流程...")
        profiles = setup_profiles()
        if not profiles:
            print("未创建任何 profile，退出。")
            exit(1)

    print(f"\n已加载 {len(profiles)} 个 profile: {', '.join(profiles)}")

    f = Fetcher()
    f._valid_profiles = set(profiles)

    print("\n[1] 测试搜索联想词 (空搜索)...")
    pw = sync_playwright().start()
    browser = pw.chromium.launch(
        headless=HEADLESS,
        args=['--disable-blink-features=AutomationControlled'],
    )
    state_file = _state_path(profiles[0])
    context = browser.new_context(
        storage_state=state_file,
        viewport={"width": 1280, "height": 800},
        locale="zh-CN",
    )
    page = context.new_page()
    page.add_init_script(INIT_SCRIPT)
    page.goto("https://www.xiaohongshu.com", wait_until="domcontentloaded", timeout=30000)
    page.wait_for_timeout(2000)

    suggestions = fetch_search_suggest(page, "")
    print(f"  返回 {len(suggestions)} 个联想词: {suggestions[:10]}...")

    print(f"\n[2] 测试搜索联想词 ('过敏')...")
    suggestions = fetch_search_suggest(page, "过敏")
    print(f"  返回 {len(suggestions)} 个联想词: {suggestions[:10]}...")

    print(f"\n[3] 测试首页推荐流 ({profiles[0]})...")
    notes = fetch_homefeed(page, count=20)
    print(f"  返回 {len(notes)} 条笔记")
    if notes:
        print(f"  示例: {notes[0]['title'][:50]}...")

    context.close()
    browser.close()
    pw.stop()

    print("\n" + "=" * 50)
    print("测试完成")
