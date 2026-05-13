"""
分析引擎 — 分词 / 词频 / 跨运行增量 / 互动加权
"""

import re
import os
from collections import Counter
from config import (
    DEFAULT_STOP_WORDS, STOP_WORDS_FILE,
    MIN_FREQ_THRESHOLD, TOP_N_DISPLAY,
)

# 只保留包含汉字的词，过滤纯英文/数字
_RE_HAS_CJK = re.compile(r"[一-鿿]")


# ---------- 停用词 ----------

def _load_stop_words():
    words = set(DEFAULT_STOP_WORDS)
    if os.path.exists(STOP_WORDS_FILE):
        with open(STOP_WORDS_FILE, "r", encoding="utf-8") as f:
            for line in f:
                w = line.strip()
                if w:
                    words.add(w)
    return words


_STOP_WORDS = _load_stop_words()


# ---------- 文本清洗 ----------

_RE_HTML = re.compile(r"<[^>]+>")
_RE_EMOJI = re.compile(
    r"[\U0001F600-\U0001F64F"      # Emoticons
    r"\U0001F300-\U0001F5FF"       # Misc Symbols
    r"\U0001F680-\U0001F6FF"       # Transport
    r"\U0001F1E0-\U0001F1FF"       # Flags
    r"\U00002702-\U000027B0"       # Dingbats
    r"☀-➿"               # Misc symbols
    r"⭐-⭕"               # Stars/circles
    r"︀-️"               # Variation selectors
    r"‍"                      # ZWJ
    r"⏩-⏺"               # Media controls
    r"〰"                      # Wavy dash
    r"]+",
    re.UNICODE,
)
_RE_SPECIAL = re.compile(r"[#@¥$%^&*()（）【】\[\]{}|\\:：;；'\"'，。、《》<>\s]+")


def clean_text(text):
    if not text:
        return ""
    text = _RE_HTML.sub(" ", text)
    text = _RE_EMOJI.sub(" ", text)
    text = _RE_SPECIAL.sub(" ", text)
    return text.strip().lower()


# ---------- 分词 ----------

def _init_jieba():
    import jieba
    user_dict = os.path.join(os.path.dirname(os.path.abspath(__file__)), "user_dict.txt")
    if os.path.exists(user_dict):
        jieba.load_userdict(user_dict)
    return jieba


def segment(text):
    if not text:
        return []
    jieba = _init_jieba()
    words = jieba.lcut(text)
    result = []
    for w in words:
        w = w.strip()
        if not w or len(w) < 2:
            continue
        if w.isdigit():
            continue
        if w in _STOP_WORDS:
            continue
        if not _RE_HAS_CJK.search(w):   # 必须包含汉字
            continue
        result.append(w)
    return result


def extract_keywords(texts, top_n=TOP_N_DISPLAY):
    if not texts:
        return []
    jieba = _init_jieba()
    combined = " ".join(texts)
    if not combined.strip():
        return []
    try:
        kw = jieba.analyse.textrank(combined, topK=top_n, withWeight=True)
        return [(w, round(weight, 4)) for w, weight in kw]
    except Exception:
        return []


# ---------- 词频统计 ----------

def word_frequency(texts):
    """纯文本词频统计"""
    if not texts:
        return []
    counter = Counter()
    for t in texts:
        cleaned = clean_text(t)
        words = segment(cleaned)
        counter.update(words)
    return counter.most_common(TOP_N_DISPLAY * 3)


def word_frequency_weighted(texts_with_engage):
    """
    带互动加权的词频统计。
    texts_with_engage: [("文本", {"liked": int, ...}), ...]
    权重 = 1.0 + log(1 + liked + collected*2 + comment*3 + share*4) * 0.1
    """
    if not texts_with_engage:
        return []
    counter = Counter()
    for text, engage in texts_with_engage:
        cleaned = clean_text(text)
        words = segment(cleaned)
        # 互动加权
        total_engage = (
            engage.get("liked", 0) +
            engage.get("collected", 0) * 2 +
            engage.get("comment", 0) * 3 +
            engage.get("share", 0) * 4
        )
        import math
        weight = 1.0 + math.log(1 + total_engage) * 0.1 if total_engage > 0 else 1.0
        for w in words:
            counter[w] += weight
    return counter.most_common(TOP_N_DISPLAY * 3)


def word_frequency_from_keywords(keyword_lists):
    """搜索联想词直接统计（不经过分词）"""
    counter = Counter()
    for kw, suggestions in keyword_lists.items():
        for s in suggestions:
            counter[s] += 1
            parts = segment(s)
            for p in parts:
                counter[p] += 0.5
    return counter.most_common(int(TOP_N_DISPLAY * 1.5))


# ---------- 平台热点 ----------

