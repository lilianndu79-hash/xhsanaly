"""
PyInstaller 打包脚本 — 将 xhsanaly 打包为单个 EXE
用法: python build_exe.py
输出: dist/xhsanaly.exe
"""

import os
import sys

PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
XHS_DIR = os.path.join(PROJECT_DIR, "xhsanaly")
DIST_DIR = os.path.join(PROJECT_DIR, "dist")

# jieba 词典位置
import jieba
JIEBA_DIR = os.path.dirname(jieba.__file__)

# 可选数据文件（存在才打包）
extra_datas = []
for fname in ["stopwords.txt", "user_dict.txt"]:
    fpath = os.path.join(XHS_DIR, fname)
    if os.path.exists(fpath):
        extra_datas.append(f'--add-data "{fpath}{os.pathsep}."')

cmd_parts = [
    "pyinstaller",
    "--onefile",
    "--console",
    "--name", "xhsanaly",
    "--paths", XHS_DIR,
    f'--add-data "{os.path.join(JIEBA_DIR, "dict.txt")}{os.pathsep}jieba"',
    "--hidden-import", "jieba",
    "--hidden-import", "jieba.analyse",
    "--hidden-import", "jieba.posseg",
    "--hidden-import", "jieba.finalseg",
    "--hidden-import", "encodings.idna",
    "--hidden-import", "playwright",
    "--hidden-import", "playwright.sync_api",
    "--hidden-import", "playwright.async_api",
    "--hidden-import", "greenlet",
    "--hidden-import", "pyee",
    *extra_datas,
    "--distpath", DIST_DIR,
    "--workpath", os.path.join(PROJECT_DIR, "build_temp"),
    "--specpath", PROJECT_DIR,
    os.path.join(XHS_DIR, "main.py"),
]

cmd = " ".join(cmd_parts).replace("\n", " ").strip()

if __name__ == "__main__":
    print("=" * 55)
    print("  小红书热点分析 — PyInstaller 打包")
    print("=" * 55)
    print(f"\n  jieba 目录: {JIEBA_DIR}")
    print(f"  源码目录:   {XHS_DIR}")
    print(f"  输出目录:   {DIST_DIR}")
    print(f"\n  开始打包，请稍候...\n")

    # 清理旧构建
    import shutil
    for path in [os.path.join(PROJECT_DIR, "build_temp"),
                 DIST_DIR,
                 os.path.join(PROJECT_DIR, "xhsanaly.spec")]:
        if os.path.exists(path):
            if os.path.isdir(path):
                shutil.rmtree(path)
            else:
                os.remove(path)

    result = os.system(cmd)

    if result == 0:
        exe_path = os.path.join(DIST_DIR, "xhsanaly.exe")
        size_mb = os.path.getsize(exe_path) / (1024 * 1024)
        print(f"\n{'=' * 55}")
        print(f"  [OK] 打包成功!")
        print(f"  输出: {exe_path}")
        print(f"  大小: {size_mb:.1f} MB")
        print(f"{'=' * 55}")
        print(f"\n  分发给组员后，对方首次双击运行会：")
        print(f"  1. 自动下载浏览器组件 (~150MB，仅一次)")
        print(f"  2. 弹出浏览器窗口扫码登录")
        print(f"  3. 之后每次运行直接进入分析界面")
    else:
        print(f"\n  [!] 打包失败，退出码: {result}")
        sys.exit(1)
