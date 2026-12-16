"""把 scrap.js 壓成一行 javascript: 書籤，輸出 bookmarklet.txt、安裝書籤.html。用法：python build.py
（和「財產／物品移動」書籤分開；壓縮規則相同）
"""
import html
import re
from pathlib import Path
from urllib.parse import unquote

HERE = Path(__file__).resolve().parent


def minify(src: str) -> str:
    src = re.sub(r"/\*.*?\*/", " ", src, flags=re.S)  # scrap.js 只用 /* */ 註解，字串裡也沒有 /*
    lines = [ln.strip() for ln in src.splitlines()]
    return " ".join(ln for ln in lines if ln)


def bookmarklet(src: str) -> str:
    # % 和 # 在網址裡有特殊意義，先編碼，避免瀏覽器把書籤截斷
    return "javascript:" + minify(src).replace("%", "%25").replace("#", "%23")


PAGE = """<!DOCTYPE html>
<html lang="zh-Hant"><head><meta charset="utf-8"><title>安裝：報廢批次登錄書籤</title>
<style>body{{font:15px/1.7 sans-serif;max-width:820px;margin:24px auto;padding:0 16px}}
a.bm{{display:inline-block;padding:6px 14px;background:#a61e4d;color:#fff;border-radius:6px;text-decoration:none;font-weight:bold}}
textarea{{width:100%;height:120px;font:12px monospace}}</style></head><body>
<h2>安裝「報廢批次登錄」書籤</h2>
<p>這是報廢（減損）專用的書籤，和「財產／物品移動」書籤是分開的，兩個可以同時放在書籤列上。</p>
<p><b>方法一</b>：按 Ctrl+Shift+B 顯示書籤列，把下面的<b>紅色按鈕</b>拖到書籤列上。</p>
<p><a class="bm" href="{href}">報廢批次登錄</a></p>
<p><b>方法二</b>：在書籤列按右鍵 →「新增網頁」，名稱填「報廢批次登錄」，網址貼上下面整段（點一下框就會全選）。</p>
<textarea readonly onclick="this.select()">{text}</textarea>
<h3>使用方法</h3>
<ol>
<li>在「報廢需求單比對」程式做完第一輪檢查，按「<b>複製登錄清單</b>」。</li>
<li>在財產系統建好減損異動單（主檔的減損原因自己選），停在明細，<b>先不要按「新增」</b>。</li>
<li>點書籤，按「<b>從剪貼簿貼上</b>」（或在框裡按 Ctrl+V），填「<b>處理方式</b>」（整批相同，例如「銷毀」）。</li>
<li>在明細按「新增」，再按書籤的「<b>開始批次登錄</b>」。每一批書籤會：選編號 → 填分號起訖 → 搜尋 → 勾選 → 按「設定異動資料」→ 選處理方式 → 確定。</li>
<li>編號找不到、搜尋結果是空的（多半是已經報廢過），那一批會標 ❌，書籤繼續做下一批。</li>
<li>勾不上的（多半是已經處理過）會記下來、跳過，不會停下來；做完會列出「請到系統搜尋確認」的編號、分號。</li>
<li>處理方式在選項裡找不到或有好幾個像的，書籤會停下來請你手動選，選好自動繼續，後面的批次也會用你選的。</li>
<li>做完按「<b>複製結果</b>」，回比對程式按「<b>貼上登錄結果…</b>」，登錄不了的頁會標成「無法登錄」。</li>
<li>檢查後<b>自己</b>按「下一步」，在確認頁看過再按「完成」。</li>
</ol>
<h3>查無法登錄品項當時的減損單號</h3>
<ol>
<li>在比對程式按「② 登錄系統」狀態列的「<b>查當時單號…</b>」（會複製清單）。</li>
<li>到財產系統「物品管理」的異動單列表頁，切到「<b>入帳/取消入帳</b>」分頁。</li>
<li>點書籤，按「從剪貼簿貼上」，標題會變成「查當時單號」，按「<b>開始查詢</b>」。書籤每個分號查一次，只留異動類別是「減損」的單。</li>
<li>查完按「<b>複製結果</b>」，回到比對程式的視窗貼上、按「匯入」。單號和案名會寫進報表，同一張單的歸在一起。</li>
<li>書籤只會選編號、填分號、按搜尋讀結果，<b>不會</b>按入帳、查看、新增等任何按鈕。</li>
</ol>
<p style="color:#888">書籤只在你目前開著的系統頁面裡動作，不會把資料傳到其他地方。</p>
</body></html>
"""


def main():
    bm = bookmarklet((HERE / "scrap.js").read_text(encoding="utf-8"))
    (HERE / "bookmarklet.txt").write_text(bm, encoding="utf-8")
    # 給 mock_scrap.html?src=min 測試用：瀏覽器實際執行的內容（網址解碼後）
    (HERE / "_test_min.js").write_text(unquote(bm[len("javascript:"):]), encoding="utf-8")
    (HERE / "安裝書籤.html").write_text(PAGE.format(href=html.escape(bm, quote=True), text=html.escape(bm)), encoding="utf-8")
    print(f"bookmarklet.txt：{len(bm)} 字；安裝書籤.html 已產生")


if __name__ == "__main__":
    main()
