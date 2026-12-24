"""需求單掃描選好幾份（開畫面）：沒選過只用預設資料夾裡最新的一份；按住 Ctrl 選好幾個檔案；
點步驟 1 的檔名、「比對新文件」開的都是同一個選檔視窗；下次打開記得選的檔案。只用假資料。"""
import json
import os
import shutil

from 共用 import FORMS_PDF, HARD_PDF, UI, check, core, eq, finish, has, section

u = UI("21_多份需求單", forms=(FORMS_PDF, HARD_PDF), tick_all=False)
app, ui = u.app, u.ui
scan = u.w / "需求單掃描"
other = u.w / "別的地方"
other.mkdir()
third, fourth = other / "第三份.pdf", other / "第四份.pdf"
shutil.copy(HARD_PDF, third)
shutil.copy(FORMS_PDF, fourth)
new = other / "新的一批.pdf"
shutil.copy(HARD_PDF, new)
answer = {}
picked = []


def many(*a, **k):
    picked.append(k.get("title", ""))
    return tuple(map(str, answer.pop("many", ())))  # 沒指定＝按取消


ui.filedialog.askopenfilenames = many


def label():
    return app._sc_n[0].cget("text")


def files():
    return sorted({app.results[i][0][0].file for i in app.results})


def s0(u):
    section("沒選過：預設資料夾裡有好幾份，只用最新的一份")
    os.utime(scan / FORMS_PDF.name, (2_000_000_000, 2_000_000_000))
    app._refresh_counts_of_inputs()
    eq([p.name for p in app._form_files()], [FORMS_PDF.name], "只用最新的一份")
    has(label(), FORMS_PDF.name, "起步卡寫檔名")
    has(label(), "最新的一份", "也寫這是資料夾裡最新的一份")
    os.utime(scan / HARD_PDF.name, (2_100_000_000, 2_100_000_000))
    app._refresh_counts_of_inputs()
    eq([p.name for p in app._form_files()], [HARD_PDF.name], "放進更新的掃描檔：改用那一份")
    check(not hasattr(app, "btn_more_forms") and not hasattr(app, "open_forms"), "沒有「加入多份…」勾選清單")

    section("按住 Ctrl 選好幾個")
    answer["many"] = [fourth, third]
    app.btn_choose_forms.invoke()
    has(picked[-1], "Ctrl", "選檔視窗說可以按住 Ctrl 選好幾個")
    eq([p.name for p in app._form_files()], ["第三份.pdf", "第四份.pdf"], "用選的兩份（依檔名排序）")
    has(label(), "2 個 PDF", "起步卡寫 2 個 PDF")
    check("最新的一份" not in label(), "自己選的：不寫「最新的一份」")
    u.start(True, s1)


def s1(u):
    section("只比對選的那幾份")
    eq(files(), ["第三份.pdf", "第四份.pdf"], "兩份都比對，預設資料夾裡的不算")
    eq(len(app.results), 6, "6 頁")

    section("步驟 1 點檔名：開同一個選檔視窗")
    app._view_step(0)
    u.pump(300)
    n = len(picked)
    u.click(app.lbl_forms_n.widgets[0])  # 選檔視窗按取消
    u.pump(300)
    eq(len(picked), n + 1, "跳出選需求單的視窗")
    eq(files(), ["第三份.pdf", "第四份.pdf"], "按取消：結果不變")
    eq([p.name for p in app._form_files()], ["第三份.pdf", "第四份.pdf"], "按取消：選的檔案不變")

    section("比對新文件：選好就從第 1 步重跑")
    answer["many"] = [new]
    u.click(app.btn_new)
    u.wait_done(s2)


def s2(u):
    eq(files(), ["新的一批.pdf"], "只比對新選的")
    section("下次打開記得選的檔案")
    saved = json.loads(core.data_path(core.LAYOUT_FILE).read_text(encoding="utf-8"))["inputs"]
    eq(saved.get("forms"), str(new), "介面設定記下選的檔案")
    check("forms_list" not in saved, "沒有存需求單清單")
    u.close()


u.run(s0)
finish()
