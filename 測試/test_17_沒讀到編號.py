"""沒讀到編號的頁（開畫面）：也可以按「更正編號／分號」自己輸入，之後照輸入的編號和清冊比對、
沒讀到的欄位是需確認、整頁標無異常後可以列入登錄清單；重跑沿用；「還原成辨識值」回到沒讀到的狀態。
假資料：假需求單_缺編號.pdf 是假需求單第 1 頁把編號那格塗白（分號 0000123 讀得到）。"""
from 共用 import D, UI, check, core, eq, finish, has, section

u = UI("17_沒讀到編號", forms=(D / "假需求單_缺編號.pdf",))
app = u.app


def r1(u):
    section("沒讀到編號")
    f = app.results[0][0][0]
    check(not f.ok and "編號" not in f.values, "這頁的編號沒讀到")
    eq(u.results(), ["需確認"], "結果是需確認")
    u.select(0)
    eq(str(app.btn_correct.cget("state")), "normal", "「更正編號／分號」可以按")

    section("自己輸入編號")
    u.correct(0, code="123456789")  # 分號讀得到（0000123），只補編號
    f = app.results[0][0][0]
    check(f.ok and f.manual and f.locked, "照輸入的編號比對（記成人工確認）")
    eq(u.rows()[0][2], "123456789-0000123", "清單顯示輸入的編號")
    eq(u.results(), ["需確認"], "和清冊比對：只剩單價沒讀到（需確認）")
    u.select(0)
    has(u.field("編號")[5], "已人工輸入（需求單上沒讀到）", "編號欄說明寫人工輸入")
    check("已人工更正" not in u.field("分號")[5], "讀得到、沒改的分號不算更正", u.field("分號")[5])
    has(u.field("單價")[5], "需求單上找不到此欄位", "單價沒讀到 → 需確認")
    eq(u.field("名稱")[4], "一致", "其他欄位照輸入的編號和清冊比對")
    u.click(app.btn_mark_page)
    eq(u.results(), ["已確認無誤"], "看過紙本按「整頁無異常」")
    text = core.registration_list([r for r, _ in app._all_eff()], app.final[3], app.ov)[0]
    eq(text, "#PTOOL財產報廢\n123456789 123\n#變賣收入 123456789 123 89", "可以列入登錄清單")
    u.start(True, r2)


def r2(u):
    section("重跑沿用")
    eq(u.rows()[0][2], "123456789-0000123", "重跑後仍用輸入的編號")
    eq(u.results(), ["已確認無誤"], "重跑後整頁標記也沿用")
    u.select(0)
    u.click(app.btn_notreg)
    eq(u.results(), ["無法登錄"], "可以標無法登錄")
    u.click(app.btn_notreg)

    section("還原成辨識值")
    u.correct(0, button="還原成辨識值")
    f = app.results[0][0][0]
    check(not f.ok and not f.manual, "回到沒讀到編號的狀態")
    eq(u.results(), ["需確認"], "結果回到需確認")
    eq(app.ov.keys, {}, "更正紀錄清掉")
    u.close()


u.run(lambda u: u.start(True, r1))
finish()
