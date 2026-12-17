"""打包時複製「使用說明.txt」到發佈資料夾，標題寫上版本號（比對介面.py 的 VERSION）。

用法：python 寫入使用說明.py 發佈\\報廢需求單比對
"""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # Windows 主控台預設不是 UTF-8

HERE = Path(__file__).resolve().parent
version = re.search(r'^VERSION = "([^"]+)"', (HERE / "比對介面.py").read_text(encoding="utf-8"), re.M).group(1)
lines = (HERE / "使用說明.txt").read_text(encoding="utf-8").splitlines()
title = f"報廢需求單比對 使用說明（v{version}）"
lines[0] = title
lines[1] = "=" * (len(title) * 2)  # 中文字寬約兩個 =
dest = Path(sys.argv[1]) / "使用說明.txt"
dest.write_text("\r\n".join(lines) + "\r\n", encoding="utf-8-sig")  # 記事本開也不會亂碼
assert f"v{version}" in dest.read_text(encoding="utf-8-sig").splitlines()[0]
print(f"使用說明.txt：{title}")
