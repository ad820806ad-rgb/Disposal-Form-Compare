"""人工確認、已修改、抽除（開畫面）：欄位／整頁標記為無異常、重跑沿用標記、點清單的已修改格、
一致的頁不能勾、抽除與恢復、報表、兩個 PDF 時的檔名分隔列。只用假資料。"""
from openpyxl import load_workbook

from 共用 import HARD_PDF, FORMS_PDF, UI, check, eq, finish, has, section

# 第3頁 999 的清冊狀態改成「報廢中」（不是已減損）：仍是要審核的不一致頁
u = UI("03_人工確認與抽除", forms=(FORMS_PDF, HARD_PDF), register_override={"999": {"資料狀態": "報廢中"}})
app = u.app


def iid(file, page):
    """某檔某頁在清單中的編號。"""
    return next(i for i, (row, _) in app.results.items() if row[0].file == file and row[0].page == page)


def click_fix(idx):
    """點清單那一頁結果前面的 ☐（已修改）。"""
    tv = app.tree
    tv.see(str(idx))
    app.update()
    x, y, w, h = tv.bbox(str(idx), "resx")
    u.click(tv, x + 12, y + h // 2)


def r1(u):
    section("清單（兩個 PDF）")
    hdr = [i for i in app.tree.get_children() if not i.isdigit()]
    eq(len(hdr), 2, "每個檔案前面有一列檔名分隔")
    eq(len(u.rows()), 6, "6 頁")
    check(all(r[1].startswith("第") for r in u.rows()), "清單只顯示「第 N 頁」")
    u.click_row(app.tree, hdr[0], "#0")
    check(all(i.isdigit() for i in app.tree.selection()), "點檔名分隔列不會被選取")

    p2 = iid("假需求單.pdf", 2)
    section("欄位標記為無異常")
    u.select(p2)
    eq(u.rows()[p2][3], "不一致", "第2頁原本不一致")
    u.select_field("單價")
    u.click(app.btn_mark_field)
    eq(u.field("單價")[4], "已確認無誤", "單價欄變成已確認無誤")
    eq(u.rows()[p2][3], "不一致", "型式還不一致，整頁仍是不一致")
    eq(app.btn_report.cget("text"), "更新並開啟報表", "報表按鈕提示要更新")

    section("整頁標記為無異常")
    u.click(app.btn_mark_page)
    eq(u.rows()[p2][3], "已確認無誤", "整頁變成已確認無誤")
    check(not app.btn_unmark.winfo_ismapped(), "取消標記只在右鍵選單")
    check(app.btn_exclude.winfo_ismapped(), "抽除按鈕在下方")
    u.right_click_row(p2, "取消標記")
    check(u.rows()[p2][3] != "已確認無誤", "取消標記")
    u.click(app.btn_mark_page)

    section("已修改（點清單結果前面的 ☐）")
    p3 = iid("假需求單.pdf", 3)
    click_fix(p3)
    eq(u.rows()[p3][3], "已修改", "點 ☐ 變成已修改")
    eq(u.rows()[p3][0], "☑", "格子打勾")
    p1 = iid("假需求單.pdf", 1)
    click_fix(p1)
    eq(u.rows()[p1][3], "一致", "一致的頁不能勾")
    click_fix(p3)
    eq(u.rows()[p3][3], "不一致", "再點一次取消")
    click_fix(p3)

    section("抽除與恢復")
    h1 = iid("假需求單_歪斜.pdf", 1)
    u.select(h1)
    u.right_click_row(h1, "抽除此頁")
    eq(u.rows()[h1][3], "已抽除", "抽除")
    check(app._action_state()["excl"][1], "右鍵選單會變成「恢復此頁」")
    out = app.write_report()
    wb = load_workbook(out)
    check("已抽除" in wb.sheetnames, "報表有已抽除工作表", wb.sheetnames)
    det = [r for r in wb["欄位明細"].iter_rows(values_only=True) if r[0] == "假需求單.pdf" and r[1] == 2 and r[3] == "單價"]
    check(det and "已確認" in str(det[0]), "報表欄位明細記錄人工確認", det)
    u.right_click_row(h1, "恢復此頁")
    check(u.rows()[h1][3] != "已抽除", "恢復")
    u.right_click_row(h1, "抽除此頁")
    u.start(True, r2)


def r2(u):
    section("重跑：標記自動沿用")
    p2, p3, h1 = iid("假需求單.pdf", 2), iid("假需求單.pdf", 3), iid("假需求單_歪斜.pdf", 1)
    eq(u.rows()[p2][3], "已確認無誤", "整頁標記沿用")
    eq(u.rows()[p3][3], "已修改", "已修改沿用")
    eq(u.rows()[h1][3], "已抽除", "抽除沿用")
    u.close()


u.run(lambda u: u.start(True, r1))
finish()
