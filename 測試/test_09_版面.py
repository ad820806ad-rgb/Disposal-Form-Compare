"""版面（開畫面）：拖分隔線、資料夾設定展開，關掉再開會記住；1280×760 小視窗時按鈕都看得到。只用假資料。"""
import json

from 共用 import UI, check, core, eq, finish, section

u = UI("09_版面")


def r1(u):
    app = u.app
    section("記住版面")
    u.select(2)
    u.click(app.btn_notreg)
    check(app.chips["無法登錄"].winfo_ismapped(), "有無法登錄時顯示統計")
    u.click(app.btn_folders)
    check(app.folder_grid.winfo_ismapped(), "資料夾設定展開")
    # 真的用滑鼠拖分隔線
    sx, sy = app.pw.sash_coord(0)
    u.drag(app.pw, sx + 2, app.pw.winfo_height() // 2, int(app.pw.winfo_width() * 0.30) - sx, 0)
    check(not app._fields_open and not app.tree_f.winfo_ismapped(), "細項欄位表預設收合")
    u.click(app.btn_fields)  # 展開欄位表後，上下的分隔線才是自己拖的位置
    check(app.tree_f.winfo_ismapped(), "按「顯示全部欄位」展開")
    vx, vy = app.vp.sash_coord(0)
    u.drag(app.vp, app.vp.winfo_width() // 2, vy + 2, 0, int(app.vp.winfo_height() * 0.60) - vy)
    app._save_layout()  # 關程式時會做的事（_on_close）
    data = json.loads((core.HERE / u.ui.LAYOUT_FILE).read_text(encoding="utf-8"))
    check(data, "關掉時存了版面設定", data)
    u.close()


u.run(lambda u: u.start(True, r1))

u2 = UI.__new__(UI)  # 同一個工作資料夾再開一次（不清掉版面設定）
u2.__dict__.update(u.__dict__)
u2.app = u.ui.App()
u2.app.report_callback_exception = u2._exc
u2._front()


def r2(u):
    app = u.app
    app.update()
    lr = app.pw.sash_coord(0)[0] / app.pw.winfo_width()
    tb = app.vp.sash_coord(0)[1] / app.vp.winfo_height()
    check(abs(lr - 0.30) < 0.03, "重開後左右比例沿用", f"{lr:.2f}")
    check(abs(tb - 0.60) < 0.03, "重開後上下比例沿用", f"{tb:.2f}")
    check(app.folder_grid.winfo_ismapped(), "資料夾設定維持展開")
    u.click(app.btn_folders)
    section("1280×760 小視窗")
    app.state("normal")
    app.geometry("1280x760+0+0")
    app.update()
    app.after(800, lambda: small(u))


def small(u):
    app = u.app
    u.select(1)
    app.update()
    for b in (app.btn_fixed, app.btn_correct, app.btn_notreg, app.btn_registered):
        right = b.winfo_rootx() + b.winfo_width()
        check(b.winfo_ismapped() and right <= app.winfo_rootx() + app.winfo_width(), f"「{b.cget('text')}」看得到")
    for i, c in enumerate(app.panels):  # 每一步的面板切過去看，按鈕都在面板裡
        u.step(i)
        for b in c["btns"].winfo_children():
            if not b.winfo_manager():  # 「開始審核」只在有待處理時出現
                continue
            right = b.winfo_rootx() + b.winfo_width()
            check(b.winfo_ismapped() and right <= c["frame"].winfo_rootx() + c["frame"].winfo_width() + 2,
                  f"步驟 {i + 1} 按鈕「{b.cget('text')}」看得到")
    check(app.chips["一致"].winfo_ismapped(), "統計數字沒被擠掉")
    u.shot("小視窗.png")
    u.close()


u2.run(lambda u: u.start(True, r2))
finish()