def platform_hotspots(homefeeds):
    """
    多账号首页推荐流 → 交叉高频词（含互动加权）。
    返回: [(word, score, account_count), ...]
    """
    if not homefeeds:
        return []

    per_account = {}
    for acc_name, notes in homefeeds.items():
        texts_with_engage = []
        texts_plain = []
        for n in notes:
            combined = n.get("title", "") + " " + n.get("content", "")
            tags_text = " ".join(n.get("tags", []))
            full_text = combined + " " + tags_text
            engage = n.get("engage", {})
            texts_with_engage.append((full_text, engage))
            texts_plain.append(full_text)
        # 使用加权词频
        wf = word_frequency_weighted(texts_with_engage)
        if not wf:
            wf = word_frequency(texts_plain)
        per_account[acc_name] = wf

    # 跨账号加权
    word_scores = {}
    word_accounts = {}
    for acc_name, wf_list in per_account.items():
        for word, freq in wf_list:
            if word not in word_scores:
                word_scores[word] = 0
                word_accounts[word] = set()
            word_scores[word] += freq
            word_accounts[word].add(acc_name)

    results = []
    for word, score in word_scores.items():
        coverage = len(word_accounts[word])
        adjusted_score = score * (1 + 0.5 * coverage)
        results.append((word, round(adjusted_score, 1), coverage))

    results.sort(key=lambda x: x[1], reverse=True)
    return results[:TOP_N_DISPLAY]


# ---------- 跨运行增量分析 ----------

def compute_growth(current_freq, previous_run_freq):
    """
    本次词频 vs 上次运行词频 → 增长率排名。
    current_freq: [(word, freq), ...]
    previous_run_freq: {word: freq}  来自 previous_run.json（首次运行为空）
    返回: [(word, current_freq, growth_rate), ...] 按增长率降序
    """
    if not current_freq:
        return []

    has_history = bool(previous_run_freq)

    results = []
    for word, freq in current_freq:
        if freq < MIN_FREQ_THRESHOLD:
            continue
        prev = previous_run_freq.get(word, 0)
        if prev > 0:
            rate = round((freq - prev) / prev, 2)
        else:
            # 新出现的词：有历史记录时记为"新词"，无历史时不计入增量
            rate = float(freq) if has_history else 0
        if rate > 0:
            results.append((word, freq, rate))

    results.sort(key=lambda x: x[2], reverse=True)
    return results[:TOP_N_DISPLAY]


# ---------- 统一入口 ----------

def analyze(collect_data, previous_run_freq):
    """
    一站式分析。
    collect_data: Fetcher.collect_all() 的返回值
    previous_run_freq: storage.load_previous_run() 的返回值（dict）
    返回: {
        "search_hotspots": [(word, freq), ...],
        "platform_hotspots": [(word, score, accounts), ...],
        "trending_hotspots": [(word, freq, growth_rate), ...],
        "current_freq": {word: freq, ...},   # 供保存到 previous_run.json
        "has_history": bool,
    }
    """
    # 1. 搜索热点
    suggests = collect_data.get("suggests", {})
    all_suggest_text = []
    for kw, suggestions in suggests.items():
        all_suggest_text.extend(suggestions)
    search_keywords = extract_keywords(all_suggest_text)
    if search_keywords:
        search_hotspots = [(w, round(f, 1)) for w, f in search_keywords]
    else:
        search_words = word_frequency_from_keywords(suggests)
        search_hotspots = [(w, round(f, 1)) for w, f in search_words[:TOP_N_DISPLAY]]

    # 2. 平台热点
    homefeeds = collect_data.get("homefeeds", {})
    platform = platform_hotspots(homefeeds)

    # 3. 增量热点 — 当前 vs 上次运行
    all_texts = all_suggest_text + [
        n.get("title", "") + " " + n.get("content", "")
        for notes in homefeeds.values()
        for n in notes
    ]
    # 也加入带互动的加权词频
    all_weighted = []
    for notes in homefeeds.values():
        for n in notes:
            text = n.get("title", "") + " " + n.get("content", "")
            all_weighted.append((text, n.get("engage", {})))
    current_wf = word_frequency_weighted(all_weighted) if all_weighted else word_frequency(all_texts)
    current_freq_dict = {w: round(f, 1) for w, f in current_wf}

    has_history = bool(previous_run_freq)
    if has_history:
        trending = compute_growth(current_wf, previous_run_freq)
    else:
        trending = []  # 首次运行，无增量数据

    # 排除词：搜索关键词中的泛词，不含真正的分析热点
    exclude_words = {
        "社会新闻", "民生", "今日热点", "最新新闻", "最新政策",
    }

    # 过滤各热点列表
    search_hotspots = [(w, f) for w, f in search_hotspots if w not in exclude_words]
    platform = [(w, s, a) for w, s, a in platform if w not in exclude_words]
    trending = [(w, f, r) for w, f, r in trending if w not in exclude_words]

    return {
        "search_hotspots": search_hotspots,
        "platform_hotspots": platform,
        "trending_hotspots": trending,
        "current_freq": current_freq_dict,
        "has_history": has_history,
    }


if __name__ == "__main__":
    test_texts = [
        "五一旅游特种兵打卡北京故宫长城",
        "过敏性鼻炎春季花粉过敏怎么办",
        "鼻炎患者必看春季防护指南",
    ]
    print("词频测试:")
    for w, f in word_frequency(test_texts):
        print(f"  {w}: {f}")

    print("\nTextRank:")
    for w, s in extract_keywords(test_texts):
        print(f"  {w}: {s}")
