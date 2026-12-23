"""需求單掃描可以加入好幾份（開畫面）：預載一份、按「加入多份…」加入檔案、自由勾選要比對哪幾份，
換了勾選就從第 1 步重跑，和「比對新文件」共用同一份清單，下次打開記得。只用假資料。"""
import json
import os
import shutil

from 共用 import FORMS_PDF, HARD_PDF, UI, check, core, eq, finish, has, section

u = UI("21_多份需求單", forms=(FORMS_PDF, HARD_PDF), tick_all=False)
app, ui = u.app, u.ui
scan = u.w / "需求單掃描"
other = u.w / "別的地方"
other.mkdir()
third = other / "第三份.pdf"
shutil.copy(HARD_PDF, third)
same = other / FORMS_PDF.name  # 和資料夾裡的同名
shutil.copy(FORMS_PDF, same)
(other / "壞掉.pdf").write_bytes(b"not a pdf")
answer = {}
ui.filedialog.askopenfilename = lambda *a, **k: str(answer.pop("one", ""))
ui.filedialog.askopenfilenames = lambda *a, **k: tuple(map(str, answer.pop("many", ())))


def label():
    return app._sc_n[0].cget("text")


def files():
    return sorted({app.results[i][0][0].file for i in app.results})


def ticks():
    return [(p.name, on) for p, on in app.fl["rows"]]


def tick(i):
    u.click_row(app.fl["tree"], str(i), col="#2")
    u.pump(200)


def dlg_open():
    return app.fl["dlg"].winfo_exists()


def s0(u):
    section("沒選過：資料夾裡有好幾份，只先載入最新的一份")
    os.utime(scan / FORMS_PDF.name, (2_000_000_000, 2_000_000_000))
    app.form_list = []  # 上面改了檔案時間：當成剛打開
    app._refresh_counts_of_inputs()
    eq([p.name for p in app._form_files()], [FORMS_PDF.name], "只勾最新的一份")
    has(label(), FORMS_PDF.name, "起步卡寫檔名")
    has(label(), "清單共 2 份", "也寫清單有幾份")

    section("「加入多份…」：加入檔案、勾選")
    u.click(app.btn_more_forms)
    u.pump(400)
    eq(sorted(ticks()), sorted([(FORMS_PDF.name, True), (HARD_PDF.name, False)]), "列出兩份，勾一份")
    fl = app.fl
    answer["many"] = [third, other / "壞掉.pdf"]
    u.click(fl["btn_add"])
    u.pump(300)
    eq(len(fl["rows"]), 4, "一次加入兩個檔案")
    eq(ticks()[2:], [("第三份.pdf", True), ("壞掉.pdf", False)], "加入的自動勾；打不開的不勾")
    tick(3)
    eq(ticks()[3][1], False, "打不開的點了也不會勾")
    has(fl["lbl"].cget("text"), "勾了 2 份，共 6 頁", "寫勾了幾份、幾頁")
    eq(fl["btn_ok"].cget("text"), "確定", "還沒檢查過：按確定只記住")
    u.shot("選擇需求單.png", dlg=fl["dlg"])
    u.click(fl["btn_none"])
    eq(str(fl["btn_ok"]["state"]), "disabled", "一份都沒勾不能按確定")
    first = next(i for i, (p, _k) in enumerate(fl["rows"]) if p.name == FORMS_PDF.name)
    tick(first)

    section("同名的兩份不能一起勾")
    answer["many"] = [same]
    u.click(fl["btn_add"])
    u.pump(200)
    has(fl["lbl"].cget("text"), "檔名都是", "說明原因")
    eq(str(fl["btn_ok"]["state"]), "disabled", "不能按確定")
    fl["tree"].selection_set("3", "4")  # 壞掉的、同名的
    u.click(fl["btn_del"])
    u.pump(200)
    eq(len(fl["rows"]), 3, "從清單移除選到的兩列")
    check(same.exists(), "檔案沒有被刪除")
    tick(2)
    u.click(fl["btn_ok"])
    u.pump(300)
    check(not dlg_open(), "視窗關掉")
    has(label(), "勾了 2 份（清單共 3 份）", "起步卡寫勾了幾份")
    eq(len(app.results), 0, "還沒按開始檢查，不會自己跑")
    u.start(True, s1)


def s1(u):
    section("只比對勾的那幾份")
    eq(files(), sorted([FORMS_PDF.name, "第三份.pdf"]), "兩份都在，沒勾的不在")
    eq(len(app.results), 6, "6 頁")
    i = next(i for i in app.results if app.results[i][0][0].file == FORMS_PDF.name and app._row_status(i) in (ui.DIFF, ui.CHECK))
    u.select(i)
    u.click(app.btn_mark_page)
    app.marked = app.results[i][0][0].page

    section("步驟 1 點檔名：改勾選就重新檢查")
    app._view_step(0)
    u.pump(300)
    u.click(app.lbl_forms_n.widgets[0])
    u.pump(400)
    check(dlg_open(), "打開同一個視窗")
    eq(app.fl["btn_ok"].cget("text"), "確定", "沒改勾選：不用重跑")
    tick(2)
    has(app.fl["btn_ok"].cget("text"), "重新檢查", "改了勾選：按鈕寫會重新檢查")
    u.click(app.fl["btn_ok"])
    u.pump(300)
    u.wait_done(s2)


def s2(u):
    eq(files(), [FORMS_PDF.name], "只剩勾的那一份")
    f = next(r[0][0] for r in app.results.values() if r[0][0].page == app.marked)
    check(app.ov.was_checked(f), "之前的標記還在")

    section("比對新文件：新的那份單獨勾，舊的留在清單")
    new = u.w / "新的一批.pdf"
    shutil.copy(HARD_PDF, new)
    answer["one"] = new
    u.click(app.btn_new)
    u.wait_done(s3)


def s3(u):
    eq(files(), ["新的一批.pdf"], "只比對新的")
    eq([(p.name, k) for p, k in app.form_list if k], [("新的一批.pdf", True)], "只勾新的")
    eq(len(app.form_list), 4, "舊的三份還在清單，可以再勾回來")
    section("下次打開記得清單和勾選")
    saved = json.loads((core.HERE / core.DATA_DIR / core.LAYOUT_FILE).read_text(encoding="utf-8"))["inputs"]
    rows = ui.App._load_form_list(saved)
    eq([(p.name, k) for p, k in rows], [(p.name, k) for p, k in app.form_list], "介面設定讀回來一樣")
    (u.w / "新的一批.pdf").unlink()
    rows = ui.App._load_form_list(saved)
    eq((len(rows), sum(k for _p, k in rows)), (3, 1), "勾的檔案不見了：拿掉，改勾一份")
    u.close()


u.run(s0)
finish()
