"""紙本排序引導（開畫面）：第二輪比對後，第 5 步「紙本排序…」一張一張提示放第幾堆、每輪怎麼疊，
照著提示在測試裡「真的」排一疊假紙，最後要和殘值處理清冊順序一樣（清冊上沒有的排最後）。
另外用很多張亂序的紙驗證排序方法（不開畫面）。只用假資料。"""
import random
import re

from 共用 import FORMS_PDF, HARD_PDF, UI, check, eq, finish, has, real, section, walk
import 排序引導 as sorter  # noqa: E402

section("排序方法（很多張亂序，各種堆數）")
bad = 0
for _ in range(400):
    n, k = random.randint(1, 300), random.randint(2, 16)
    target = list(range(n))
    random.shuffle(target)
    plan = sorter.make_plan(list(range(n)), target, k)
    stack = list(range(n))
    for ps in plan:  # 照著做：從上面拿、放到那堆最上面，再照指定順序疊
        piles = [[] for _ in range(k)]
        for s, d in ps.deal:
            piles[d].insert(0, s)
        order = range(k) if ps.top_first else range(k - 1, -1, -1)
        stack = [s for j in order for s in piles[j]]
    bad += stack != target or len(plan) != sorter.n_passes(n, k)
eq(bad, 0, "400 次亂序都排對，輪數正確")
eq([(n, sorter.suggest_piles(n), sorter.n_passes(n, sorter.suggest_piles(n))) for n in (100, 101, 250, 256, 257)],
   [(100, 10, 2), (101, 11, 2), (250, 16, 2), (256, 16, 2), (257, 7, 3)], "256 張以內都兩輪，超過才三輪")
eq(sorter.suggest_piles(60), 8, "60 張建議 8 堆（2 輪）")

section("抽出再插回（只動位置不對的）")
bad = 0
for _ in range(400):
    n = random.randint(1, 120)
    target = list(range(n))
    for _x in range(random.randint(0, 12)):  # 大致照順序，抽幾張亂插
        target.insert(random.randrange(n), target.pop(random.randrange(n)))
    stack = list(range(n))
    moves = sorter.make_moves(stack, target)
    for mv in moves:  # 照著做，順便核對畫面上寫的「第幾張」
        bad += stack.index(mv.sheet) + 1 != mv.at
        stack.remove(mv.sheet)
        j = stack.index(mv.under) + 1 if mv.under is not None else 0
        bad += j != mv.under_at
        stack.insert(j, mv.sheet)
    bad += stack != target or len({mv.sheet for mv in moves}) != len(moves)
eq(bad, 0, "400 次都排對，每張最多動一次，「第幾張」都正確")
eq(sorter.make_moves([1, 2, 3], [1, 2, 3]), [], "已經照順序：不用動")
eq(len(sorter.make_moves(list(range(9)), [8, *range(8)])), 1, "只有最後一張要到最前面：動 1 張")
eq(len(sorter.make_moves(list(range(9)), list(range(8, -1, -1)))), 8, "完全顛倒：動 8 張")
eq((sorter.insert_is_faster(15, 100, 10), sorter.insert_is_faster(50, 100, 10)), (True, False), "少數幾張抽插，亂很多就分堆")

section("一張好幾件、附頁、抽除：一頁算一張紙")
import 比對介面 as ui  # noqa: E402
from 共用 import core  # noqa: E402


class Fake:
    _paper_sheets, _paper_order = ui.App._paper_sheets, ui.App._paper_order


def order(pages, ledger):
    """pages：[(頁, 結果, 這一列對到清冊第幾筆或 None, 附頁屬於第幾頁)]，回傳排好後的頁碼、清冊上沒有的頁碼。"""
    items = [object() for _ in range(ledger)]
    a = Fake()
    a.final = (items,)
    a.results = {}
    for i, (page, res, k, att) in enumerate(pages):
        f = core.FormResult("x.pdf", page, ok=res != core.ATTACH, attach_to=att)
        a.results[i] = ((f, None if k is None else items[k], res, ""), [])
    scan, target, missing = a._paper_order()
    no = lambda i: a.results[i][0][0].page  # noqa: E731
    return [no(i) for i in scan], [no(i) for i in target], sorted(no(i) for i in missing)


O, A, X = core.OK, core.ATTACH, core.EXCLUDED
eq(order([(1, O, 5, 0), (1, O, 6, 0), (2, A, None, 1), (3, O, 0, 0)], 7), ([1, 2, 3], [3, 1, 2], []),
   "拆成兩件的只算一張；附頁跟在它的需求單後面")
