"""選檔案（開畫面）：需求單掃描、清冊一次處理一個檔案。起步卡按「選擇檔案…」選 PDF、Excel，
顯示檔名、清冊讀好筆數；選過的檔案記在介面設定，下次沿用；沒選就按開始檢查時直接跳出選檔視窗。只用假資料。"""
import json
import shutil

from 共用 import FORMS_PDF, HARD_PDF, UI, check, core, eq, finish, has, section

u = UI("13_選檔", forms=(FORMS_PDF, HARD_PDF))
app = u.app
ui = u.ui
picked = []
answer = {}


def fake_open(*a, **k):
    picked.append(k.get("title", ""))
    return answer.pop("next", "")


ui.filedialog.askopenfilename = fake_open
# 另一個資料夾裡的檔案（不是程式旁的預設資料夾）
other = u.w / "別的地方"
other.mkdir()
shutil.copy(FORMS_PDF, other / "這次的需求單.pdf")
shutil.copy(next((u.w / "清冊").iterdir()), other / "這次的清冊.xlsx")


def s1(u):
    section("起步卡選檔案")
    check(app.btn_choose_forms.winfo_ismapped(), "起步卡有「選擇檔案…」")
    answer["next"] = str(other / "這次的需求單.pdf")
    u.click(app.btn_choose_forms)
    has(picked[-1], "需求單", "開的是選需求單的視窗")
    eq(app.var_forms.get(), str(other / "這次的需求單.pdf"), "記下選的 PDF")
    has(app._sc_n[0].cget("text"), "這次的需求單.pdf", "起步卡顯示檔名")
    answer["next"] = str(other / "這次的清冊.xlsx")
    u.click(app.btn_choose_register)
    has(picked[-1], "清冊", "開的是選清冊的視窗")
    u.wait(lambda: "這次的清冊.xlsx，已載入" in app._sc_n[1].cget("text"), s2, "清冊讀好")


def s2(u):
    has(app._sc_n[1].cget("text"), "這次的清冊.xlsx，已載入 3 筆", "清冊顯示檔名和筆數")
    saved = json.loads((core.HERE / ui.LAYOUT_FILE).read_text(encoding="utf-8")).get("inputs", {})
    eq(saved, {"forms": str(other / "這次的需求單.pdf"), "register": str(other / "這次的清冊.xlsx")}, "記在介面設定，下次沿用")
    u.start(True, s3)


def s3(u):
    section("只處理選的那一個檔案")
    eq(sorted({app.results[i][0][0].file for i in app.results}), ["這次的需求單.pdf"], "只辨識選的 PDF（資料夾裡另外兩個不算）")
    eq(len(app.results), 3, "3 頁")
    section("沒選檔案就按開始：直接跳出選檔視窗")
    app.var_forms.set(str(u.w / "空資料夾"))
    n = len(picked)
    app.start(True)  # 選檔視窗按取消
    eq(len(picked), n + 1, "跳出選需求單的視窗")
    eq(len(app.results), 3, "按取消就不開始")
    u.close()


u.run(s1)
finish()
