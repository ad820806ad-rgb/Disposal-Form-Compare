"""測試共用的工具：工作資料夾、假清冊、檢查、操作介面。

每個測試都在「測試/輸出/<測試名稱>」裡跑（報表、人工確認紀錄、辨識暫存都寫在那裡），
不會碰到程式資料夾裡真實的需求單掃描、清冊、減損單。只用「測試/假資料」裡的假檔。
"""
from __future__ import annotations

import ctypes
import shutil
import sys
import time
import traceback
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

T = Path(__file__).resolve().parent  # 測試資料夾
P = T.parent                         # 程式資料夾
D = T / "假資料"
OUT = T / "輸出"
SHARED_CACHE = OUT / "_共用辨識暫存"  # 假需求單辨識一次就好，各測試共用
sys.path.insert(0, str(P))

import 報廢比對 as core  # noqa: E402

FORMS_PDF = D / "假需求單.pdf"      # 3 頁：第1頁 123 正確、第2頁 123 單價／型式填錯、第3頁 999（減損單沒有）
HARD_PDF = D / "假需求單_歪斜.pdf"  # 同樣內容，掃描比較歪
LEDGER_PDF = D / "假減損單.pdf"     # 1 筆：123456789-0000123 AAA BBB CCC 8,888

_fails: list[str] = []
_count = [0]


# ---------- 檢查
def section(title):
    print(f"\n■ {title}", flush=True)


def check(cond, label, detail=""):
    _count[0] += 1
    if cond:
        print(f"  ✔ {label}", flush=True)
    else:
        _fails.append(label)
        print(f"  ✘ {label}" + (f"\n      實際：{detail}" if detail != "" else ""), flush=True)
    return bool(cond)


def eq(actual, expected, label):
    return check(actual == expected, label, f"{actual!r}（應該是 {expected!r}）")


def has(text, part, label):
    return check(part in str(text), label, f"{str(text)[:200]!r} 裡沒有 {part!r}")


def finish():
    print(f"\n共 {_count[0]} 項檢查，{len(_fails)} 項失敗", flush=True)
    for f in _fails:
        print(f"  ✘ {f}")
    sys.exit(1 if _fails or not _count[0] else 0)


# ---------- 工作資料夾、假資料
def register_rows(override=None):
    """假財產清冊：123、124 現存（124 和 123 是一樣的品項），999 已減損。override = {分號: {欄位: 值}}"""
    rows = [["123456789", "123", "AAA", "BBB", "CCC", 8888, "現存", "101/01/01", "101/01/01"],
            ["123456789", "124", "AAA", "BBB", "CCC", 8888, "現存", "101/01/01", "101/01/01"],
            ["123456789", "999", "AAA", "BBB", "CCC", 8888, "減損", "101/01/01", "101/01/01"]]
    head = ["財產編號", "分號", "財產名稱", "廠牌", "型式規格", "帳面價值", "資料狀態", "入帳日期", "購置日期"]
    for r in rows:
        for k, v in (override or {}).get(r[1], {}).items():
            r[head.index(k)] = v
    return head, rows


def write_register(folder: Path, override=None, extra_rows=()):
    from openpyxl import Workbook
    folder.mkdir(parents=True, exist_ok=True)
    head, rows = register_rows(override)
    wb = Workbook()
    ws = wb.active
    ws.append(["財產清冊（測試假資料）"])
    ws.append([])
    ws.append(head)
    for r in [*rows, *extra_rows]:
        ws.append(r)
    wb.save(folder / "假財產清冊.xlsx")
    return folder


def workdir(name, forms=(FORMS_PDF,), register_override=None, cache=True):
    """建立「測試/輸出/<name>」：需求單掃描、清冊、減損單各一個子資料夾（和程式預設的資料夾名稱相同）。"""
    w = OUT / name
    shutil.rmtree(w, ignore_errors=True)
    w.mkdir(parents=True)
    core.HERE = w
    (w / "需求單掃描").mkdir()
    for f in forms:
        shutil.copy(f, w / "需求單掃描")
    (w / "減損單").mkdir()
    shutil.copy(LEDGER_PDF, w / "減損單")
    write_register(w / "清冊", register_override)
    if cache and SHARED_CACHE.exists():
        shutil.copytree(SHARED_CACHE, w / core.CACHE_DIR)
    return w


def save_shared_cache(w: Path):
    src = w / core.CACHE_DIR
    if src.exists() and not SHARED_CACHE.exists():
        shutil.copytree(src, SHARED_CACHE)


# ---------- 介面
def walk(w):
    yield w
    for c in w.winfo_children():
        yield from walk(c)


