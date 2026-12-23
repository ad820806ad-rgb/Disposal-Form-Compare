"""殘值處理清冊選檔、開始新的一批（開畫面）：第 4 步按「選擇殘值處理清冊…」選 PDF；第二輪還沒選就跳出選檔視窗；
做完按「開始新的一批…」：取消不動、確定就清掉結果回到起步卡，需求單掃描、殘值處理清冊要重新選（清冊沿用），
報表、人工確認紀錄、檔案都不刪；沒選就按開始檢查直接跳出選檔視窗。只用假資料。"""
import json

from 共用 import UI, check, core, eq, finish, has, section

u = UI("26_新的一批")
app = u.app
ui = u.ui
picked, answer, asked = [], {}, []


def fake_open(*a, **k):
    picked.append(k.get("title", ""))
    nxt = answer.pop("next", ())
    return tuple(str(f) for f in nxt) if isinstance(nxt, (list, tuple)) else ((str(nxt),) if nxt else ())


def fake_dir(*a, **k):
    picked.append(k.get("title", ""))
    return str(answer.pop("next", ""))


def fake_ask(title, msg, **k):
    asked.append((title, msg))
    return answer.pop("ok", False)


ui.filedialog.askopenfilenames = fake_open
ui.filedialog.askdirectory = fake_dir
ui.messagebox.askokcancel = fake_ask
ledger_pdf = next((u.w / "殘值處理清冊").iterdir())


def saved_inputs():
    return json.loads(core.data_path(core.LAYOUT_FILE).read_text(encoding="utf-8")).get("inputs", {})


def r0(u):
    u.start(True, r1)


def r1(u):
    eq(len(app.results), 3, "第一輪：3 頁")
    section("最上面一列放得下")
    right = app.winfo_rootx() + app.winfo_width()
    fits = lambda w: w.winfo_ismapped() and w.winfo_rootx() + w.winfo_width() <= right  # noqa: E731
    check(all(fits(s["title"]) for s in app.steps), "五個步驟的名稱都看得到",
          [(s["title"].cget("text"), s["title"].winfo_ismapped()) for s in app.steps])
    check(fits(app.btn_new), "「比對新文件」按鈕看得到", app.btn_new.cget("text"))
    check(not app.btn_new_batch.winfo_ismapped(), "「開始新的一批…」在第 5 步，還沒做完不出現")
    section("第二輪還沒選殘值處理清冊：直接跳出選檔視窗")
    app.var_ledger.set("")
    eq(app.lbl_ledger_n.cget("text"), "還沒選檔案", "第 4 步顯示還沒選檔案")
    n = len(picked)
    app.start(False)  # 選檔視窗按取消
    eq(len(picked), n + 1, "跳出選殘值處理清冊的視窗")
    has(picked[-1], "殘值處理清冊", "標題是殘值處理清冊")
    check(app.first_round and app.final is not None, "按取消就不開始（還是第一輪的結果）")

    section("第 4 步「選擇殘值處理清冊…」")
    eq(app.btn_open_ledger.cget("text"), "選擇殘值處理清冊…", "按鈕名稱")
    answer["next"] = [ledger_pdf]
    app.btn_open_ledger.invoke()
    eq(app.var_ledger.get(), str(ledger_pdf), "記下選的 PDF")
    eq(app.lbl_ledger_n.cget("text"), ledger_pdf.name, "顯示檔名")
    eq(saved_inputs().get("ledger"), str(ledger_pdf), "記在介面設定")
    answer["next"] = u.w / "殘值處理清冊"
    app.btn_ledger_dir.invoke()
    eq(app.var_ledger.get(), str(u.w / "殘值處理清冊"), "也可以選整個資料夾")
    eq(app.lbl_ledger_n.cget("text"), "1 個 PDF", "資料夾裡的 PDF 數")
    u.start(False, r2)


def r2(u):
    check(not app.first_round and app.final is not None and app.final[0] is not None, "第二輪用選的殘值處理清冊比對完")
    app.write_report()
    reports = sorted((core.HERE / "報表").glob("比對結果_*.xlsx"))
    check(reports, "有第二輪報表")
    ov_file = core.data_path(core.OVERRIDE_FILE)
    app.ov.set_fixed(app.results[min(app.results)][0][0], True)  # 隨便留一筆人工紀錄，確認不會被刪
    reg_before = app.var_register.get()

    section("開始新的一批：按取消不動")
    check(app.btn_new_batch.winfo_ismapped(), "第二輪做完，第 5 步出現「開始新的一批…」")
    answer["ok"] = False
    u.click(app.btn_new_batch)
    eq(len(asked), 1, "先問要不要開始新的一批")
    has(asked[-1][1], "不會刪", "說明報表、紀錄、檔案不會刪")
    eq(len(app.results), 3, "按取消：結果還在")

    section("開始新的一批：確定")
    u.pump(400)  # 防抖：同一個按鈕 0.25 秒內再按不算
    answer["ok"] = True
    app.btn_new_batch.invoke()
    u.pump(300)
    eq((len(app.results), app.final, app.copied), (0, None, False), "結果清掉、回到還沒開始的狀態")
    check(app.first_round, "回到第一輪")
    check(app._start_shown, "出現起步卡")
    eq((app.var_forms.get(), app.var_ledger.get()), ("", ""), "需求單掃描、殘值處理清冊要重新選")
    eq(app.var_register.get(), reg_before, "清冊沿用")
    eq((saved_inputs().get("forms"), saved_inputs().get("ledger")), ("", ""), "介面設定也記成要重新選（下次打開也一樣）")
    eq(app._sc_n[0].cget("text"), "還沒選檔案", "起步卡：需求單還沒選")
    eq(app.lbl_ledger_n.cget("text"), "還沒選檔案", "第 4 步：殘值處理清冊還沒選")
    check(all(r.exists() for r in reports), "報表沒有刪")
    check(ov_file.exists() and app.ov.fixed, "人工確認紀錄沒有刪")
    check(ledger_pdf.exists() and any((u.w / "需求單掃描").iterdir()), "掃描檔、殘值處理清冊檔沒有動")

    eq([on for _p, on in app.form_list], [False] * len(app.form_list), "做過的需求單留在清單裡，都沒勾")
    check(app.form_list, "清單還在，可以再勾回來")

    section("下次打開：還是要重新選")
    eq([on for _p, on in ui.App._load_form_list(saved_inputs())], [False] * len(app.form_list), "清單讀回來也都沒勾")
    eq(app._layout.get("inputs", {}).get("forms"), "", "介面設定的 forms 是空的")

    section("沒選就按開始檢查：直接跳出選檔視窗")
    n = len(picked)
    app.start(True)  # 按取消
    eq(len(picked), n + 1, "跳出選需求單的視窗")
    eq(len(app.results), 0, "按取消就不開始")
    answer["next"] = [next((u.w / "需求單掃描").iterdir())]
    app.btn_choose_forms.invoke()
    u.start(True, r3)


def r3(u):
    eq(len(app.results), 3, "選了新的掃描檔就能開始下一批")
    check(not app._start_shown, "起步卡收起來")
    u.close()


u.run(r0)
finish()
