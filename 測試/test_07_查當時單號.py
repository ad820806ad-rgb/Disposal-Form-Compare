"""查當時單號與「無法登錄」分頁（開畫面）：② 的「查當時單號…」連結、複製清單、貼回結果、
報表依單號＋案名分組、「貼上登錄結果…」也收得到、取消無法登錄後單號消失、
「無法登錄」分頁分組／點頁顯示／收合保留／複製表格。只用假資料。"""
from openpyxl import load_workbook

from 共用 import UI, check, eq, finish, has, section, walk

u = UI("07_查當時單號")
app = u.app
tv = app.tree_nr


def groups():
    return [(tv.item(g, "text"), tv.item(g, "values")[0], [tv.item(c, "values")[2] for c in tv.get_children(g)])
            for g in tv.get_children()]


def r1(u):
    section("查當時單號…")
    check(not app.lnk_lookup.winfo_ismapped(), "沒有無法登錄時不顯示「查當時單號…」")
    for i in (0, 1, 2):
        u.select(i)
        u.click(app.btn_notreg)
    check(app.lnk_lookup.winfo_ismapped(), "有無法登錄後顯示")
    eq(app.nb.tab(3, "text"), "無法登錄（3）", "分頁標題顯示頁數")
    eq([g[0] for g in groups()], ["（還沒查）"], "還沒查單號時全部在「（還沒查）」")
    u.step(1)
    n = len(u.dialogs())
    u.click(app.lnk_lookup)
    u.wait_dialog(n)
    eq(app.clipboard_get(), "#PTOOL查減損單號\n123456789 123,999", "複製查單號清單")
    dlg = u.dialogs()[-1]
    box = [w for w in walk(dlg) if isinstance(w, u.ui.tk.Text)][-1]
    app.clipboard_clear()  # 書籤查完按「複製結果」
    app.clipboard_append("#PTOOL減損單號結果\n123456789\t123\tA1130001\t113/05/02\t\t113年度第一批報廢\n"
                         "123456789\t999\t\t\t查無異動單\t\n9999999\t1\t\t\t查無異動單\t")
    u.click(box)
    if not box.get("1.0", "end").strip():
        u.key("v", ("ctrl",))
    u.click(u.button(dlg, "匯入"))
    has(u.last_msg(), "2 頁查到單號", "匯入訊息")
    has(u.last_msg(), "1 筆對不到", "對不到的也有說明")
    eq(app.btn_report.cget("text"), "更新並開啟報表", "報表要更新")

    section("「無法登錄」分頁")
    eq(groups(), [("A1130001", "113年度第一批報廢", ["第1頁", "第2頁"]), ("（查不到單號）", "", ["第3頁"])],
       "依單號＋案名分組，查不到的放最後")
    has(app.lbl_nr.cget("text"), "3 頁，分屬 1 張單", "上方說明")
    u.tab(3)
    u.click_row(tv, "p:2", "#0")
    eq(app.shown, 2, "點一頁，右邊顯示那一頁")
    g0 = tv.get_children()[0]
    u.click_row(tv, g0, "#0", double=True)  # 點兩下收合
    app.after(50)
    app.update()
    u.select(1)
    u.select(1)
    if app.btn_fixed.winfo_ismapped():  # 無法登錄的頁不能勾已修改：按鈕不會出現
        u.click(app.btn_fixed)
    app._refresh_notreg_tab()
    check(not tv.item(tv.get_children()[0], "open"), "收合的組在重新整理後維持收合")
    u.tab(3)
    u.click(u.button(app.nb, "複製表格"))
    lines = app.clipboard_get().split("\n")
    eq(lines[0].split("\t")[:3], ["當時減損單號", "當時案名", "當時入帳日期"], "複製表格的標題")
    eq(len(lines), 4, "複製表格 3 列")

    section("報表")
    wb = load_workbook(app.write_report())
    check("無法登錄（依單號）" in wb.sheetnames, "有「無法登錄（依單號）」工作表")
    rows = list(wb["無法登錄"].iter_rows(values_only=True))
    eq([r[:3] for r in rows[1:3]], [("A1130001", "113年度第一批報廢", "113/05/02")] * 2, "同一張單排在一起")
    by = list(wb["無法登錄（依單號）"].iter_rows(values_only=True))
    eq(by[1][:5], ("A1130001", "113年度第一批報廢", "113/05/02", 2, "123456789 123"), "依單號：一張單一列")

    section("從「貼上登錄結果…」貼查單號結果")
    u.paste_results("#PTOOL減損單號結果\n123456789\t999\tA9999999\t\t")
    eq(app.ov.notreg_doc(app.results[2][0][0])[0], "A9999999", "也能匯入")
    u.select(2)
    u.click(app.btn_notreg)
    eq(app.ov.notreg_doc(app.results[2][0][0]), ("", "", "", ""), "取消無法登錄後單號一起消失")
    eq(app.nb.tab(3, "text"), "無法登錄（2）", "分頁跟著更新")
    u.close()


u.run(lambda u: u.start(True, r1))
finish()