class UI:
    """開程式、等辨識完、找按鈕。出錯或逾時就關掉程式並記成失敗，不會卡住。"""

    def __init__(self, name, timeout=300, **kw):
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
        self.w = workdir(name, **kw)
        import 比對介面 as ui
        self.ui = ui
        self.msgs = []
        mb = ui.messagebox
        mb.showinfo = lambda *a, **k: self.msgs.append(("info", *a[:2]))
        mb.showwarning = lambda *a, **k: self.msgs.append(("warning", *a[:2]))
        mb.showerror = lambda *a, **k: self.msgs.append(("error", *a[:2]))
        mb.askokcancel = lambda *a, **k: (self.msgs.append(("ask", *a[:2])), True)[1]
        mb.askyesno = lambda *a, **k: (self.msgs.append(("ask", *a[:2])), True)[1]
        self.app = ui.App()
        self.app.report_callback_exception = self._exc
        self.timeout = timeout

    # 執行
    def _exc(self, typ, val, tb):
        traceback.print_exception(typ, val, tb)
        check(False, f"程式出錯：{typ.__name__}: {val}")
        self.close()

    def close(self):
        save_shared_cache(self.w)
        try:
            for job in self.app.tk.call("after", "info"):  # 程式還排著的計時器一起取消，關掉後才不會報錯
                self.app.after_cancel(job)
            self.app.destroy()
        except Exception:
            pass

    def run(self, first):
        """first(self) 是第一個步驟；每個步驟做完要呼叫下一步，最後呼叫 self.close()。"""
        def boom():
            check(False, f"逾時（{self.timeout} 秒）")
            self.close()
        self.app.after(300, lambda: first(self))
        self.app.after(self.timeout * 1000, boom)
        self.app.mainloop()

    def start(self, first_round, then):
        self.app.start(first_round)
        self.wait_done(then)

    def wait_done(self, then):
        a = self.app
        if a.final is None or not a.q.empty() or (a.thread and a.thread.is_alive()):
            a.after(200, lambda: self.wait_done(then))
            return
        a.after(300, lambda: then(self))

    def wait(self, cond, then, label, limit=60, _t0=None):
        t0 = _t0 or time.time()
        if cond():
            return then(self)
        if time.time() - t0 > limit:
            check(False, f"等不到：{label}")
            return self.close()
        self.app.after(100, lambda: self.wait(cond, then, label, limit, t0))

    # 讀畫面
    def rows(self):
        """左側清單每一頁：(已修改, 頁, 編號-分號, 結果, 說明)"""
        tv = self.app.tree
        return [tv.item(i, "values") for i in tv.get_children() if i.isdigit()]

    def results(self):
        return [r[3] for r in self.rows()]

    def fields(self):
        """右下欄位明細：(欄位, 需求單, 減損單, 清冊, 結果, 說明)"""
        tv = self.app.tree_f
        return [tv.item(i, "values") for i in tv.get_children()]

    def field(self, name):
        return next((v for v in self.fields() if v[0] == name), None)

    def chips(self):
        return {k: int(c.cget("text").split()[-1]) for k, c in self.app.chips.items()}

    def card(self, i):
        """第 i 步的狀態文字（步驟面板）。"""
        return self.app.panels[i]["status"].cget("text")

    def last_msg(self):
        return self.msgs[-1][2] if self.msgs else ""

    # 操作
    def select(self, *idxs):
        self.app.tree.selection_set([str(i) for i in idxs])
        self.app.tree.focus(str(idxs[-1]))
        self.app.update()

    def dialogs(self):
        return [w for w in self.app.winfo_children() if isinstance(w, self.ui.tk.Toplevel)]

    def close_dialogs(self):
        for d in self.dialogs():
            d.destroy()
        self.app.update()

    def button(self, parent, text):
        return next(w for w in walk(parent) if isinstance(w, self.ui.ttk.Button) and w.cget("text") == text)

    def paste_results(self, text):
        """「貼上登錄結果…」：貼上、按匯入。"""
        a = self.app
        a.clipboard_clear()
        a.clipboard_append(text)
        a.paste_reg_results()
        a.update()
        self.button(self.dialogs()[-1], "匯入").invoke()
        a.update()

    def correct(self, idx, sub=None, code=None, button="確定"):
        """「更正編號／分號」：改值（None＝不改）後按確定／還原成辨識值。"""
        a = self.app
        self.select(idx)
        a.correct_key()
        a.update()
        dlg = self.dialogs()[-1]
        ents = [w for w in walk(dlg) if isinstance(w, self.ui.ttk.Entry)]
        for e, v in ((ents[0], code), (ents[1], sub)):
            if v is not None:
                e.delete(0, "end")
                e.insert(0, v)
        self.button(dlg, button).invoke()
        a.update()

    def shot(self, name):
        """存畫面截圖到工作資料夾（看版面用，不影響結果）。"""
        from PIL import ImageGrab
        a = self.app
        a.attributes("-topmost", True)
        a.lift()
        a.update()
        a.after(400)
        a.update()
        x, y = a.winfo_rootx(), a.winfo_rooty()
        ImageGrab.grab(bbox=(x, y, x + a.winfo_width(), y + a.winfo_height())).save(self.w / name)