eq(order([(1, O, 9, 0), (1, O, 1, 0), (2, O, 4, 0)], 10)[1], [1, 2], "好幾件不相鄰：排在清冊上最前面那件的位置")
eq(order([(1, X, None, 0), (2, A, None, 1), (3, O, 0, 0)], 1), ([3], [3], []), "抽除的需求單和它的附頁都不排")
eq(order([(1, X, None, 0), (1, O, 0, 0), (2, A, None, 1)], 1)[0], [1, 2], "只抽除其中一件：紙還在，照排")
eq(order([(1, A, None, 0), (2, core.DIFF, None, 0), (3, A, None, 2), (4, O, 0, 0)], 1), ([1, 2, 3, 4], [4, 1, 2, 3], [1, 2, 3]),
   "清冊上沒有的（連附頁）排最後")

u = UI("15_紙本排序", forms=(FORMS_PDF, HARD_PDF))
app = u.app


def r1(u):
    u.start(False, r2)


def r2(u):
    section("第 5 步：紙本排序")
    u.step(4)
    check(app.btn_sort.winfo_ismapped(), "第二輪比對後有「紙本排序…」")
    n = len(u.dialogs())
    u.click(app.btn_sort)
    u.wait_dialog(n)
    ps = app.ps
    scan, target = ps["scan"], ps["target"]
    eq(len(scan), 6, "6 張")
    check(len(ps["missing"]) >= 1, "有清冊上沒有的頁（排最後）", ps["missing"])
    m = len(ps["moves"])
    has(ps["lbl_bad"].cget("text"), f"{m} 張的位置不對", "寫出幾張位置不對")
    ps["var_k"].set(2)
    app._ps_hint()
    has(ps["lbl_hint"].cget("text"), "發 3 輪", "2 堆、6 張 → 3 輪")
    has(ps["rb_insert"].cget("text"), f"動 {2 * m} 次", "抽出再插回要動幾次")
    has(ps["rb_deal"].cget("text"), "動 18 次（6 張 × 3 輪）", "分堆要動幾次")
    fast = "insert" if sorter.insert_is_faster(m, 6, 2) else "deal"
    eq(ps["var_how"].get(), fast, "自動選比較快的做法")
    has(ps[f"rb_{fast}"].cget("text"), "建議", "標出建議的做法")
    u.shot("選做法.png", ps["dlg"])

    section("抽出再插回：照畫面做")
    u.click(ps["rb_insert"])
    u.click(ps["btn_go"])
    stack = list(scan)
    text = lambda i: app._sheet_text(i, total=False)  # noqa: E731
    u.shot("抽出再插回.png", ps["dlg"])
    for n in range(m):
        has(ps["lbl_where"].cget("text"), f"還有 {m - n} 張", "剩幾張")
        out = next(i for i in stack if text(i) == ps["lbl_out"].cget("text"))
        has(ps["lbl_out_at"].cget("text"), f"第 {stack.index(out) + 1} 張", f"要抽的在第幾張（{out}）")
        stack.remove(out)
        into = ps["lbl_in"].cget("text")
        j = 0 if into == "整疊最上面" else next(k for k, i in enumerate(stack) if into.startswith(text(i) + "　")) + 1
        stack.insert(j, out)
        real.key(ps["dlg"], "Return", ms=300)
        if n == 0 and m > 1:
            real.key(ps["dlg"], "Left", ms=300)
            eq(ps["j"], 0, "← 回上一張")
            real.key(ps["dlg"], "Right", ms=300)
    eq(stack, target, "照畫面做完就是清冊順序")
    check(ps["list"].winfo_exists(), "做完列出排好的順序")
    u.close_dialogs()

    n = len(u.dialogs())
    u.click(app.btn_sort)
    u.wait_dialog(n)
    ps = app.ps
    u.click(ps["rb_deal"])
    ps["var_k"].set(2)
    app._ps_hint()
    eq(ps["var_how"].get(), "deal", "自己選過的做法，改堆數不會被換掉")
    u.click(ps["btn_go"])

    section("發牌畫面：每項資訊只出現一次；每堆第一張要看才展開")
    deal = ps["plan"][0].deal
    sheet = text(deal[0][0])
    seen = [str(w.cget("text")) for w in walk(ps["frm"]) if "text" in w.keys()]
    eq(sum(sheet in t for t in seen), 1, "手上這張的頁碼、編號只寫一次")
    eq(sum("第 1 頁" in t or "第 1 / " in t for t in seen), 1, "頁碼只寫一次")
    check(not any(isinstance(w, u.ui.ttk.Treeview) for w in walk(ps["frm"])), "平常不列每堆第一張")
    has(ps["lbl_first"].cget("text"), "第一張", "第 1 張放下去時提示是那堆的第一張")
    u.shot("發牌.png", ps["dlg"])
    u.click(ps["btn_first"])
    for d in range(2):
        n0, first = next((n, s) for n, (s, x) in enumerate(deal) if x == d)
        v = ps["tree"].item(str(d), "values")
        check(v[1] == str(n0 + 1) and v[2] == text(first), f"第 {d + 1} 堆的第一張是哪張", v)
    u.shot("發牌_每堆第一張.png", ps["dlg"])
    u.click(ps["btn_first"])
    check(ps["tree"] is None, "再按一次收起來")
    u.pump(300)
    sc = ps["scale"]
    y = sc.winfo_height() // 2
    x0, _ = sc.coords(0)
    x5, _ = sc.coords(5)
    u.drag(sc, int(x0), y, int(x5 - x0), 0)
    eq(ps["j"], 5, "滑桿拖到最右邊 → 第 6 張")
    eq(ps["lbl_sheet"].cget("text"), text(deal[5][0]), "畫面換成第 6 張")
    has(ps["lbl_where"].cget("text"), "還有 1 張", "進度文字一起變")
    u.click(sc, int(sc.coords(2)[0]), y)
    eq(ps["j"], 2, "點軌道直接跳到那裡（第 3 張）")
    u.drag(sc, int(sc.coords(2)[0]), y, int(x0 - sc.coords(2)[0]), 0)
    eq(ps["j"], 0, "拖回第 1 張")
    stack, piles, passes = list(scan), None, 0
    while True:
        if "lbl_pile" in ps and ps["lbl_pile"].winfo_exists():  # 發牌畫面：照畫面拿最上面那張放到第幾堆
            piles = piles or [[] for _ in range(2)]
            m = re.search(r"放第 (\d+) 堆", ps["lbl_pile"].cget("text"))
            sheet = stack.pop(0)
            check(text(sheet) == ps["lbl_sheet"].cget("text"), f"畫面上的頁碼／編號就是手上那張（{sheet}）")
            piles[int(m.group(1)) - 1].insert(0, sheet)
            real.key(ps["dlg"], "Return", ms=300)
        elif ps.get("collect_btn") is not None and ps["collect_btn"].winfo_exists():  # 疊起來：照畫面上的文字
            txt = ps["lbl_collect"].cget("text")
            order = [0, 1] if txt.find("第 1 堆放最上面") >= 0 else [1, 0]
            stack = [s for j in order for s in piles[j]]
            piles, passes = None, passes + 1
            last = "✓" in ps["collect_btn"].cget("text")
            has(ps["lbl_top"].cget("text"), text(stack[0]), "疊好後最上面那張（下一輪第一張）寫對")
            if passes == 1:  # 剛換到「疊起來」馬上又按 Enter（例如按住不放）：不算，不會跳過疊牌
                real.key(ps["dlg"], "Return", ms=100)
                check(ps["collect_btn"].winfo_exists() and "lbl_collect" in ps and ps["lbl_collect"].winfo_exists(),
                      "剛換畫面就按 Enter 不會跳過「疊起來」")
            if passes == 1:
                u.shot("疊起來.png", ps["dlg"])
            u.click(ps["collect_btn"])
            u.pump(300)  # 防抖：同一個鍵 0.25 秒內再按不算
            if last:
                break
            u.click(ps["lbl_pile"])  # 發牌畫面比較矮：滑鼠移回視窗裡（Linux 測試環境沒有視窗管理員，按鍵送給滑鼠底下的視窗）
        else:
            check(False, "畫面卡住")
            break
    eq(passes, 3, "發了 3 輪")
    eq(stack, target, "照提示排完，由上到下就是清冊順序")
    eq(ps["list"].size(), 6, "最後列出排好的順序")
    has(ps["list"].get("end"), "清冊上沒有", "清冊上沒有的在最後")
    u.close_dialogs()

    section("已抽除的需求單不排")
    gone = scan[1]
    u.right_click_row(gone, "抽除此頁")
    eq(app.results[gone][0][2], "已抽除", "抽除第 2 頁")
    n = len(u.dialogs())
    u.click(app.btn_sort)
    dlg = u.wait_dialog(n)
    check(gone not in app.ps["scan"] and gone not in app.ps["target"] and len(app.ps["scan"]) == 5, "剩 5 張，沒有抽除的那張")
    check(any("已抽除的 1 張不排" in str(w.cget("text")) for w in walk(dlg) if isinstance(w, u.ui.ttk.Label)), "畫面寫已抽除的不排")
    u.close_dialogs()
    u.close()


u.run(lambda u: u.start(True, r1))
finish()
