"""附頁（開畫面）：需求單後面的照片、印到第二頁的那張，自動判成「附頁」、歸到前一張需求單，不列入比對；
可以改成不是附頁、也可以把一般的頁設為附頁；抽除按鈕在下方。
假資料：假需求單_附頁.pdf = 假需求單第 1 頁、照片頁（隨機形狀，沒有表格）、只有簽章欄的頁、假需求單第 2 頁。"""
from openpyxl import load_workbook

from 共用 import D, UI, check, core, eq, finish, has, section

section("自動判斷")
f = core.FormResult("x.pdf", 2)
check(core.looks_attach(f), "什麼都沒讀到 → 附頁")
f = core.FormResult("x.pdf", 2, values={"分號": "0000123", "名稱": "AAA"})
check(not core.looks_attach(f), "有讀到分號（多半是掃描不清楚的需求單）→ 不是附頁，留給使用者更正")
f = core.FormResult("x.pdf", 2, ok=True, values={"編號": "1", "分號": "2"})
check(not core.looks_attach(f), "讀得到編號、分號的需求單不是附頁")
fs = [core.FormResult("a.pdf", 1, ok=True, values={"編號": "1", "分號": "2"}), core.FormResult("a.pdf", 2),
      core.FormResult("a.pdf", 3), core.FormResult("b.pdf", 1)]
core.assign_attachments(fs, core.Overrides(None))
eq([x.attach_to for x in fs], [0, 1, 1, 0], "附頁歸到同一個檔案的前一張；別的檔案第一頁前面沒有需求單")

u = UI("15_附頁", forms=(D / "假需求單_附頁.pdf",))
app = u.app


def r1(u):
    section("照片、簽章頁自動變成附頁")
    eq([r[3] for r in u.rows()][1:3], ["附頁", "附頁"], "第 2、3 頁是附頁")
    has(u.rows()[1][4], "第1頁的附頁", "說明寫屬於第 1 頁")
    has(u.rows()[2][4], "第1頁的附頁", "第 3 頁也屬於第 1 頁（第 2 頁是附頁，不算需求單）")
    check(u.rows()[3][3] != "附頁", "第 4 頁是需求單", u.rows()[3][3])
    has(app.chips[core.ATTACH].cget("text"), "附頁 2", "統計顯示附頁 2")
    text = core.registration_list([r for r, _ in app._all_eff()], app.final[3], app.ov)[0]
    check("附頁" not in text and text.count("\n") >= 1, "登錄清單不含附頁", text)

    section("下方按鈕：附頁、抽除")
    u.select(1)
    check(app.btn_attach.winfo_ismapped(), "附頁的頁：下方有「不是附頁」按鈕")
    eq(app.btn_attach.cget("text"), "↺ 不是附頁", "按鈕文字")
    check(app.btn_exclude.winfo_ismapped(), "抽除按鈕放回下方")
    u.click(app.btn_attach)
    eq(u.results()[1], "需確認", "改成不是附頁 → 回到需確認（找不到需求單表格）")
    has(u.rows()[1][4], "找不到需求單表格", "說明")
    u.click(app.btn_attach)
    eq(u.results()[1], "附頁", "再按一次又變回附頁")
    eq(app.ov.attach, {}, "和自動判斷一樣就不用記")

    section("把需求單設為附頁（例如印了兩份）")
    u.select(3)
    eq(app.btn_attach.cget("text"), "↳ 設為附頁", "一般的頁：設為附頁")
    u.click(app.btn_attach)
    eq(u.results()[3], "附頁", "第 4 頁變成附頁")
    has(u.rows()[3][4], "第1頁的附頁", "屬於第 1 頁")
    check("自動判斷" not in u.rows()[3][4], "人工設的不寫自動判斷")

    section("抽除按鈕")
    u.select(2)
    u.click(app.btn_exclude)
    eq(u.results()[2], "已抽除", "按下方的抽除")
    u.click(app.btn_exclude)
    eq(u.results()[2], "附頁", "恢復後還是附頁")

    section("報表")
    wb = load_workbook(app.write_report())
    check("附頁" in wb.sheetnames, "報表有附頁工作表", wb.sheetnames)
    ws = wb["附頁"]
    eq([(r[1], r[2]) for r in ws.iter_rows(min_row=2, values_only=True)], [(2, 1), (3, 1), (4, 1)],
       "附頁工作表：第 2、3、4 頁都屬於第 1 頁")
    u.start(True, r2)


def r2(u):
    section("重跑沿用")
    eq([r[3] for r in u.rows()][1:], ["附頁", "附頁", "附頁"], "重跑後附頁的設定還在")
    u.select(3)
    u.click(app.btn_attach)
    check(u.results()[3] != "附頁", "取消後第 4 頁回到一般的頁", u.results()[3])
    eq(app.ov.attach, {}, "紀錄清掉")
    u.close()


u.run(lambda u: u.start(True, r1))
finish()
