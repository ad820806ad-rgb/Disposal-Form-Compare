"""報廢需求單比對 — 視窗介面。

整套報廢流程：
  ① 第一輪檢查：辨識需求單，和清冊比對（登錄系統前先找出填錯的、已報廢過的）
  ② 登錄系統：複製登錄清單給財產系統的書籤；登錄不了的把結果貼回來，標成「無法登錄」
  ③ 下載減損單：從系統下載物品減損單 PDF，放進減損單資料夾
  ④ 第二輪比對：和減損單、清冊比對
辨識結果會暫存，第二輪不用重新辨識。檢查後可把判斷錯誤的欄位或整頁標記為「已確認無誤」，
紀錄會保存，下次執行自動沿用。全部在本機執行。
"""
from __future__ import annotations

import ctypes
import json
import os
import queue
import sys
import threading
import time
import traceback
import tkinter as tk
import tkinter.font  # noqa: F401  （tk.font 需要先匯入）
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import pymupdf
from PIL import Image, ImageDraw, ImageFont, ImageTk

import 報廢比對 as core

OK, DIFF, CHECK, CONFIRMED, EXCLUDED, FIXED, NOTREG = (
    core.OK, core.DIFF, core.CHECK, core.CONFIRMED, core.EXCLUDED, core.FIXED, core.NOTREG)
SKIPPED = core.SKIPPED
ALL = (*core.STATUSES, *SKIPPED)
# 已確認無誤、已修改和「一致」同樣用綠色，畫面比較單純；文字仍會標示狀態
FG = {OK: "#1e7b34", DIFF: "#c0392b", CHECK: "#a86a00", CONFIRMED: "#1e7b34", FIXED: "#1e7b34", EXCLUDED: "#8a8a8a",
      NOTREG: "#5b4a8a"}
BG = {OK: "#e6f4ea", DIFF: "#fdecea", CHECK: "#fff4d6", CONFIRMED: "#e6f4ea", FIXED: "#e6f4ea", EXCLUDED: "#ededed",
      NOTREG: "#eeeaf6", "running": "#eef3fb"}
BOX_RGB = {OK: (46, 160, 67), DIFF: (220, 53, 69), CHECK: (230, 160, 0), CONFIRMED: (46, 160, 67), FIXED: (46, 160, 67)}
BOX_OK, BOX_EMPTY = "☑", "☐"  # 已修改欄的勾選框
UI_FONT = "Microsoft JhengHei UI"
CARD_BG = "#ffffff"
ACCENT = "#2f6fd6"
CARDS = [
    ("① 第一輪檢查", "辨識需求單，和清冊比對。\n填錯的先改紙本；已報廢過的標「無法登錄」。"),
    ("② 登錄系統", "複製登錄清單，到財產系統用書籤批次登錄；\n登錄不了的，把書籤的結果貼回來。"),
    ("③ 下載減損單", "從財產系統下載物品減損單 PDF，\n放進減損單資料夾。"),
    ("④ 第二輪比對", "和減損單、清冊比對，\n確認登錄進系統的都正確。"),
]


LAYOUT_FILE = "介面設定.json"  # 分隔線位置、資料夾設定有沒有展開
# 欄位表排序：有問題的排前面
FIELD_ORDER = {DIFF: 0, CHECK: 1, CONFIRMED: 2, FIXED: 2, OK: 3}


class Tooltip:
    """滑鼠停在元件上一下，顯示說明（text 可以是函式，顯示時才取值）。"""

    def __init__(self, widget, text, delay=500):
        self.w, self.text, self.delay, self.tip, self.job = widget, text, delay, None, None
        widget.bind("<Enter>", self._enter, add="+")
        widget.bind("<Leave>", self._leave, add="+")
        widget.bind("<ButtonPress>", self._leave, add="+")

    def _enter(self, _e):
        self._leave()
        self.job = self.w.after(self.delay, self._show)

    def _leave(self, _e=None):
        if self.job:
            self.w.after_cancel(self.job)
            self.job = None
        if self.tip:
            self.tip.destroy()
            self.tip = None

    def _show(self):
        self.job = None
        text = self.text() if callable(self.text) else self.text
        if not text:
            return
        self.tip = tk.Toplevel(self.w)
        self.tip.wm_overrideredirect(True)
        self.tip.geometry(f"+{self.w.winfo_rootx() + 8}+{self.w.winfo_rooty() + self.w.winfo_height() + 4}")
        tk.Label(self.tip, text=text, bg="#ffffe0", relief="solid", bd=1, font=(UI_FONT, 9),
                 justify="left", padx=6, pady=3).pack()


