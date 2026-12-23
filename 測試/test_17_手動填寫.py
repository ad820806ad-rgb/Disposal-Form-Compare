"""手動填寫（開畫面）：讀不到需求單表格的頁，在審核模式按 E 把內容填進去，照常比對、登錄、第二輪；
紀錄會保存，也可以清除。只用假資料（把存好的辨識結果第 1 頁改成讀不到表格）。"""
import json
import os
import zipfile

os.environ["TEST_OCR"] = "fixture"  # 一定用存好的辨識結果（要改成讀不到表格）
from 共用 import FORMS_PDF, UI, check, core, eq, finish, has, section, walk  # noqa: E402

NOTE = "此頁找不到需求單表格（可能是附件頁，或掃描品質不佳）"
u = UI("17_手動填寫")
app = u.app
cache = u.w / core.CACHE_DIR / f"{core.cache_key(FORMS_PDF)}.zip"
with zipfile.ZipFile(cache) as z:
    files = {n: z.read(n) for n in z.namelist()}
meta = json.loads(files["meta.json"])
meta["pages"][0].update(ok=False, values={}, alts={}, boxes={}, note=NOTE, ocr_key="-")
files = {n: b for n, b in files.items() if not n.startswith("p0_")}
files["meta.json"] = json.dumps(meta, ensure_ascii=False).encode("utf-8")
with zipfile.ZipFile(cache, "w") as z:
    for n, b in files.items():
        z.writestr(n, b)

GOOD = ["123456789", "123", "AAA", "BBB", "CCC", "8888", "101/01/01", "1010101"]


def entries(dlg):
    return [w for w in walk(dlg) if isinstance(w, u.ui.ttk.Entry)]


def open_form(press):
    n = len(u.dialogs())
    press()
    return u.wait_dialog(n)


def r1(u):
    section("讀不到表格的頁可以手動填寫")
    eq(u.rows()[0][3], "需確認", "讀不到表格 → 需確認")
    u.select(0)
    has(app.btn_correct.cget("text"), "手動填寫", "清單模式的按鈕是「手動填寫」")
    check(app.btn_correct.winfo_ismapped(), "按鈕可以按")
    u.click(app.btn_review1)
    u.pump(300)
    eq(app.shown, 0, "審核模式停在這頁")
    b = app.rv_btns["correct"]
    has(b.cget("text"), "手動填寫", "審核面板的按鈕是「手動填寫…」")
    eq(str(b.cget("state")), "normal", "不是灰色的")
    u.shot("審核_手動填寫按鈕.png")
    dlg = open_form(lambda: u.key("e"))
    es = entries(dlg)
    eq(len(es), len(core.FORM_FIELDS), "每個欄位一格")
    check(dlg.winfo_rootx() >= app.canvas.winfo_rootx() + app.canvas.winfo_width() * 0.6, "視窗不擋住掃描圖")

    section("編號沒填不能確定")
    u.click(u.button(dlg, "確定"))
    has(u.last_msg(), "編號和分號都要填", "提示要填編號、分號")
    check(dlg.winfo_exists(), "視窗還開著")

    section("填錯的照樣比得出來")
    u.click(es[0])
    for k, v in enumerate(GOOD):
        u.type("9999" if k == 5 else "" if k == 3 else v)
        if k < 7:
            u.key("Tab")
    u.shot("手動填寫視窗.png", dlg)
    u.key("Return")
    u.pump(300)
    eq(u.rows()[0][3] if u.rows() else app._row_status(0), "不一致", "單價填 9999 → 不一致")
    det = {d[2]: d for d in app.results[0][1]}
    eq(det["單價"][5], "不一致", "單價欄不一致")
    has(det["廠牌"][6], "沒有填", "沒填的廠牌標需確認")
    eq(det["入帳日期"][5], "一致", "日期可以填 1010101")

    section("再打開修改：帶出上次填的")
    u.pump(300)
    dlg = open_form(lambda: u.click(app.rv_btns["correct"]))
    es = entries(dlg)
    eq([e.get() for e in es][:3], GOOD[:3], "上次填的還在")
    for i in (3, 5):
        u.click(es[i])
        u.key("End")
        for _ in range(len(es[i].get())):
            u.key("BackSpace", ms=0)
        u.type(GOOD[i])
    u.key("Return")
    u.pump(300)
    eq(app._row_status(0), "一致", "全部相符 → 一致")
    f = app.results[0][0][0]
    eq(f.key, "123456789-123", "編號是手動填的")
    u.key("Escape")
    u.pump(300)
    eq(u.rows()[0][2], "123456789-123", "清單顯示編號")
    has(core.registration_list([r for r, _ in app._all_eff()], app.final[3], app.ov)[0], "123456789 123", "會列入登錄清單")

    section("其他標記不會因為手動填寫而失效")
    u.click_row(app.tree, "0")
    u.click(app.btn_registered)
    check(app.ov.is_registered(app.results[0][0][0]), "標已登錄")
    app._rematch()
    check(app.ov.is_registered(app.results[0][0][0]), "重新比對後還是已登錄")
    u.start(False, r2)


def r2(u):
    section("第二輪沿用手動填寫的內容")
    eq(u.rows()[0][3], "一致", "殘值處理清冊上有 123 → 一致")
    check(app.ov.is_registered(app.results[0][0][0]), "已登錄的標記還在")
    has(app._sheet_text(0), "123456789-123", "紙本排序看得到編號")
    with zipfile.ZipFile(cache) as z:
        m = json.loads(z.read("meta.json"))["pages"][0]
    check(m["ok"] is False and not m["values"], "辨識暫存仍是原本的結果")

    section("清除手動填寫")
    u.select(0)
    dlg = open_form(lambda: u.click(app.btn_correct))
    u.click(u.button(dlg, "清除手動填寫"))
    u.pump(300)
    f = app.results[0][0][0]
    check(not f.ok and not f.manual and not f.values, "回到讀不到表格")
    eq(u.rows()[0][3], "需確認", "又是需確認")
    eq(u.rows()[0][4].replace("【已登錄】", ""), NOTE, "說明也恢復")
    u.close()


u.run(lambda u: u.start(True, r1))
finish()
