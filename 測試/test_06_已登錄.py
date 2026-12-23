"""已登錄紀錄（開畫面）：登錄成功的記成已登錄 → 再複製清單不列入 → 再登錄失敗也不標無法登錄；
無法登錄的頁之後登錄成功會自動取消；手動標／取消已登錄；報表「已登錄系統」欄。只用假資料。"""
from openpyxl import load_workbook

from 共用 import UI, check, core, eq, finish, has, section

u = UI("06_已登錄")
app = u.app


def reglist():
    return core.registration_list([r for r, _ in app._all_eff()], app.final[3], app.ov)[0]


def r1(u):
    u.select(1)
    u.click(app.btn_fixed)
    eq(reglist(), "#PTOOL財產報廢\n123456789 123\n#變賣收入 123456789 123 89", "登錄清單")

    section("第一次登錄成功")
    u.paste_results("#PTOOL報廢結果\n123456789\t123\t成功\t")
    has(u.last_msg(), "記成「已登錄」2 頁", "訊息：2 頁記成已登錄")
    check(all("【已登錄】" in r[4] for r in u.rows()[:2]), "清單顯示【已登錄】")
    has(u.card(1), "已登錄 2 頁", "②卡片顯示已登錄")
    u.step(1)
    u.click(app.btn_copy)
    u.close_dialogs()
    eq(reglist().split("\n")[1:], [], "再複製登錄清單時不列入已登錄的（只剩標題行）")

    section("第二次登錄：已登錄的那筆失敗")
    u.paste_results("#PTOOL報廢結果\n123456789\t123\t失敗\t搜尋結果是空的（編號或分號不對？或已經報廢過）")
    eq(u.results()[:2], ["一致", "已修改"], "已登錄的頁不會被標成無法登錄")

    section("無法登錄的頁後來登錄成功")
    u.select(2)
    u.click(app.btn_notreg)
    eq(u.results()[2], "無法登錄", "第3頁先標無法登錄")
    u.paste_results("#PTOOL報廢結果\n123456789\t999\t成功\t")
    check(u.results()[2] != "無法登錄", "登錄成功後自動取消無法登錄", u.results())
    has(u.last_msg(), "已取消無法登錄", "訊息有說明")

    section("手動標／取消已登錄")
    u.select(0)
    u.click(app.btn_registered)
    eq(reglist(), "#PTOOL財產報廢\n123456789 123\n#變賣收入 123456789 123 89", "取消已登錄後又列入登錄清單")
    eq(app.btn_registered.cget("text"), "✓ 已登錄", "按鈕")
    u.click(app.btn_notreg)
    u.click(app.btn_registered)
    eq(u.results()[0], "一致", "標已登錄時順便取消無法登錄")
    eq(app.btn_registered.cget("text"), "↺ 取消已登錄", "按鈕變成取消")

    section("書籤複製結果後切回程式：自動偵測剪貼簿")
    app.clipboard_clear()
    app.clipboard_append("#PTOOL報廢結果\n123456789\t123\t成功\t")
    n = len(u.msgs)
    app._check_clip_results()  # 視窗拿到焦點時會呼叫（_on_focus_in）
    check(any(m[0] == "ask" and "偵測到書籤的結果" in m[1] for m in u.msgs[n:]), "問要不要匯入", u.msgs[n:])
    eq(u.msgs[-1][1], "已匯入登錄結果", "按「是」就匯入")
    n = len(u.msgs)
    app._check_clip_results()
    eq(len(u.msgs), n, "同一份結果只問一次")

    section("報表")
    ws = load_workbook(app.write_report())["需求單結果"]
    rows = list(ws.iter_rows(values_only=True))
    eq(rows[0][-1], "已登錄系統", "有「已登錄系統」欄")
    check(all(r[-1] for r in rows[1:]), "三頁都有登錄時間", [r[-1] for r in rows[1:]])
    u.close()


u.run(lambda u: u.start(True, r1))
finish()