def _font(size):
    for name in ("msjh.ttc", "msjhbd.ttc", "mingliu.ttc"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default()


def fmt_secs(s):
    s = int(s)
    return f"{s // 60}:{s % 60:02d}"


# ---------------------------------------------------------------- 背景工作


class RegisterCache:
    """清冊不常變：程式一開就在背景預先載入，比對時直接用。
    用檔名＋修改時間＋大小判斷，清冊檔案換了或改過才重新讀。比對時清冊只讀不改，可以重複使用。"""

    class _Load:
        def __init__(self, key):
            self.key, self.value, self.error = key, None, None
            self.done = threading.Event()

    def __init__(self, on_loaded):
        self.lock = threading.Lock()
        self.cur = None
        self.on_loaded = on_loaded  # 在背景執行緒呼叫 (key, value, error)

    @staticmethod
    def signature(files):
        sig = []
        for p in files:
            try:
                st = p.stat()
                sig.append((str(p), st.st_mtime_ns, st.st_size))
            except OSError:
                sig.append((str(p), 0, 0))
        return tuple(sig)

    def preload(self, files):
        """開始在背景讀（同樣的檔案已經讀好或正在讀就不重讀）。回傳這次的載入紀錄。"""
        key = self.signature(files)
        with self.lock:
            if self.cur is not None and self.cur.key == key:
                return self.cur
            ld = self.cur = self._Load(key)
        if not files:  # 沒有清冊：不用讀
            ld.done.set()
            return ld

        def run():
            try:
                ld.value = core.load_register(files)
            except Exception as e:  # 讀不了（例如檔案壞掉）：下次再試
                ld.error = e
                with self.lock:
                    if self.cur is ld:
                        self.cur = None
            ld.done.set()
            self.on_loaded(key, ld.value, ld.error)

        threading.Thread(target=run, daemon=True).start()
        return ld

    def get(self, files):
        """比對用（在背景執行緒呼叫）：已經預先載入好就直接回傳，還在讀就等它讀完。"""
        ld = self.preload(files)
        ld.done.wait()
        if ld.error is not None:
            raise ld.error
        return ld.value

    def current(self):
        with self.lock:
            return self.cur


def worker(first_round, form_files, ledger_files, register_files, ov: core.Overrides,
           stop: threading.Event, q: queue.Queue, reg_cache: "RegisterCache | None" = None):
    """在背景執行緒跑辨識與比對；用 queue 把進度送回畫面。報表由畫面端產生（要套用人工確認）。
    first_round=True 時不讀減損單、只和清冊比對。辨識過的掃描檔直接用暫存，不重新辨識。"""
    try:
        ledger = None
        if not first_round:
            ledger = []
            for p in ledger_files:
                ledger += core.read_ledger(p)
        # 沒有清冊時是 None：入帳日期不比對。清冊通常在開程式時已經預先載入好了
        register = reg_cache.get(register_files) if reg_cache else core.load_register(register_files)
        q.put(("ledger", None if ledger is None else len(ledger), len(register) if register is not None else None))

        plan = []
        for p in form_files:
            cached = core.load_cached_forms(p)
            plan.append((p, cached, None if cached is not None else pymupdf.open(p)))
        q.put(("total", sum(len(c) if c is not None else len(d) for _p, c, d in plan),
               sum(len(c) for _p, c, _d in plan if c is not None)))

        matcher = core.Matcher(ledger, register)

        def finish(idx, f):
            ov.apply_correction(f)
            row, det = core.skip_row(f, ov), []
            if row is None:
                row, det = matcher.check(f)
            q.put(("page_done", idx, row, det))

        idx = 0
        for p, cached, doc in plan:
            if cached is not None:
                for f in cached:
                    if stop.is_set():
                        q.put(("stopped",))
                        return
                    q.put(("page_start", idx, p.name, f.page, f.preview))
                    finish(idx, f)
                    idx += 1
                continue
            results = []
            for pno, page in enumerate(doc, 1):
                if stop.is_set():
                    q.put(("stopped",))
                    return
                f = core.process_page(
                    page, p.name, pno,
                    on_render=lambda img, i=idx, n=p.name, pg=pno: q.put(("page_start", i, n, pg, img)))
                results.append(f)
                finish(idx, f)
                idx += 1
            core.save_cached_forms(p, results)

        unmatched = [it for it in (ledger or []) if not it.matched_by]
        q.put(("done", ledger, unmatched, core.ledger_self_check(ledger or []), register))
    except Exception:
        q.put(("error", traceback.format_exc()))


# ---------------------------------------------------------------- 畫面


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("報廢需求單比對")
        # 圖示：打包成 exe 時在解壓目錄（_MEIPASS），開發時在程式旁
        icon = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)) / "icon.ico"
        if icon.exists():
            self.iconbitmap(default=str(icon))
        self.minsize(1100, 720)
        self.state("zoomed")  # 最大化，避免被工作列擋住
        for name in ("TkDefaultFont", "TkTextFont", "TkHeadingFont", "TkMenuFont"):
            tk.font.nametofont(name).configure(family=UI_FONT, size=10)

        self.q = queue.Queue()
        self.stop_evt = threading.Event()
        self.thread = None
        self.results = {}       # idx -> (row, details)，程式原始判定
        self.raw_pages = {}     # idx -> 尚未辨識完的預覽圖
        self.ov = core.Overrides(core.HERE / core.OVERRIDE_FILE)
        self.final = None       # 完成後的 (ledger, unmatched, self_probs, register)；第一輪 ledger 是 None
        self.first_round = True  # 目前的結果是第一輪檢查還是第二輪比對
        self.copied = False     # 這次第一輪的登錄清單複製過了
        self.shown = None       # 目前預覽的頁 idx
        self.sel_field = None
        self.total = 0
        self.done_pages = 0
        self.t0 = None
        self.report = None
        self.dirty = False      # 報表產生後又有人工確認變更
        self.multi_files = False
        self._photo = None
        self._img_h = 0
        self._zoom = 1.0
        self._resize_job = None
        self.font_tag = _font(20)
        self.font_banner = _font(40)

        self._build()
        self._refresh_counts_of_inputs()
        self.after(100, self._poll)
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.bind("<FocusIn>", self._on_focus_in)

    # ---------- 版面
    def _build(self):
        style = ttk.Style(self)
        style.configure("Treeview", rowheight=26)
        style.configure("Treeview.Heading", font=(UI_FONT, 10, "bold"))
        style.configure("Accent.TButton", font=(UI_FONT, 11, "bold"))
        style.configure("Big.TLabel", font=(UI_FONT, 11))
        style.configure("Act.TButton", width=-4, padding=(8, 3))  # 下方動作按鈕：寬度跟著文字

        # 資料夾：平常只顯示一列摘要；按「資料夾設定」才展開路徑（路徑很少改，不佔畫面）
        self.var_forms = tk.StringVar(value=str(core.HERE / "需求單掃描"))
        self.var_register = tk.StringVar(value=str(core.HERE / "清冊"))
        self.var_ledger = tk.StringVar(value=str(core.HERE / "減損單"))
        fold = ttk.Frame(self, padding=(12, 6, 12, 0))
        fold.pack(fill="x")
        self._fold_row = fold
        self.lbl_forms_n = self._folder_chip(fold, "需求單掃描", self.var_forms)
        self.lbl_register_n = self._folder_chip(fold, "清冊", self.var_register)
        self.lbl_ledger_n = self._folder_chip(fold, "減損單", self.var_ledger)
        self.btn_folders = ttk.Button(fold, text="資料夾設定 ▾", command=self._toggle_folders)
        self.btn_folders.pack(side="right")
        self.folder_grid = ttk.Frame(self, padding=(12, 4, 12, 0))
        self._path_row(self.folder_grid, 0, "需求單掃描資料夾", self.var_forms)
        self._path_row(self.folder_grid, 1, "清冊資料夾", self.var_register)
        self._path_row(self.folder_grid, 2, "減損單資料夾", self.var_ledger)
        self.folder_grid.columnconfigure(1, weight=1)

        # 流程：四個步驟（精簡：標題＋按鈕一列、狀態一列；說明文字放在標題的滑鼠提示）
        flow = ttk.Frame(self, padding=(12, 6, 12, 0))
        flow.pack(fill="x")
        self._flow_row = flow
        self.cards = []
        for i, (title, desc) in enumerate(CARDS):
            if i:
                ttk.Label(flow, text="➜", foreground="#999", font=(UI_FONT, 12)).grid(row=0, column=2 * i - 1, padx=4)
            c = tk.Frame(flow, bg=CARD_BG, highlightthickness=2, highlightbackground="#d0d7e2", padx=8, pady=3)
            c.grid(row=0, column=2 * i, sticky="nsew")
            flow.columnconfigure(2 * i, weight=1, uniform="card")
            line = tk.Frame(c, bg=CARD_BG)
            line.pack(fill="x")
            t = tk.Label(line, text=title, font=(UI_FONT, 11, "bold"), bg=CARD_BG, fg="#333", anchor="w", cursor="question_arrow")
            t.pack(side="left")
            Tooltip(t, desc)
            b = tk.Frame(c, bg=CARD_BG)  # 寬的時候放在標題右邊，窄的時候換到標題下一行（_arrange_cards）
            srow = tk.Frame(c, bg=CARD_BG)  # 狀態列（②的「查當時單號」連結也放這一列）
            srow.pack(fill="x", pady=(2, 0))
            st = tk.Label(srow, text="", font=(UI_FONT, 9), fg="#555", bg=CARD_BG, anchor="w", justify="left")
            st.pack(side="left", fill="x", expand=True)
            self.cards.append(dict(frame=c, title=t, btns=b, status=st, line=line, srow=srow))
        self._cards_wide = None
        flow.bind("<Configure>", lambda e: self._arrange_cards())
        self.btn_round1 = ttk.Button(self.cards[0]["btns"], text="▶ 開始檢查", style="Accent.TButton",
                                     command=lambda: self.start(True))
        self.btn_round1.pack(side="left")
        self.btn_copy = ttk.Button(self.cards[1]["btns"], text="複製登錄清單", command=self.copy_reg_list)
        self.btn_copy.pack(side="left")
        self.btn_paste = ttk.Button(self.cards[1]["btns"], text="貼上登錄結果…", command=self.paste_reg_results)
        self.btn_paste.pack(side="left", padx=(4, 0))
        # 有無法登錄的頁才出現（放在②的狀態列，不佔按鈕列的寬度）
        self.lnk_lookup = tk.Label(self.cards[1]["srow"], text="查當時單號…", fg=ACCENT, bg=CARD_BG, cursor="hand2",
                                   font=(UI_FONT, 9, "underline"))
        self.lnk_lookup.bind("<Button-1>", lambda e: self.lookup_docs())
        Tooltip(self.lnk_lookup, "無法登錄的品項多半以前報廢過：複製編號、分號清單，\n"
                                 "用書籤到異動單列表頁查當時的減損單號，查完貼回來，寫進報表")
        ttk.Button(self.cards[2]["btns"], text="開啟減損單資料夾",
                   command=lambda: self._open_folder(self.var_ledger)).pack(side="left")
        self.btn_round2 = ttk.Button(self.cards[3]["btns"], text="▶ 開始比對", style="Accent.TButton",
                                     command=lambda: self.start(False))
        self.btn_round2.pack(side="left")
        self._arrange_cards()

        # 進度：統計、進度條、進度文字、按鈕同一列
        prog = ttk.Frame(self, padding=(12, 6, 12, 0))
        prog.pack(fill="x")
        line = ttk.Frame(prog)
        line.pack(fill="x")
        # 排版優先順序：統計數字 → 按鈕 → 進度文字 → 進度條（視窗窄時後面的先被壓縮）
        self.lbl_round = tk.Label(line, text="", font=(UI_FONT, 10, "bold"), fg=ACCENT)
        self.lbl_round.pack(side="left", padx=(0, 8))
        Tooltip(self.lbl_round, lambda: ("第一輪檢查：需求單和清冊比對" if self.first_round else "第二輪比對：需求單和減損單、清冊比對")
                if self.lbl_round.cget("text") else "")
        self.chips = {}
        for key in (OK, DIFF, CHECK, CONFIRMED, FIXED, NOTREG, EXCLUDED):
            c = tk.Label(line, text="", bg=BG[key], fg=FG[key], font=(UI_FONT, 10, "bold"), padx=8, pady=1)
            c.pack(side="left", padx=(0, 5))
            self.chips[key] = c
        self.btn_report = ttk.Button(line, text="開啟報表", command=self.open_report, state="disabled", width=16)
        self.btn_report.pack(side="right")
        self.btn_stop = ttk.Button(line, text="■ 停止", command=self.stop, state="disabled", width=7)
        self.btn_stop.pack(side="right", padx=4)
        self.lbl_prog = ttk.Label(line, text="尚未開始", anchor="e")
        self.lbl_prog.pack(side="right", padx=(10, 6))
        Tooltip(self.lbl_prog, lambda: self.lbl_prog.cget("text"))  # 視窗窄被截掉時可以看完整
        self._update_chips()
        self.pbar = ttk.Progressbar(line, mode="determinate", length=120)
        self.pbar.pack(side="left", fill="x", expand=True, padx=(6, 0))

        # 主區：左清單、右預覽。分隔線看得見、可以拖，位置會記住（介面設定.json）
        sash = dict(sashwidth=8, sashrelief="raised", bg="#c5cdd9", bd=0, opaqueresize=True)
        self.pw = pw = tk.PanedWindow(self, orient="horizontal", **sash)
        pw.pack(fill="both", expand=True, padx=12, pady=(6, 12))

        left = ttk.Notebook(pw)
        pw.add(left, minsize=300, stretch="always")
        self.nb = left
        f1 = ttk.Frame(left)
        left.add(f1, text="需求單")
        self.tree = self._make_tree(
            f1, [("fix", "已修改", 70), ("page", "頁", 80), ("key", "編號-分號", 230), ("res", "結果", 110),
                 ("note", "說明", 400)], selectmode="extended")
        self.tree.column("fix", anchor="center")
        self.tree.heading("fix", anchor="center")
        self.tree.bind("<<TreeviewSelect>>", self._on_select_page)
        self.tree.bind("<Button-1>", self._on_tree_click)
        self.tree.tag_configure("filehdr", background="#dde3ea", foreground="#333", font=(UI_FONT, 10, "bold"))
        self.tree.bind("<Button-3>", self._page_menu)
        self.tree.bind("<Control-a>", self._select_all_pages)
        self.tree.bind("<Control-A>", self._select_all_pages)
        for k in (*core.STATUSES, NOTREG, "running"):
            self.tree.tag_configure(k, background=BG[k], foreground=FG.get(k, "#555"))
        self.tree.tag_configure(EXCLUDED, background=BG[EXCLUDED], foreground=FG[EXCLUDED],
                                font=(UI_FONT, 10, "overstrike"))  # 劃除線
        self.menu = tk.Menu(self, tearoff=False)
        self.menu.add_command(label="✔ 整頁標記為無異常", command=lambda: self.mark_page(True))
        self.menu.add_command(label="↶ 取消整頁標記", command=lambda: self.mark_page(False))
        self.menu.add_separator()
        self.menu.add_command(label="☑ 已修改（紙本已更正）", command=self.toggle_fixed)
        self.menu.add_command(label="✎ 更正編號／分號…", command=self.correct_key)
        self.menu.add_command(label="✖ 系統無法登錄", command=self.toggle_notreg)
        self.menu.add_command(label="⊘ 抽除此頁", command=self.toggle_exclude)
        self.menu.add_command(label="✓ 已登錄（系統裡已經建立）", command=self.toggle_registered)

        f2 = ttk.Frame(left)
        left.add(f2, text="減損單未對應")
        self.tree_un = self._make_tree(
            f2, [("file", "減損單", 150), ("page", "頁", 40), ("key", "編號-分號", 170), ("name", "名稱", 150), ("bm", "廠牌/型式", 200)])
        f3 = ttk.Frame(left)
        left.add(f3, text="減損單自我檢查")
        self.tree_self = self._make_tree(
            f3, [("file", "減損單", 150), ("page", "頁", 40), ("key", "編號-分號", 170), ("msg", "問題", 380)])
        # 無法登錄：依當時的減損單號＋案名分組（一張單一列，展開是那張單的需求單頁）
        f4 = ttk.Frame(left)
        left.add(f4, text="無法登錄")
        bar = ttk.Frame(f4)
        bar.pack(fill="x", pady=(3, 3))
        ttk.Button(bar, text="複製表格", style="Act.TButton", command=self._copy_notreg_table).pack(side="right")
        b_nx = ttk.Button(bar, text="⊘ 抽除選取的頁", style="Act.TButton", command=self._exclude_from_nr)
        b_nx.pack(side="right", padx=(0, 8))
        Tooltip(b_nx, "到系統確認已經處理過的，選取那幾頁或整張單（可用 Ctrl、Shift 多選）後按這裡抽除。\n要恢復：在「需求單」清單選那幾頁按「↺ 恢復」")
        b_cl = ttk.Button(bar, text="收合", style="Act.TButton", command=lambda: self._open_notreg_groups(False))
        b_cl.pack(side="right", padx=3)
        Tooltip(b_cl, "全部收合：只看單號")
        b_op = ttk.Button(bar, text="展開", style="Act.TButton", command=lambda: self._open_notreg_groups(True))
        b_op.pack(side="right")
        Tooltip(b_op, "全部展開：看每張單有哪幾頁")
        self.lbl_nr = ttk.Label(bar, text="", foreground="#555")
        self.lbl_nr.pack(side="left", padx=(4, 0))
        nr = ttk.Frame(f4)
        nr.pack(fill="both", expand=True)
        self.tree_nr = ttk.Treeview(nr, columns=("name", "date", "n", "items", "note"), show="tree headings", selectmode="extended")
        self.tree_nr.heading("#0", text="當時減損單號", anchor="w")
        self.tree_nr.column("#0", width=170, stretch=False)
        for cid, text, w, st in (("name", "案名", 190, False), ("date", "入帳日期", 118, False), ("n", "頁", 70, False),
                                 ("items", "編號 分號", 220, True), ("note", "備註", 150, False)):
            self.tree_nr.heading(cid, text=text, anchor="w")
            self.tree_nr.column(cid, width=w, anchor="w", stretch=st)
        self.tree_nr.tag_configure("group", font=(UI_FONT, 10, "bold"), background="#eef3fb")
        self.tree_nr.tag_configure("pending", foreground="#888")
        sbn = ttk.Scrollbar(nr, orient="vertical", command=self.tree_nr.yview)
        self.tree_nr.configure(yscrollcommand=sbn.set)
        sbn.pack(side="right", fill="y")
        self.tree_nr.pack(fill="both", expand=True)
        self.tree_nr.bind("<<TreeviewSelect>>", self._on_select_notreg)
        for ev in ("<<TreeviewOpen>>", "<<TreeviewClose>>"):
            self.tree_nr.bind(ev, lambda e: self.after(10, self._remember_nr_open))
        self._nr_closed = set()  # 使用者收合的組（重新整理後維持）

        right = ttk.Frame(pw)
        pw.add(right, minsize=420, stretch="always")
        head = ttk.Frame(right)  # 頁名、圖例、自動顯示同一列
        head.pack(fill="x", padx=(6, 0))
        self.lbl_page = ttk.Label(head, text="頁面預覽", font=(UI_FONT, 11, "bold"))
        self.lbl_page.pack(side="left")
        self.var_follow = tk.BooleanVar(value=True)
        ttk.Checkbutton(head, text="自動顯示最新一頁", variable=self.var_follow).pack(side="right")
        legend = ttk.Frame(head)
        legend.pack(side="right", padx=(0, 10))
        for k, text in ((OK, "沒問題"), (CHECK, "需確認"), (DIFF, "不一致")):
            tk.Label(legend, text="■", fg=FG[k], font=(UI_FONT, 10)).pack(side="left")
            ttk.Label(legend, text=text + " ").pack(side="left")
        tk.Label(legend, text="□", fg="#f09628", font=(UI_FONT, 10)).pack(side="left")
        ttk.Label(legend, text="欄位標題").pack(side="left")
        Tooltip(legend, "預覽圖上的框：綠色＝一致／已確認無誤／已修改，黃色＝需確認，紅色＝不一致；橘色框是欄位標題")

        self.vp = vp = tk.PanedWindow(right, orient="vertical", **sash)
        vp.pack(fill="both", expand=True, pady=(4, 0), padx=(6, 0))
        cf = ttk.Frame(vp)
        vp.add(cf, minsize=120, stretch="always")
        self.canvas = tk.Canvas(cf, bg="#d9d9d9", highlightthickness=0)
        sb = ttk.Scrollbar(cf, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda e: self._schedule_render())
        self.canvas.bind("<MouseWheel>", lambda e: self.canvas.yview_scroll(-e.delta // 120 * 3, "units"))

        df = ttk.Frame(vp)
        vp.add(df, minsize=170, stretch="always")
        act = ttk.Frame(df)
        act.pack(side="bottom", fill="x", pady=(4, 0))
        r1 = ttk.Frame(act)
        r1.pack(fill="x")
        ttk.Label(r1, text="程式判斷錯了：", width=13, foreground="#666").pack(side="left")
        self.btn_mark_field = ttk.Button(r1, text="✔ 選取的欄位標記為無異常", command=lambda: self.mark_fields(True), state="disabled", style="Act.TButton")
        self.btn_mark_field.pack(side="left")
        self.btn_mark_page = ttk.Button(r1, text="✔ 整頁標記為無異常", command=lambda: self.mark_page(True), state="disabled", style="Act.TButton")
        self.btn_mark_page.pack(side="left", padx=4)
        self.btn_unmark = ttk.Button(r1, text="↶ 取消標記", command=self.unmark, state="disabled", style="Act.TButton")
        self.btn_unmark.pack(side="left")
        r2 = ttk.Frame(act)
        r2.pack(fill="x", pady=(4, 0))
        self.lbl_r2 = ttk.Label(r2, text="這張需求單：", width=13, foreground="#666")
        self.lbl_r2.pack(side="left")
        Tooltip(self.lbl_r2, "在左邊清單用 Ctrl 或 Shift 可以選好幾頁（Ctrl+A 全選），\n這一排按鈕和「整頁標記為無異常」就會套用到全部選取的頁")
        # 按鈕寬度跟著文字（五個按鈕，視窗窄時固定寬度會把最後一個擠掉）
        self.btn_fixed = ttk.Button(r2, text="☑ 已修改", command=self.toggle_fixed, state="disabled", style="Act.TButton")
        self.btn_fixed.pack(side="left")
        self.btn_correct = ttk.Button(r2, text="✎ 更正編號／分號", command=self.correct_key, state="disabled", style="Act.TButton")
        self.btn_correct.pack(side="left", padx=(3, 0))
        self.btn_notreg = ttk.Button(r2, text="✖ 無法登錄", command=self.toggle_notreg, state="disabled", style="Act.TButton")
        self.btn_notreg.pack(side="left", padx=(3, 0))
        self.btn_registered = ttk.Button(r2, text="✓ 已登錄", command=self.toggle_registered, state="disabled", style="Act.TButton")
        self.btn_registered.pack(side="left", padx=(3, 0))
        Tooltip(self.btn_registered, "這張已經登錄進系統了（例如貼回登錄結果之前就登錄過）：\n之後複製登錄清單不再列入，再登錄失敗也不會被標成無法登錄")
        self.btn_exclude = ttk.Button(r2, text="⊘ 抽除此頁", command=self.toggle_exclude, state="disabled", style="Act.TButton")
        self.btn_exclude.pack(side="left", padx=(3, 0))
        self.tree_f = self._make_tree(
            df, [("field", "欄位", 110), ("form", "需求單（辨識）", 170), ("ledger", "減損單", 150), ("reg", "清冊", 150), ("res", "結果", 115), ("why", "說明", 300)],
            selectmode="extended")
        for k in ALL:
            self.tree_f.tag_configure(k, background=BG[k], foreground=FG[k])
        self.tree_f.bind("<<TreeviewSelect>>", self._on_select_field)
        self._show_placeholder()
        self._update_cards()
        self._layout = self._load_layout()
        if self._layout.get("folders_open"):
            self._toggle_folders()
        self.after(300, self._restore_sashes)

    def _path_row(self, parent, r, label, var):
        ttk.Label(parent, text=label).grid(row=r, column=0, sticky="w", pady=1)
        ttk.Entry(parent, textvariable=var).grid(row=r, column=1, sticky="ew", padx=8, pady=1)
        var.trace_add("write", lambda *a: self._refresh_counts_of_inputs())
        ttk.Button(parent, text="瀏覽…", width=7,
                   command=lambda: self._browse(var)).grid(row=r, column=2, pady=1)
        ttk.Button(parent, text="開啟", width=5,
                   command=lambda: self._open_folder(var)).grid(row=r, column=3, pady=1, padx=(4, 0))

    def _folder_chip(self, parent, name, var):
        """資料夾摘要：「名稱：N 個檔案」。滑鼠停著顯示完整路徑，點一下開啟資料夾。回傳顯示檔案數的標籤。"""
        box = ttk.Frame(parent)
        box.pack(side="left", padx=(0, 22))
        ttk.Label(box, text=name + "：", foreground="#666").pack(side="left")
        n = ttk.Label(box, text="", cursor="hand2")
        n.pack(side="left")
        n.bind("<Button-1>", lambda e: self._open_folder(var))
        Tooltip(n, lambda: f"{var.get()}\n（點一下開啟資料夾；要換資料夾請按右邊「資料夾設定」）")
        return n

    def _arrange_cards(self):
        """步驟卡片：放得下就「標題＋按鈕」同一列；視窗窄時按鈕換到標題下一行，避免按鈕被截掉。"""
        flow = self._flow_row
        if not hasattr(self, "btn_round2"):
            return
        avail = (flow.winfo_width() - 110) / 4  # 扣掉箭頭與邊距
        need = max(c["title"].winfo_reqwidth() + c["btns"].winfo_reqwidth() + 32 for c in self.cards)
        wide = flow.winfo_width() <= 1 or need <= avail
        if wide == self._cards_wide:
            return
        self._cards_wide = wide
        self.btn_paste.configure(text="貼上登錄結果…" if wide else "貼上結果…")
        for c in self.cards:
            c["btns"].pack_forget()
            if wide:
                c["btns"].pack(in_=c["line"], side="left", padx=(8, 0))
            else:
                c["btns"].pack(anchor="w", pady=(3, 0), before=c["srow"])

    def _toggle_folders(self):
        if self.folder_grid.winfo_ismapped():
            self.folder_grid.pack_forget()
            self.btn_folders.configure(text="資料夾設定 ▾")
        else:
            self.folder_grid.pack(fill="x", after=self._fold_row)
            self.btn_folders.configure(text="資料夾設定 ▴")

    # ---------- 版面記憶（分隔線位置）
    def _load_layout(self):
        try:
            return json.loads((core.HERE / LAYOUT_FILE).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _save_layout(self):
        try:
            w, h = self.pw.winfo_width(), self.vp.winfo_height()
            if w < 100 or h < 100:
                return
            data = {"split_h": round(self.pw.sash_coord(0)[0] / w, 4),
                    "split_v": round(self.vp.sash_coord(0)[1] / h, 4),
                    "folders_open": bool(self.folder_grid.winfo_ismapped())}
            (core.HERE / LAYOUT_FILE).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        except (OSError, tk.TclError):
            pass  # 記不住位置不影響使用

    def _restore_sashes(self):
        """分隔線放回上次的位置（用比例記，換螢幕解析度也適用）；第一次用預設比例。"""
        w, h = self.pw.winfo_width(), self.vp.winfo_height()
        if w < 100 or h < 100:  # 視窗還沒排好
            return self.after(200, self._restore_sashes)
        fh = min(0.8, max(0.2, float(self._layout.get("split_h", 0.42))))
        fv = min(0.85, max(0.2, float(self._layout.get("split_v", 0.55))))
        self.pw.sash_place(0, int(w * fh), 0)
        self.vp.sash_place(0, 0, int(h * fv))

    def _make_tree(self, parent, cols, selectmode="browse"):
        tv = ttk.Treeview(parent, columns=[c[0] for c in cols], show="headings", selectmode=selectmode)
        for cid, text, w in cols:
            tv.heading(cid, text=text, anchor="w")
            tv.column(cid, width=w, anchor="w", stretch=(cid in ("note", "msg", "why", "bm")))
        sb = ttk.Scrollbar(parent, orient="vertical", command=tv.yview)
        tv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        tv.pack(fill="both", expand=True)
        return tv

    def _browse(self, var):
        d = filedialog.askdirectory(initialdir=var.get() or str(core.HERE))
        if d:
            var.set(d)

    def _open_folder(self, var):
        p = Path(var.get())
        p.mkdir(parents=True, exist_ok=True)
        os.startfile(p)

    def _pdfs(self, folder, exts=(".pdf",)):
        p = Path(folder)
        if not p.is_dir():
            return []
        return sorted(f for f in p.iterdir() if f.suffix.lower() in exts and not f.name.startswith("~$"))

    def _refresh_counts_of_inputs(self):
        for var, lbl in ((self.var_forms, self.lbl_forms_n), (self.var_ledger, self.lbl_ledger_n)):
            n = len(self._pdfs(var.get()))
            lbl.configure(text=f"{n} 個 PDF", foreground="#555" if n else "#c0392b")
        self._preload_register()
        if hasattr(self, "cards"):
            self._update_cards()

    # ---------- 清冊預先載入
    def _preload_register(self, *_):
        """清冊資料夾的檔案有變（或剛開程式）就在背景重新讀；沒變就什麼都不做。打字改路徑時等停下來再讀。"""
        if not hasattr(self, "reg_cache"):  # 剛開程式：馬上開始讀
            self.reg_cache = RegisterCache(lambda key, value, error: self.q.put(("register", key, value, error)))
            self._reg_after = None
            self._do_preload_register()
            return
        if getattr(self, "_reg_after", None):
            self.after_cancel(self._reg_after)
        self._reg_after = self.after(300, self._do_preload_register)

    def _do_preload_register(self):
        self._reg_after = None
        files = self._pdfs(self.var_register.get(), core.REGISTER_EXTS)
        ld = self.reg_cache.preload(files)
        self._show_register_state(ld, files)

    def _show_register_state(self, ld, files):
        n = len(files)
        if not n:
            text, color = "沒有清冊", "#c0392b"
        elif ld is None or not ld.done.is_set():
            text, color = f"{n} 個 Excel，載入中…", "#555"
        elif ld.error is not None:
            text, color = f"{n} 個 Excel，讀取失敗", "#c0392b"
        else:
            text, color = f"{n} 個 Excel，已載入 {len(ld.value or []):,} 筆", "#2b7a3d"
        self.lbl_register_n.configure(text=text, foreground=color)

    def _on_register_loaded(self, key, error):
        ld = self.reg_cache.current()
        files = self._pdfs(self.var_register.get(), core.REGISTER_EXTS)
        if ld is None and error is not None and RegisterCache.signature(files) == key:
            self.lbl_register_n.configure(text=f"{len(files)} 個 Excel，讀取失敗", foreground="#c0392b")
            if not self._running():  # 比對中的錯誤由比對那邊顯示
                messagebox.showerror("清冊讀取失敗", f"清冊讀不了，請確認檔案：\n{error}")
            return
        if ld is not None and ld.key == key:
            self._show_register_state(ld, files)

    def _on_focus_in(self, event):
        # 回到程式時檢查清冊有沒有換（只比對修改時間、大小，很快）
        if event.widget is self and not self._running():
            self._preload_register()

    # ---------- 流程卡片
    def _pending(self):
        return sum(1 for row, _ in self._all_eff() if row[2] in (DIFF, CHECK))

    def _update_cards(self):
        running = self._running()
        have = self.final is not None
        n_ledger = len(self._pdfs(self.var_ledger.get()))
        n_reg = len(self._pdfs(self.var_register.get(), core.REGISTER_EXTS))
        effs = [row for row, _ in self._all_eff()]
        active = sum(1 for r in effs if r[2] not in SKIPPED)
        pending = sum(1 for r in effs if r[2] in (DIFF, CHECK))
        notreg = sum(1 for r in effs if r[2] == NOTREG)
        done_txt = (f"完成：{active} 頁，還有 {pending} 頁待處理" if pending else f"完成：{active} 頁都沒問題") + \
            (f"（另有無法登錄 {notreg} 頁）" if notreg else "")

        # 每張卡片的狀態文字
        st = ["", "", "", ""]
        if running:
            st[0 if self.first_round else 3] = "進行中…"
        if have and self.first_round:
            st[0] = done_txt
            ready = len(core.registration_list(effs, self.final[3], self.ov)[1])
            n_done = sum(1 for f in self._forms() if self.ov.is_registered(f) and not self.ov.is_excluded(f))
            st[1] = f"可登錄 {ready} 頁" + (f"｜已登錄 {n_done} 頁" if n_done else "") + \
                (f"｜無法登錄 {notreg} 頁" if notreg else "") + ("｜清單已複製" if self.copied else "")
        elif not running and not have:
            st[0] = "需要：需求單掃描、清冊" if not n_reg else ""
            st[1] = "先完成第一輪檢查"
        st[2] = f"資料夾內有 {n_ledger} 個 PDF" if n_ledger else "資料夾內還沒有減損單"
        if have and not self.first_round:
            st[3] = done_txt

        # 目前該做哪一步（框成藍色）
        if running:
            cur = 0 if self.first_round else 3
        elif not have:
            cur = 0
        elif not self.first_round:
            cur = 3
        elif pending:
            cur = 0
        elif not self.copied:
            cur = 1
        else:
            cur = 3 if n_ledger else 2
        for i, c in enumerate(self.cards):
            on = i == cur
            c["frame"].configure(highlightbackground=ACCENT if on else "#d0d7e2")
            c["title"].configure(fg=ACCENT if on else "#333")
            warn = st[i].startswith(("需要", "資料夾內還沒有")) or "待處理" in st[i]
            c["status"].configure(text=st[i], fg="#c0392b" if warn else "#555")

        can_run = "disabled" if running else "normal"
        self.btn_round1.configure(state=can_run)
        self.btn_round2.configure(state=can_run)
        ok1 = have and self.first_round and not running
        self.btn_copy.configure(state="normal" if ok1 else "disabled")
        self.btn_paste.configure(state="normal" if have and not running else "disabled")
        if have and not running and notreg:
            if not self.lnk_lookup.winfo_ismapped():
                self.lnk_lookup.pack(side="right", padx=(6, 0), before=self.cards[1]["status"])
        else:
            self.lnk_lookup.pack_forget()

    # ---------- 結果（套用人工確認後）
    def _eff(self, idx):
        row, det = self.results[idx]
        return core.effective(row, det, self.ov)

    def _all_eff(self):
        return [self._eff(i) for i in sorted(self.results)] if hasattr(self, "results") else []

    def _forms(self):
        return [self.results[i][0][0] for i in sorted(self.results)]

    def _refresh_row(self, idx):
        row, _ = self._eff(idx)
        f, _item, res, note = row
        box = (BOX_OK if res == FIXED else BOX_EMPTY) if core.can_fix(row) else ""
        if self.ov.is_registered(f) and res != EXCLUDED:
            note = "【已登錄】" + note
        self.tree.item(str(idx), values=(box, f"第{f.page}頁", f.key if f.ok else "", res, note), tags=(res,))

    def _update_chips(self):
        counts = {k: 0 for k in ALL}
        for (row, _det) in self._all_eff():
            counts[row[2]] += 1
        for k, lb in self.chips.items():
            lb.configure(text=f"{k} {counts[k]}")
            if k in SKIPPED and not counts[k]:
                lb.pack_forget()  # 沒有的就不顯示，畫面比較乾淨
            elif not lb.winfo_ismapped() and k in SKIPPED:
                nxt = getattr(self, "btn_report", None)  # 放回統計數字那一段（排版優先）
                lb.pack(side="left", padx=(0, 5), **({"before": nxt} if nxt is not None else {}))
        if hasattr(self, "cards"):
            self._update_cards()

    # ---------- 動作
    def start(self, first_round: bool):
        forms = self._pdfs(self.var_forms.get())
        register = self._pdfs(self.var_register.get(), core.REGISTER_EXTS)
        ledger = [] if first_round else self._pdfs(self.var_ledger.get())
        if not forms:
            messagebox.showwarning("缺少檔案", "「需求單掃描」資料夾內沒有 PDF。")
            return
        if first_round and not register:
            messagebox.showwarning("缺少清冊", "第一輪檢查要和清冊比對，請把系統匯出的財產或物品清冊 Excel 放進「清冊」資料夾。")
            return
        if not first_round and not ledger:
            messagebox.showwarning("缺少減損單", "請先從財產系統下載物品減損單 PDF，放進「減損單」資料夾。")
            return
        for tv in (self.tree, self.tree_un, self.tree_self, self.tree_f):
            tv.delete(*tv.get_children())
        self.results.clear()
        self.raw_pages.clear()
        self.ov = core.Overrides(core.HERE / core.OVERRIDE_FILE)
        self.final = None
        self.first_round = first_round
        if first_round:
            self.copied = False
        self.lbl_round.configure(text="第一輪檢查" if first_round else "第二輪比對")
        # 第一輪沒有減損單：不顯示減損單欄位與分頁
        self.tree_f["displaycolumns"] = [c for c in ("field", "form", "ledger", "reg", "res", "why")
                                         if not (first_round and c == "ledger")]
        state = "disabled" if first_round else "normal"
        self.nb.tab(1, text="減損單未對應", state=state)
        self.nb.tab(2, text="減損單自我檢查", state=state)
        self.nb.tab(3, text="無法登錄")
        self.tree_nr.delete(*self.tree_nr.get_children())
        self.lbl_nr.configure(text="")
        self.nb.select(0)
        self.total = self.done_pages = 0
        self.multi_files = len(forms) > 1  # 好幾個 PDF 時，清單在每個檔案前加一列檔名
        self._last_file = None
        self.report = None
        self.dirty = False
        self.shown = None
        self.var_follow.set(True)
        self.t0 = time.time()
        self.stop_evt.clear()
        self.btn_stop.configure(state="normal")
        self.btn_report.configure(state="disabled", text="開啟報表")
        self.lbl_prog.configure(text="準備中…")
        self.pbar.configure(value=0, maximum=1)
        self.thread = threading.Thread(
            target=worker, args=(first_round, forms, ledger, register, self.ov, self.stop_evt, self.q, self.reg_cache),
            daemon=True)
        self.thread.start()
        self._update_chips()

    def stop(self):
        self.stop_evt.set()
        self.btn_stop.configure(state="disabled")
        self.lbl_prog.configure(text="正在停止（等目前這頁處理完）…")

    def write_report(self):
        """依目前的人工確認狀態產生報表（每次都是新檔名，舊報表開著也沒關係）。"""
        ledger, _unmatched, self_probs, register = self.final
        idxs = sorted(self.results)
        rows = [self.results[i][0] for i in idxs]
        details = [d for i in idxs for d in self.results[i][1]]
        rows, details = core.apply_overrides(rows, details, self.ov)
        forms = [r[0] for r in rows]
        out = core.default_report_path(self.first_round)
        self.config(cursor="watch")
        self.update_idletasks()
        try:
            core.write_report(out, forms, ledger, rows, details, self_probs, self.ov, register,
                              first_round=self.first_round)
        finally:
            self.config(cursor="")
        self.report = out
        self.dirty = False
        self.btn_report.configure(state="normal", text="開啟報表")
        return out

    def open_report(self):
        if self.final and (self.dirty or not self.report):
            out = self.write_report()
            self.lbl_prog.configure(text=f"報表已更新：{out.name}")
        if self.report and self.report.exists():
            os.startfile(self.report)

    def _finish_buttons(self):
        self.btn_stop.configure(state="disabled")
        self._update_cards()

    def _on_close(self):
        self.stop_evt.set()
        self._save_layout()
        self.destroy()

    # ---------- ② 登錄系統
    def copy_reg_list(self):
        if not (self.final and self.first_round) or self._running():
            messagebox.showinfo("請先做第一輪檢查", "登錄清單用第一輪檢查的結果產生，請先按「① 開始檢查」。")
            return
        rows = [r for r, _ in self._all_eff()]
        text, included, skipped, kind = core.registration_list(rows, self.final[3], self.ov)
        if not included:
            n_done = sum(1 for _r, why in skipped if why.startswith("已經登錄過"))
            messagebox.showwarning("沒有可以登錄的", "目前沒有可以登錄的需求單。" +
                                   (f"\n已經登錄過的有 {n_done} 頁。" if n_done else "") +
                                   "\n不一致、需確認的頁面處理好（改紙本後勾「已修改」，或標記無異常）才會列入。")
            return
        self.clipboard_clear()
        self.clipboard_append(text)
        self.update()
        self.copied = True
        self._update_cards()

        dlg = self._dialog("登錄清單")
        frm = ttk.Frame(dlg, padding=14)
        frm.pack(fill="both", expand=True)
        n_lines = text.count("\n")
        ttk.Label(frm, text=f"已複製 {len(included)} 頁（{n_lines} 行）到剪貼簿" + (f"，類別：{kind}" if kind else ""),
                  font=(UI_FONT, 11, "bold")).pack(anchor="w")
        ttk.Label(frm, foreground="#555", justify="left", text=(
            "到財產系統的報廢頁面點「報廢批次登錄」書籤，貼上清單後開始批次登錄（同一編號、分號相連的會合併成一行）。\n"
            "登錄不了的品項，按書籤的「複製結果」，再回來按「貼上登錄結果…」。")).pack(anchor="w", pady=(2, 6))
        box = tk.Text(frm, height=min(14, n_lines + 2), width=60, font=("Consolas", 10))
        box.insert("1.0", text)
        box.configure(state="disabled")
        box.pack(fill="both", expand=True)
        done = [s for s in skipped if s[1].startswith("已經登錄過")]
        skipped = [s for s in skipped if not s[1].startswith("已經登錄過")]
        if done:
            ttk.Label(frm, text=f"已經登錄過的 {len(done)} 頁沒有列入（之前貼回的登錄結果是成功的）。",
                      foreground="#2b7a3d").pack(anchor="w", pady=(8, 0))
        if skipped:
            ttk.Label(frm, text=f"沒列入的 {len(skipped)} 頁（處理好之後再按一次「複製登錄清單」）：",
                      foreground=FG[DIFF]).pack(anchor="w", pady=(8, 2))
            sk = tk.Text(frm, height=min(8, len(skipped) + 1), width=60, font=(UI_FONT, 9))
            sk.insert("1.0", "\n".join(f"{r[0].file} 第{r[0].page}頁　{r[0].key}：{why}" for r, why in skipped))
            sk.configure(state="disabled")
            sk.pack(fill="both", expand=True)
        b = ttk.Frame(frm)
        b.pack(fill="x", pady=(10, 0))
        ttk.Button(b, text="關閉", command=dlg.destroy).pack(side="right")
        ttk.Button(b, text="再複製一次", command=lambda: (self.clipboard_clear(), self.clipboard_append(text))
                   ).pack(side="right", padx=4)

    def paste_reg_results(self):
        if not self.final or self._running():
            messagebox.showinfo("請稍候", "請等檢查完成後再貼上登錄結果。")
            return
        dlg = self._dialog("貼上登錄結果")
        frm = ttk.Frame(dlg, padding=14)
        frm.pack(fill="both", expand=True)
        ttk.Label(frm, text="系統登錄不了的品項，會標成「無法登錄」，不列入比對", font=(UI_FONT, 11, "bold")).pack(anchor="w")
        ttk.Label(frm, foreground="#555", justify="left", text=(
            "書籤登錄完按「複製結果」，貼在下面（Ctrl+V）。\n"
            "也可以自己打登錄不了的清單，一行一筆：編號 分號 原因（原因可省略），例如：5010101-01 123 已報廢")
                  ).pack(anchor="w", pady=(2, 6))
        box = tk.Text(frm, height=14, width=70, font=("Consolas", 10))
        box.pack(fill="both", expand=True)
        try:
            clip = self.clipboard_get()
            if core.RESULT_HEADER in clip or core.LOOKUP_RESULT_HEADER in clip:
                box.insert("1.0", clip)
        except tk.TclError:
            pass
        box.focus_set()

        def do_import():
            text = box.get("1.0", "end")
            if core.LOOKUP_RESULT_HEADER in text:  # 貼的是「查當時單號」的結果：照樣收
                if self._import_lookup(text, dlg):
                    dlg.destroy()
                return
            results = core.parse_reg_results(text)
            failed = [r for r in results if r[2]]
            unsure = [r for r in results if r[2] == core.UNSURE]
            if not results:
                messagebox.showwarning("讀不到內容", "沒有讀到「編號 分號」，請確認貼上的內容。", parent=dlg)
                return
            n = core.apply_reg_results(self._forms(), results, self.ov)
            dlg.destroy()
            self._rematch()
            ok_n = len(results) - len(failed)
            msg = f"共 {len(results)} 筆。"
            if ok_n:
                msg += f"\n成功 {ok_n} 筆，記成「已登錄」{n['registered']} 頁（之後複製登錄清單不會再列入）。"
            if failed:
                msg += f"\n登錄失敗 {len(failed)} 筆，已把 {n['marked']} 頁標成「無法登錄」。"
            missing = n["missing"]
            if n["ignored"]:
                msg += (f"\n\n有 {n['ignored']} 頁是之前已經登錄成功的，這次失敗是因為系統裡已經建立了，"
                        "所以沒有標成「無法登錄」。")
            if n["cleared"]:
                msg += f"\n\n有 {n['cleared']} 頁原本標成「無法登錄」，這次登錄成功，已取消無法登錄。"
            if unsure:
                msg += (f"\n\n其中 {len(unsure)} 筆是書籤勾不上、跳過的（可能已經處理過），也標成了「無法登錄」。\n"
                        "請到系統搜尋確認；已經處理過的，選取該頁按「⊘ 抽除此頁」移除。")
            if missing:
                msg += f"\n\n有 {missing} 筆在需求單中找不到對應的頁面（編號、分號可能不同），請自己檢查。"
            messagebox.showinfo("已匯入登錄結果", msg)

        b = ttk.Frame(frm)
        b.pack(fill="x", pady=(10, 0))
        ttk.Button(b, text="取消", command=dlg.destroy).pack(side="right")
        ttk.Button(b, text="匯入", style="Accent.TButton", command=do_import).pack(side="right", padx=4)

    # ---------- 無法登錄品項：查當時的減損單號
    def lookup_docs(self):
        if not self.final or self._running():
            messagebox.showinfo("請稍候", "請等檢查完成後再查。")
            return
        text, pages, n = core.lookup_list([r for r, _ in self._all_eff()])
        if not n:
            messagebox.showinfo("沒有無法登錄的頁", "目前沒有標成「無法登錄」的需求單。")
            return
        self.clipboard_clear()
        self.clipboard_append(text)
        dlg = self._dialog("查當時單號")
        frm = ttk.Frame(dlg, padding=14)
        frm.pack(fill="both", expand=True)
        ttk.Label(frm, text=f"已複製 {n} 筆（無法登錄 {pages} 頁）的編號、分號到剪貼簿",
                  font=(UI_FONT, 11, "bold")).pack(anchor="w")
        ttk.Label(frm, foreground="#555", justify="left", text=(
            "1. 到財產系統「物品管理」的異動單列表頁，切到「入帳/取消入帳」分頁。\n"
            "2. 點「報廢批次登錄」書籤，按「從剪貼簿貼上」，再按「開始查詢」。\n"
            "3. 查完按書籤的「複製結果」，貼在下面（Ctrl+V），按「匯入」。單號會寫進報表的「無法登錄」工作表。")
                  ).pack(anchor="w", pady=(2, 6))
        lst = tk.Text(frm, height=min(6, text.count("\n") + 1), width=70, font=("Consolas", 10), background="#f4f4f4")
        lst.insert("1.0", text)
        lst.configure(state="disabled")
        lst.pack(fill="x")
        ttk.Button(frm, text="再複製一次", command=lambda: (self.clipboard_clear(), self.clipboard_append(text))
                   ).pack(anchor="e", pady=(4, 8))
        ttk.Label(frm, text="書籤查完的結果：").pack(anchor="w")
        box = tk.Text(frm, height=10, width=70, font=("Consolas", 10))
        box.pack(fill="both", expand=True)

        def fill_from_clipboard():
            try:
                clip = self.clipboard_get()
            except tk.TclError:
                return
            if core.LOOKUP_RESULT_HEADER in clip and not box.get("1.0", "end").strip():
                box.insert("1.0", clip)
        dlg.bind("<FocusIn>", lambda e: fill_from_clipboard() if e.widget is dlg else None)  # 從書籤複製完回來就自動貼上

        def do_import():
            if self._import_lookup(box.get("1.0", "end"), dlg):
                dlg.destroy()

        b = ttk.Frame(frm)
        b.pack(fill="x", pady=(10, 0))
        ttk.Button(b, text="關閉", command=dlg.destroy).pack(side="right")
        ttk.Button(b, text="匯入", style="Accent.TButton", command=do_import).pack(side="right", padx=4)

    def _import_lookup(self, text, parent):
        """匯入書籤查回來的當時單號。成功回傳 True。"""
        results = core.parse_lookup_results(text)
        if not results:
            messagebox.showwarning("讀不到內容", "沒有讀到「編號 分號 單號」，請確認貼上的是書籤「複製結果」的內容。", parent=parent)
            return False
        found, empty, missing = core.apply_lookup_results(self._forms(), results, self.ov)
        self._refresh_notreg_tab()
        self._mark_dirty()
        msg = f"共 {len(results)} 筆：{found} 頁查到單號"
        if empty:
            msg += f"，{empty} 頁查不到（報表「查詢備註」寫了原因）"
        msg += "。\n按「更新並開啟報表」，在「無法登錄」工作表看單號。"
        if missing:
            msg += f"\n\n有 {missing} 筆對不到標成「無法登錄」的頁（編號、分號不同，或已經取消無法登錄）。"
        messagebox.showinfo("已匯入當時單號", msg, parent=parent)
        return True

    def _dialog(self, title):
        dlg = tk.Toplevel(self)
        dlg.title(title)
        dlg.transient(self)
        dlg.bind("<Escape>", lambda e: dlg.destroy())
        dlg.after(50, dlg.grab_set)
        return dlg

    # ---------- 人工確認
    def _selected_fields(self):
        if self.shown not in self.results:
            return []
        names = {self.tree_f.item(i, "values")[0] for i in self.tree_f.selection()}
        return [d for d in self.results[self.shown][1] if d[2] in names]

    def mark_fields(self, on=True):
        for d in self._selected_fields():
            if d[5] != OK:
                self.ov.set_field(d, on)
        self._after_mark()

    def mark_page(self, on=True):
        idxs = self._targets("page")[0]
        with self.ov.batch():
            for i in idxs:
                self.ov.set_page(self.results[i][0], on)
        self._after_mark(idxs)

    def unmark(self):
        """取消：有選欄位就取消那些欄位（目前顯示的頁），同時取消選取的頁的整頁標記。"""
        idxs = self._targets("page")[0]
        with self.ov.batch():
            for d in self._selected_fields():
                self.ov.set_field(d, False)
            for i in idxs:
                self.ov.set_page(self.results[i][0], False)
        self._after_mark(idxs)

    # ---------- 多選：選取的頁
    def _sel_pages(self):
        """清單中選取的需求單頁（可多選）；沒選就是目前顯示的這頁。"""
        sel = [int(i) for i in self.tree.selection() if i.isdigit() and int(i) in self.results]
        if not sel and self.shown in self.results:
            sel = [self.shown]
        return sel

    def _select_all_pages(self, _e=None):
        self.tree.selection_set([str(i) for i in sorted(self.results) if self.tree.exists(str(i))])
        return "break"

    def _elig(self, kind, i):
        """第 i 頁可以做這個動作嗎？"""
        f, _item, res, _note = self.results[i][0]
        if kind == "page":
            return res not in (OK, *SKIPPED)
        if kind == "fixed":
            return core.can_fix(self._eff(i)[0])
        if kind == "notreg":
            return res != EXCLUDED
        if kind == "reg":
            return f.ok and res != EXCLUDED
        return True  # excl

    def _is_on(self, kind, i):
        row = self.results[i][0]
        f, res = row[0], row[2]
        return {"page": lambda: self.ov.has_page(row), "fixed": lambda: self.ov.is_fixed(f),
                "notreg": lambda: res == NOTREG, "excl": lambda: res == EXCLUDED,
                "reg": lambda: self.ov.is_registered(f)}[kind]()

    def _targets(self, kind, idxs=None):
        """(選取的頁中可以做的, 是否全部都已經是開的)。全部都開的 → 按鈕是「取消」，否則一律打開。"""
        idxs = self._sel_pages() if idxs is None else idxs
        t = [i for i in idxs if self._elig(kind, i)]
        return t, bool(t) and all(self._is_on(kind, i) for i in t)

    def _toggle_many(self, kind, what, apply):
        if not self._can_rematch(what):
            return
        idxs, all_on = self._targets(kind)
        if not idxs:
            return
        with self.ov.batch():
            for i in idxs:
                apply(self.results[i][0][0], not all_on)
        self._rematch()

    # ---------- 抽除、無法登錄、更正編號（會重新比對）
    def _running(self):
        return self.final is None and bool(self.thread and self.thread.is_alive())

    def _can_rematch(self, what):
        if self.shown not in self.results:
            return False
        if self._running() or not self.final:
            messagebox.showinfo("請稍候", f"請等檢查完成後再{what}。")
            return False
        return True

    def toggle_exclude(self):
        self._toggle_many("excl", "抽除", self.ov.set_excluded)

    def toggle_notreg(self):
        self._toggle_many("notreg", "標記", lambda f, on: self.ov.set_notreg(f, on, "人工標記"))

    def toggle_registered(self):
        """這幾張需求單已經登錄進系統（或取消）：複製登錄清單時不再列入，再登錄失敗也不標成無法登錄。"""
        def apply(f, on):
            self.ov.set_registered(f, on, "人工標記", save=False)
            if on and self.ov.is_notreg(f):  # 已經登錄進去了，就不是無法登錄
                self.ov.set_notreg(f, False)
        self._toggle_many("reg", "標記", apply)

    def _exclude_from_nr(self):
        """「無法登錄」分頁：抽除選取的頁（選單號＝那張單底下的所有頁）。"""
        tv = self.tree_nr
        idxs = set()
        for iid in tv.selection():
            if iid.startswith("p:"):
                idxs.add(int(iid[2:]))
            else:
                idxs.update(int(c[2:]) for c in tv.get_children(iid))
        idxs = sorted(i for i in idxs if i in self.results and self.results[i][0][2] != EXCLUDED)
        if not idxs:
            messagebox.showinfo("沒有選取", "請先在表格中選取要抽除的頁或單號（可用 Ctrl、Shift 多選）。")
            return
        if self._running() or not self.final:
            messagebox.showinfo("請稍候", "請等檢查完成後再抽除。")
            return
        if not messagebox.askokcancel("抽除", f"抽除選取的 {len(idxs)} 頁？\n\n"
                                      "抽除後就不列入比對和報表。要恢復：在「需求單」清單選那幾頁按「↺ 恢復」。"):
            return
        with self.ov.batch():
            for i in idxs:
                self.ov.set_excluded(self.results[i][0][0], True)
        self._rematch()

    def correct_key(self):
        if not self._can_rematch("更正"):
            return
        if len(self._sel_pages()) > 1:
            messagebox.showinfo("一次一頁", "更正編號／分號一次只能改一頁，請在清單只選一頁。")
            return
        f = self.results[self.shown][0][0]
        if not f.ok:
            messagebox.showinfo("無法更正", "這一頁沒有讀到需求單表格。")
            return
        orig = {k: (f.orig[k][0] if k in f.orig else f.values.get(k, "")) for k in ("編號", "分號")}
        dlg = self._dialog("更正編號／分號")
        dlg.resizable(False, False)
        frm = ttk.Frame(dlg, padding=16)
        frm.pack()
        ttk.Label(frm, text=f"{f.file} 第{f.page}頁", font=(UI_FONT, 11, "bold")).grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Label(frm, text=f"原辨識：{orig['編號']}　{orig['分號']}", foreground="#666").grid(
            row=1, column=0, columnspan=2, sticky="w", pady=(0, 8))
        vars_ = {}
        for r, k in enumerate(("編號", "分號"), 2):
            ttk.Label(frm, text=k).grid(row=r, column=0, sticky="w", pady=3)
            v = tk.StringVar(value=f.values.get(k, ""))
            e = ttk.Entry(frm, textvariable=v, width=28, font=("Consolas", 11))
            e.grid(row=r, column=1, sticky="w", padx=(8, 0), pady=3)
            vars_[k] = (v, e)
        ttk.Label(frm, foreground="#555", justify="left", text=(
            "辨識錯了、紙本上的編號已經改正，或程式撈到別件的清冊資料時使用。\n"
            "按確定後就照這個編號比對（值沒改也一樣），所有欄位重新查減損單和清冊，\n"
            "不會再自動猜別的編號。要恢復自動判斷，按「還原成辨識值」。")).grid(
            row=4, column=0, columnspan=2, sticky="w", pady=(8, 0))

        def ok(_e=None):
            # 兩個值都存（沒改也存）：記成「人工確認的編號」，比對時不再猜別的編號
            vals = {k: v.get() for k, (v, _e2) in vars_.items()}
            if not all(core.norm_code(x) for x in vals.values()):
                messagebox.showwarning("編號不完整", "編號和分號都要填。", parent=dlg)
                return
            self.ov.set_correction(f, vals)
            dlg.destroy()
            self._rematch()

        def reset():
            self.ov.set_correction(f, None)
            dlg.destroy()
            self._rematch()

        b = ttk.Frame(frm)
        b.grid(row=5, column=0, columnspan=2, sticky="e", pady=(12, 0))
        ttk.Button(b, text="還原成辨識值", command=reset).pack(side="left")
        ttk.Button(b, text="取消", command=dlg.destroy).pack(side="left", padx=4)
        ttk.Button(b, text="確定", style="Accent.TButton", command=ok).pack(side="left")
        dlg.bind("<Return>", ok)
        vars_["分號"][1].focus_set()
        vars_["分號"][1].select_range(0, "end")

    def _rematch(self):
        """抽除、無法登錄、更正編號後重新比對（不需重新辨識）。"""
        ledger = self.final[0]
        idxs = sorted(self.results)
        rows, details = core.match(self._forms(), ledger, self.ov, self.final[3])
        by_form = {}
        for d in details:
            by_form.setdefault(id(d[0]), []).append(d)
        for i, row in zip(idxs, rows):
            self.results[i] = (row, by_form.get(id(row[0]), []))
            self._refresh_row(i)
        self._refresh_ledger_tabs()
        self._update_chips()
        self._show(self.shown)
        self._mark_dirty()

    def _mark_dirty(self):
        """人工標記改變後，報表需要更新。"""
        if self.final:
            self.dirty = True
            self.btn_report.configure(state="normal", text="更新並開啟報表")

    # ---------- 已修改（紙本已更正）
    def toggle_fixed(self, idx=None):
        idxs, all_on = self._targets("fixed", None if idx is None else [idx] if idx in self.results else [])
        if not idxs:
            return
        with self.ov.batch():
            for i in idxs:
                self.ov.set_fixed(self.results[i][0][0], not all_on)
        for i in idxs:
            self._refresh_row(i)
        self._update_chips()
        if self.shown in idxs:
            keep = [self.tree_f.item(i, "values")[0] for i in self.tree_f.selection()]
            self._show(self.shown, keep_fields=keep)
        self._update_action_buttons()
        self._mark_dirty()

    def _on_tree_click(self, e):
        """點「已修改」那一格就切換勾選。"""
        if self.tree.identify_region(e.x, e.y) != "cell" or self.tree.identify_column(e.x) != "#1":
            return None
        iid = self.tree.identify_row(e.y)
        if iid.isdigit() and int(iid) in self.results:
            self.toggle_fixed(int(iid))
        return None

    def _refresh_ledger_tabs(self):
        self._refresh_notreg_tab()
        ledger, _old, self_probs, register = self.final
        for tv in (self.tree_un, self.tree_self):
            tv.delete(*tv.get_children())
        if ledger is None:  # 第一輪沒有減損單
            return
        unmatched = [it for it in ledger if not it.matched_by]
        self.final = (ledger, unmatched, self_probs, register)
        for it in unmatched:
            self.tree_un.insert("", "end", values=(it.file, it.page, it.key, it.name, it.brand_model))
        for it, msg in self_probs:
            self.tree_self.insert("", "end", values=(it.file, it.page, it.key, msg))
        self.nb.tab(1, text=f"減損單未對應（{len(unmatched)}）")
        self.nb.tab(2, text=f"減損單自我檢查（{len(self_probs)}）")

    # ---------- 無法登錄分頁
    def _notreg_groups(self):
        """[(分組鍵, 單號, 案名, [(idx, f, 入帳日期, 備註)])]，排序：查到單號的 → 查不到 → 還沒查。"""
        groups = {}
        for idx in sorted(self.results):
            row, _ = self._eff(idx)
            f, _item, res, _note = row
            if res != NOTREG:
                continue
            no, name, date, note = self.ov.notreg_doc(f)
            k = (0, no, name) if no else (1, "", "") if note else (2, "", "")
            groups.setdefault(k, []).append((idx, f, date, note))
        return [(k, k[1], k[2], groups[k]) for k in sorted(groups)]

    def _refresh_notreg_tab(self):
        tv = self.tree_nr
        tv.delete(*tv.get_children())
        if not getattr(self, "results", None):
            return
        groups = self._notreg_groups()
        pages = sum(len(g[3]) for g in groups)
        self.nb.tab(3, text=f"無法登錄（{pages}）" if pages else "無法登錄")
        n_doc = sum(1 for g in groups if g[0][0] == 0)
        n_wait = sum(len(g[3]) for g in groups if g[0][0] == 2)
        self.lbl_nr.configure(text=(f"{pages} 頁，分屬 {n_doc} 張單" + (f"；{n_wait} 頁還沒查單號（用「② 查當時單號…」）" if n_wait else ""))
                              if pages else "沒有無法登錄的頁。")
        for k, no, name, items in groups:
            gid = f"g:{k}"
            subs = {}
            for _idx, f, _d, _n in items:
                if f.ok:
                    subs.setdefault(core.norm_code(f.values.get("編號")), []).append(core._sub(f.values.get("分號")))
            summary = "；".join(f"{i} {core._ranges(s)}" for i, s in sorted(subs.items()))
            dates = "、".join(dict.fromkeys(d for _i, _f, d, _n in items if d))
            notes = "、".join(dict.fromkeys(n for _i, _f, _d, n in items if n))
            label = no if k[0] == 0 else "（查不到單號）" if k[0] == 1 else "（還沒查）"
            tv.insert("", "end", iid=gid, text=label, open=gid not in self._nr_closed,
                      values=(name, dates, f"{len(items)} 頁", summary, notes), tags=("group",) + (("pending",) if k[0] else ()))
            for idx, f, d, n in items:  # 好幾個掃描檔時才寫檔名
                page = f"{f.file} 第{f.page}頁" if self.multi_files else f"第{f.page}頁"
                tv.insert(gid, "end", iid=f"p:{idx}", text="",
                          values=("", d if d != dates else "", page, f.key if f.ok else "", n if n != notes else ""))

    def _on_select_notreg(self, _e=None):
        sel = self.tree_nr.selection()
        if not sel:
            return
        iid = self.tree_nr.focus() if self.tree_nr.focus() in sel else sel[0]
        if iid.startswith("p:"):  # 點需求單頁：右邊顯示那一頁
            self._show(int(iid[2:]))
        else:  # 點單號：記住展開／收合
            self.after(10, self._remember_nr_open)

    def _remember_nr_open(self):
        for gid in self.tree_nr.get_children():
            (self._nr_closed.discard if self.tree_nr.item(gid, "open") else self._nr_closed.add)(gid)

    def _open_notreg_groups(self, on):
        for gid in self.tree_nr.get_children():
            self.tree_nr.item(gid, open=on)
        self._remember_nr_open()

    def _copy_notreg_table(self):
        lines = ["當時減損單號\t當時案名\t當時入帳日期\t編號-分號\t掃描檔\t頁\t備註"]
        for k, no, name, items in self._notreg_groups():
            for _idx, f, d, n in items:
                lines.append("\t".join([no or ("（查不到單號）" if k[0] == 1 else "（還沒查）"), name, d,
                                        f.key if f.ok else "", f.file, str(f.page), n]))
        if len(lines) == 1:
            messagebox.showinfo("沒有資料", "沒有無法登錄的頁。")
            return
        self.clipboard_clear()
        self.clipboard_append("\n".join(lines))
        self.lbl_nr.configure(text=f"已複製 {len(lines) - 1} 列（可以直接貼到 Excel）")

    def _after_mark(self, idxs=()):
        if self.shown not in self.results:
            return
        for i in {self.shown, *idxs}:
            self._refresh_row(i)
        self._update_chips()
        keep = [self.tree_f.item(i, "values")[0] for i in self.tree_f.selection()]
        self._show(self.shown, keep_fields=keep)
        self._mark_dirty()

    def _page_menu(self, e):
        iid = self.tree.identify_row(e.y)
        if not (iid.isdigit() and int(iid) in self.results):
            return
        if iid not in self.tree.selection():  # 在選取範圍外按右鍵：改選這一頁；範圍內：保留多選
            self.tree.selection_set(iid)
        self.tree.focus(iid)
        self._show(int(iid))
        st = self._action_state()
        n = st["n"]
        many = f"（{n} 頁）" if n > 1 else ""
        self.menu.entryconfigure(0, label="✔ 整頁標記為無異常" + many, state=st["page"][0])
        self.menu.entryconfigure(1, label="↶ 取消整頁標記" + many, state=st["unpage"])
        self.menu.entryconfigure(3, label=("☐ 取消已修改" if st["fixed"][1] else "☑ 已修改（紙本已更正）") + many,
                                 state=st["fixed"][0])
        self.menu.entryconfigure(4, state=st["correct"])
        self.menu.entryconfigure(5, label=("↺ 取消「無法登錄」" if st["notreg"][1] else "✖ 系統無法登錄（已報廢過等）") + many,
                                 state=st["notreg"][0])
        self.menu.entryconfigure(6, label=("↺ 恢復" + ("此頁" if n == 1 else f"選取的 {n} 頁")) if st["excl"][1]
                                 else ("⊘ 抽除此頁（誤放的需求單）" if n == 1 else f"⊘ 抽除選取的 {n} 頁"),
                                 state=st["excl"][0])
        self.menu.entryconfigure(7, label=("↺ 取消「已登錄」" if st["reg"][1] else "✓ 已登錄（系統裡已經建立）") + many,
                                 state=st["reg"][0])
        self.menu.tk_popup(e.x_root, e.y_root)

    def _action_state(self):
        """選取的頁能做哪些動作：{動作: (state, 全部都已經是開的)}。"""
        idxs = self._sel_pages()
        idle = bool(idxs) and self.final is not None and not self._running()
        st = {"n": len(idxs)}
        for kind in ("page", "fixed", "notreg", "excl", "reg"):
            tg, on = self._targets(kind, idxs)
            needs_idle = kind in ("notreg", "excl", "reg")  # 這些會重新比對
            st[kind] = ("normal" if tg and (idle or not needs_idle) else "disabled", on)
        pg = self._targets("page", idxs)[0]
        st["unpage"] = "normal" if any(self.ov.has_page(self.results[i][0]) for i in pg) else "disabled"
        one = idxs[0] if len(idxs) == 1 else None
        st["correct"] = ("normal" if idle and one is not None and self._elig("reg", one) else "disabled")
        return st

    def _update_action_buttons(self):
        has = self.shown in self.results
        row = self.results[self.shown][0] if has else None
        sel = self._selected_fields()
        st = self._action_state()
        n = st["n"]
        self.lbl_r2.configure(text="這張需求單：" if n <= 1 else f"已選 {n} 頁：",
                              foreground="#666" if n <= 1 else "#1f5fbf")
        # 欄位只看右邊顯示的這一頁；選好幾頁時不提供，免得以為會套用到全部
        self.btn_mark_field.configure(state="normal" if n <= 1 and any(d[5] != OK for d in sel) else "disabled")
        self.btn_mark_page.configure(state=st["page"][0])
        marked = st["unpage"] == "normal" or (has and row[2] not in SKIPPED and n <= 1 and any(
            self.ov.has_field(d) for d in self.results[self.shown][1]))
        self.btn_unmark.configure(state="normal" if marked else "disabled")
        self.btn_exclude.configure(text=("↺ 恢復此頁" if n <= 1 else "↺ 恢復") if st["excl"][1]
                                   else ("⊘ 抽除此頁" if n <= 1 else "⊘ 抽除"), state=st["excl"][0])
        self.btn_notreg.configure(text="↺ 取消無法登錄" if st["notreg"][1] else "✖ 無法登錄", state=st["notreg"][0])
        self.btn_correct.configure(state=st["correct"])
        self.btn_registered.configure(text="↺ 取消已登錄" if st["reg"][1] else "✓ 已登錄", state=st["reg"][0])
        self.btn_fixed.configure(text="☐ 取消已修改" if st["fixed"][1] else "☑ 已修改", state=st["fixed"][0])

    # ---------- 進度事件
    def _poll(self):
        try:
            while True:
                self._handle(self.q.get_nowait())
        except queue.Empty:
            pass
        if self.t0 and self.thread and self.thread.is_alive():
            self._update_progress_label()
        self.after(100, self._poll)

    def _handle(self, ev):
        kind = ev[0]
        if kind == "register":
            self._on_register_loaded(ev[1], ev[3])
        elif kind == "ledger":
            parts = []
            if ev[1] is not None:
                parts.append(f"減損單 {ev[1]} 筆")
            parts.append(f"清冊 {ev[2]} 筆" if ev[2] is not None else "未提供清冊（入帳日期不比對）")
            self.lbl_prog.configure(text="、".join(parts))
        elif kind == "total":
            self.total = ev[1]
            self.cached_pages = ev[2]
            self.pbar.configure(maximum=max(1, ev[1]))
        elif kind == "page_start":
            _, idx, name, pno, img = ev
            self.raw_pages[idx] = (name, pno, img)
            if self.multi_files and name != self._last_file:  # 檔案分隔列（不能選）
                self.tree.insert("", "end", iid=f"file:{idx}", values=("", "檔案", name, "", ""), tags=("filehdr",))
            self._last_file = name
            self.tree.insert("", "end", iid=str(idx), values=("", f"第{pno}頁", "", "辨識中…", ""), tags=("running",))
            if self.var_follow.get():
                self.tree.see(str(idx))
                self._show(idx)
        elif kind == "page_done":
            _, idx, row, det = ev
            self.results[idx] = (row, det)
            self.raw_pages.pop(idx, None)
            self._refresh_row(idx)
            self.done_pages += 1
            self.pbar.configure(value=self.done_pages)
            self._update_chips()
            if self.var_follow.get() or self.shown == idx:
                self._show(idx)
        elif kind == "done":
            _, ledger, unmatched, self_probs, register = ev
            self.final = (ledger, unmatched, self_probs, register)
            self._refresh_ledger_tabs()
            self.lbl_prog.configure(text="產生 Excel 報表…")
            self.update_idletasks()
            out = self.write_report()
            reused = f"（{self.cached_pages} 頁沿用辨識）" if getattr(self, "cached_pages", 0) else ""
            self.lbl_prog.configure(
                text=f"完成 {self.done_pages} 頁{reused}，{fmt_secs(time.time() - self.t0)}，已產生報表")
            self._finish_buttons()
            self._update_chips()
            self._update_action_buttons()
        elif kind == "stopped":
            self.lbl_prog.configure(text=f"已停止（完成 {self.done_pages}/{self.total} 頁，未產生報表）")
            self.thread = None
            self._finish_buttons()
        elif kind == "error":
            self.thread = None
            self._finish_buttons()
            self.lbl_prog.configure(text="發生錯誤")
            messagebox.showerror("發生錯誤", ev[1][-2000:])

    def _update_progress_label(self):
        if not self.total or self.done_pages >= self.total:
            return
        el = time.time() - self.t0
        txt = f"第 {self.done_pages + 1} / {self.total} 頁　已用 {fmt_secs(el)}"
        if self.done_pages:
            txt += f"　預估剩餘 {fmt_secs(el / self.done_pages * (self.total - self.done_pages))}"
        self.lbl_prog.configure(text=txt)

    # ---------- 預覽
    def _on_select_page(self, _e=None):
        sel = self.tree.selection()
        if not sel:
            return
        hdr = [i for i in sel if not i.isdigit()]
        if hdr:  # 檔名分隔列不能選
            self.tree.selection_remove(*hdr)
            if len(hdr) == len(sel) and self.shown is not None and self.tree.exists(str(self.shown)):
                self.tree.selection_set(str(self.shown))
            return
        foc = self.tree.focus()
        idx = int(foc) if foc in sel else int(sel[-1])  # 多選時右邊顯示最後點的那一頁
        if idx != self.shown:
            latest = max(list(self.results) + list(self.raw_pages), default=idx)
            if self.thread and self.thread.is_alive() and idx != latest:
                self.var_follow.set(False)  # 使用者在看別頁，就不要自動跳走
            self._show(idx)
        else:
            self._update_action_buttons()

    def _on_select_field(self, _e=None):
        sel = self.tree_f.selection()
        self.sel_field = self.tree_f.item(sel[0], "values")[0] if sel else None
        self._update_action_buttons()
        self._render()
        if self.sel_field and self.shown in self.results:  # 捲到該欄位
            f = self.results[self.shown][0][0]
            box = f.boxes.get(self.sel_field)
            if box and self._img_h:
                y = box[1][1] * f.scale * self._zoom
                self.canvas.yview_moveto(max(0, (y - 120) / self._img_h))

    def _show(self, idx, keep_fields=()):
        if self.shown != idx:
            self.sel_field = None
            self.canvas.yview_moveto(0)
        self.shown = idx
        if idx is None:
            return
        if self.tree.exists(str(idx)) and str(idx) not in self.tree.selection():  # 多選時不要把選取清掉
            self.tree.selection_set(str(idx))
        self.tree_f.delete(*self.tree_f.get_children())
        if idx in self.results:
            (f, item, res, note), det = self._eff(idx)
            ledger_txt = f"　↔　減損單第{item.page}頁" if item else ""
            self.lbl_page.configure(text=f"{f.file} 第{f.page}頁　{res}{ledger_txt}", foreground=FG[res])
            # 有問題的欄位排前面（不一致 → 需確認 → 已確認／已修改 → 一致），同一類維持原本順序
            for d in sorted(det, key=lambda d: FIELD_ORDER.get(d[5], 3)):
                fname, fv, lv, r, why = d[2:7]
                rv = d[7] if len(d) > 7 else None
                iid = self.tree_f.insert("", "end", tags=(r,), values=(
                    fname, fv, "—" if lv is None else lv, "—" if rv is None else rv, r, why))
                if fname in keep_fields:
                    self.tree_f.selection_add(iid)
            if not det:
                self.tree_f.insert("", "end", values=("（整頁）", "", "", "", res, note), tags=(res,))
        elif idx in self.raw_pages:
            name, pno, _ = self.raw_pages[idx]
            self.lbl_page.configure(text=f"{name} 第{pno}頁　辨識中…", foreground=ACCENT)
        self._update_action_buttons()
        self._render()

    def _schedule_render(self):
        if self._resize_job:
            self.after_cancel(self._resize_job)
        self._resize_job = self.after(80, self._render)

    def _show_placeholder(self):
        self.canvas.delete("all")
        self.canvas.create_text(20, 20, anchor="nw", fill="#666", font=(UI_FONT, 12),
                                text="按「① 開始檢查」或「④ 開始比對」後，這裡會顯示正在辨識的頁面，\n並用顏色標出讀到的欄位與比對結果。")
        self._img_h = 0

    def _render(self):
        self._resize_job = None
        idx = self.shown
        if idx is None:
            return self._show_placeholder()
        boxes, scale, field_res, running, page_res, item = {}, 1.0, {}, False, OK, None
        if idx in self.results:
            (f, item, page_res, _n), det = self._eff(idx)
            img, boxes, scale = f.preview, f.boxes, f.scale
            field_res = {d[2]: d[5] for d in det}
        elif idx in self.raw_pages:
            img = self.raw_pages[idx][2]
            running = True
        else:
            return
        if img is None:
            return
        cw = max(200, self.canvas.winfo_width() - 4)
        self._zoom = cw / img.shape[1]
        base = Image.fromarray(img).convert("RGBA")
        over = Image.new("RGBA", base.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(over)
        if page_res in SKIPPED:  # 已抽除／無法登錄：整頁變淡、蓋上字樣，不畫欄位框
            boxes = {}
            banner = ("已抽除（不列入比對）", (120, 120, 120, 220)) if page_res == EXCLUDED else \
                ("系統無法登錄（不列入比對）", (91, 74, 138, 220))
            d.rectangle([0, 0, *base.size], fill=(255, 255, 255, 150))
            d.rectangle([0, 0, base.size[0], 70], fill=banner[1])
            d.text((20, 12), banner[0], fill=(255, 255, 255, 255), font=self.font_banner)
        for fname, (lab, val) in boxes.items():
            if fname not in field_res:
                # 沒有比對對象的欄位（減損單、清冊都找不到）：用灰色框只標出讀到的位置
                rgb, tag = (120, 120, 120), fname
            else:
                r = field_res.get(fname, page_res)
                rgb, tag = BOX_RGB[r], f"{fname}　{r}"
            sel = fname == self.sel_field
            lx, ly, lw, lh = (v * scale for v in lab)
            d.rectangle([lx, ly, lx + lw, ly + lh], outline=(240, 150, 40, 220), width=2)
            x, y, w, h = (v * scale for v in val)
            d.rectangle([x, y, x + w, y + h], fill=rgb + (110 if sel else 70,), outline=rgb + (255,), width=6 if sel else 3)
            tw = d.textlength(tag, font=self.font_tag)
            d.rectangle([x, y - 26, x + tw + 10, y], fill=rgb + (235,))
            d.text((x + 5, y - 25), tag, fill=(255, 255, 255, 255), font=self.font_tag)
        if running:
            d.rectangle([0, 0, base.size[0], 70], fill=(47, 111, 214, 200))
            d.text((20, 12), "辨識中…", fill=(255, 255, 255, 255), font=self.font_banner)
        out = Image.alpha_composite(base, over).convert("RGB")
        out = out.resize((cw, int(out.size[1] * self._zoom)), Image.LANCZOS)
        self._photo = ImageTk.PhotoImage(out)
        self.canvas.delete("all")
        self.canvas.create_image(0, 0, anchor="nw", image=self._photo)
        self._img_h = out.size[1]
        self.canvas.configure(scrollregion=(0, 0, out.size[0], out.size[1]))


def main():
    import argparse
    ap = argparse.ArgumentParser(description="報廢需求單比對（視窗介面）")
    ap.add_argument("--forms", help="需求單掃描資料夾（預設：程式旁的「需求單掃描」）")
    ap.add_argument("--ledger", help="減損單資料夾（預設：程式旁的「減損單」）")
    ap.add_argument("--register", help="清冊資料夾（預設：程式旁的「清冊」）")
    ap.add_argument("--autostart", action="store_true", help="開啟後自動開始第二輪比對")
    ap.add_argument("--autostart-first", action="store_true", help="開啟後自動開始第一輪檢查")
    a, _ = ap.parse_known_args()
    try:  # 高解析度螢幕不模糊
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    for d in ("需求單掃描", "減損單", "清冊"):  # 第一次使用時建立資料夾
        (core.HERE / d).mkdir(exist_ok=True)
    app = App()
    if a.forms:
        app.var_forms.set(a.forms)
    if a.ledger:
        app.var_ledger.set(a.ledger)
    if a.register:
        app.var_register.set(a.register)
    if a.autostart_first:
        app.after(500, lambda: app.start(True))
    elif a.autostart:
        app.after(500, lambda: app.start(False))
    app.mainloop()


if __name__ == "__main__":
    main()
