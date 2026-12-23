"""打包時複製「使用說明.txt」到發佈資料夾，標題寫上版本號（比對介面.py 的 VERSION）。

跟上一版比對：發佈紀錄/使用說明_v*.txt 是每一版發佈時的使用說明。
- 內容跟上一版相同 → 標題下加「（內容與上一版 vX 相同）」
- 內容不同 → 加一段【更新概覽】，內容取自 更新紀錄.txt 這一版的段落；沒寫就打包失敗。

用法：
  python 寫入使用說明.py 發佈\\報廢需求單比對     打包時用
  python 寫入使用說明.py --記錄                  發佈新版後，把這一版的使用說明存進 發佈紀錄/
"""
import re
import shutil
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # Windows 主控台預設不是 UTF-8

HERE = Path(__file__).resolve().parent
SRC = HERE / "使用說明.txt"
RECORDS = HERE / "發佈紀錄"
CHANGELOG = HERE / "更新紀錄.txt"


def vkey(v):
    """版本先後：1.4 < 1.4a < 1.4b < 1.5。"""
    return tuple((int(re.match(r"\d+", x).group()), re.sub(r"^\d+", "", x)) for x in v.split("."))


def body(text):
    """去掉標題兩行，只比對內文。"""
    return [l.rstrip() for l in text.replace("\r\n", "\n").split("\n")[2:]]


def previous(version):
    olds = []
    for p in RECORDS.glob("使用說明_v*.txt"):
        v = p.stem.split("_v", 1)[1]
        if vkey(v) < vkey(version):
            olds.append((vkey(v), v, p))
    return max(olds)[1:] if olds else (None, None)


def changelog(version):
    items, cur = [], None
    for line in CHANGELOG.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^\[v([\w.]+)\]\s*$", line)
        if m:
            cur = m.group(1)
        elif cur == version and line.strip().startswith("- "):
            items.append(line.strip())
    return items


def build(version):
    lines = SRC.read_text(encoding="utf-8").splitlines()
    title = f"報廢需求單比對 使用說明（v{version}）"
    head = [title, "=" * (len(title) * 2)]  # 中文字寬約兩個 =
    rest = lines[2:]
    prev, prev_path = previous(version)
    if prev is None:
        note = "（沒有上一版可比對）"
        extra = []
    elif body(prev_path.read_text(encoding="utf-8")) == body(SRC.read_text(encoding="utf-8")):
        note = f"（內容與上一版 v{prev} 相同）"
        extra = []
    else:
        items = changelog(version)
        if not items:
            sys.exit(f"使用說明內容跟 v{prev} 不同，但 更新紀錄.txt 沒有 [v{version}] 的段落，請先補上")
        note = f"（內容與上一版 v{prev} 不同，請看下面的更新概覽）"
        extra = ["", f"【更新概覽（v{prev} → v{version}）】", *items]
    if prev is None:
        return head + rest, note
    # 標題下面第一個空行之後插入
    return head + [note] + extra + rest, note


def main():
    version = re.search(r'^VERSION = "([^"]+)"', (HERE / "比對介面.py").read_text(encoding="utf-8"), re.M).group(1)
    if sys.argv[1:] == ["--記錄"]:
        RECORDS.mkdir(exist_ok=True)
        dest = RECORDS / f"使用說明_v{version}.txt"
        shutil.copyfile(SRC, dest)
        print(f"已記錄 {dest.name}")
        return
    out, note = build(version)
    dest = Path(sys.argv[1]) / "使用說明.txt"
    # newline=""：不要再讓 Windows 把 \n 換成 \r\n（否則變成 \r\r\n，記事本會每行多一個空行）
    dest.write_text("\r\n".join(out) + "\r\n", encoding="utf-8-sig", newline="")  # utf-8-sig：記事本開也不會亂碼
    assert b"\r\r" not in dest.read_bytes(), "使用說明換行重複"
    assert f"v{version}" in dest.read_text(encoding="utf-8-sig").splitlines()[0]
    print(f"使用說明.txt：{out[0]} {note}")


if __name__ == "__main__":
    main()
