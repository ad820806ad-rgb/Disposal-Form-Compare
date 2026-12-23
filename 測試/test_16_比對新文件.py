"""「比對新文件」（開畫面）：右上按鈕換一份需求單掃描檔，從第 1 步重跑；清冊沿用、
上一批的殘值處理清冊移到「已完成」、上一份的標記還在。只用假資料。"""
from pathlib import Path

from 共用 import FORMS_PDF, HARD_PDF, LEDGER_PDF, UI, check, eq, finish, has, section

u = UI("16_比對新文件")
app = u.app
asked = []


def pick(path):
    def f(**kw):
        asked.append(kw.get("title", ""))
        return (str(path),) if path else ()
    u.ui.filedialog.askopenfilenames = f


def r1(u):
    section("按鈕位置、取消")
    b = app.btn_new
    check(b.winfo_ismapped() and app.steps[4]["title"].winfo_rootx() < b.winfo_rootx() < app.btn_labels.winfo_rootx(),
          "在「第二輪比對」和「產生標籤…」中間")
    u.start(False, r2)


def r2(u):
    before = app.results
    n = len(before)
    pick("")
    u.click(app.btn_new)
    check(app.final is not None and len(app.results) == n and not app.first_round, "選檔按取消：什麼都不變")
    u.select(1)
    u.click(app.btn_mark_page)
    check(app.dirty, "上一份有標記、報表還沒更新")

    section("換成另一份掃描檔")
    new = u.w / "新的一批.pdf"
    new.write_bytes(Path(HARD_PDF).read_bytes())
    pick(new)
    u.click(app.btn_new)
    u.wait_done(r3)


def r3(u):
    has(asked[-1], "需求單", "跳出選需求單掃描檔")
    check(app.first_round, "從第一輪檢查開始")
    eq(len(list((u.w / "報表").glob("比對結果_*.xlsx"))), 2, "上一份的報表先更新存好")
    eq(app._view, 0, "步驟面板在第 1 步")
    eq({r[0][0].file for r in app.results.values()}, {"新的一批.pdf"}, "結果是新的那份")
    eq(len(app.results), 3, "3 頁")
    check(any(m[0] == "ask" and "上一批" in m[1] for m in u.msgs), "問要不要移走上一批的殘值處理清冊")
    folder = Path(app.var_ledger.get())
    eq(list(folder.glob("*.pdf")), [], "殘值處理清冊資料夾清空")
    eq(len(list((folder / "已完成").rglob("*.pdf"))), 1, "移到「已完成」，沒有刪除")
    has(app.lbl_register_n.ws[0].cget("text") if hasattr(app.lbl_register_n, "ws") else app.lbl_register_n.cget("text"),
        "已載入", "清冊沿用，不用重選")

    section("換回第一份：標記還在")
    pick(u.w / "需求單掃描" / FORMS_PDF.name)
    u.click(app.btn_new)
    u.wait_done(r4)


def r4(u):
    eq({r[0][0].file for r in app.results.values()}, {FORMS_PDF.name}, "換回第一份")
    check(app.ov.was_checked(app.results[1][0][0]), "之前「整頁無異常」的紀錄還在")

    section("殘值處理清冊是自己選的檔案：只取消選擇，不移動檔案")
    ledger = u.w / "下載的清冊.pdf"
    ledger.write_bytes(LEDGER_PDF.read_bytes())
    pick(ledger)
    app.btn_open_ledger.invoke()
    eq(app.var_ledger.get(), str(ledger), "選了一個殘值處理清冊檔案")
    pick(u.w / "新的一批.pdf")
    u.click(app.btn_new)
    u.wait_done(r5)


def r5(u):
    eq(app.var_ledger.get(), "", "取消選擇，第 4 步再選新的")
    check(ledger_exists(), "檔案還在原來的地方")
    u.close()


def ledger_exists():
    return (u.w / "下載的清冊.pdf").exists()


u.run(lambda u: u.start(True, r1))
finish()
