"""跑全部測試（或指定的幾個），最後列出哪些通過、哪些失敗。

用法：
  跑全部測試.bat                 全部
  跑全部測試.bat 多選 書籤       只跑檔名含「多選」或「書籤」的
完整輸出存在「輸出/測試紀錄.txt」。
"""
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
T = Path(__file__).resolve().parent
OUT = T / "輸出"
LIMIT = 180  # 每個測試最多幾秒（真的點擊，一個測試約 5～30 秒）

tests = sorted(T.glob("test_*.py"))
picks = sys.argv[1:]
if picks:
    tests = [t for t in tests if any(k in t.stem for k in picks)]
else:
    shutil.rmtree(OUT, ignore_errors=True)  # 全部重跑時從乾淨的狀態開始
OUT.mkdir(exist_ok=True)
if not tests:
    print("找不到符合的測試：", " ".join(picks))
    sys.exit(1)

print(f"共 {len(tests)} 個測試。測試會開程式視窗操作，跑完前請不要動滑鼠鍵盤、不要複製貼上。\n")
log = (OUT / "測試紀錄.txt").open("w", encoding="utf-8")
summary = []
t_all = time.time()
for t in tests:
    name = t.stem.removeprefix("test_")
    print(f"▶ {name} ...", end=" ", flush=True)
    t0 = time.time()
    try:
        p = subprocess.run([sys.executable, str(t)], cwd=T, capture_output=True, timeout=LIMIT,
                           env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        out = (p.stdout + p.stderr).decode("utf-8", "replace")
        code = p.returncode
    except subprocess.TimeoutExpired as e:
        out = ((e.stdout or b"") + (e.stderr or b"")).decode("utf-8", "replace") + f"\n逾時（{LIMIT} 秒）"
        code = 1
    secs = time.time() - t0
    status = {0: "通過", 2: "略過"}.get(code, "失敗")
    last = next((ln for ln in reversed(out.splitlines()) if ln.startswith("共 ")), "")
    print(f"{status}（{secs:.0f} 秒）{last}")
    if status == "失敗":
        bad_lines = [ln.strip() for ln in out.splitlines() if ln.startswith("  ✘ ") or "Error" in ln or "逾時" in ln]
        for ln in dict.fromkeys(bad_lines):  # 失敗項目在結尾會再列一次，只印一次
            print("     ", ln)
    summary.append((name, status))
    log.write(f"{'=' * 70}\n{name}：{status}（{secs:.0f} 秒）\n{'=' * 70}\n{out}\n")
log.close()

ok = sum(1 for _, s in summary if s == "通過")
bad = [n for n, s in summary if s == "失敗"]
skip = [n for n, s in summary if s == "略過"]
print(f"\n{'=' * 40}\n通過 {ok}／{len(summary)}，用時 {time.time() - t_all:.0f} 秒")
if skip:
    print("略過：", "、".join(skip))
if bad:
    print("失敗：", "、".join(bad))
print(f"完整輸出：{OUT / '測試紀錄.txt'}")
sys.exit(1 if bad else 0)
