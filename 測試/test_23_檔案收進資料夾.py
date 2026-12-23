"""報表、設定、紀錄收進資料夾：舊版（v1.4 以前）散在程式旁的檔案自動搬進去，標記和設定都沿用。
不刪除、不覆蓋；搬不動（檔案開著）就先用舊位置的，下次再搬。只用假資料。"""
import json
from unittest import mock

from 共用 import UI, check, core, eq, finish, section, workdir


def loose(w):
    return sorted(p.name for p in w.iterdir() if p.is_file())


OLD = {"人工確認紀錄.json": '{"excluded": {"a": "1"}}', "介面設定.json": '{"tour_done": true, "split_h": 0.3}', "錯字對照表.json": '{"名稱": {"印表橋": "印表機"}}'}
REPORTS = ["第一輪檢查_20261222_101010.xlsx", "比對結果_20261222_111111.xlsx", "第一輪檢查_20261222_101010_登錄清單.txt"]
MINE = ["我的筆記.xlsx", "比對結果_給主任.xlsx", "使用說明.txt"]

section("舊版的檔案搬進資料夾")
w = workdir("23_檔案收進資料夾_核心")
for n, t in OLD.items():
    (w / n).write_text(t, encoding="utf-8")
for n in REPORTS + MINE:
    (w / n).write_text(n, encoding="utf-8")
eq(core.tidy_files(), [], "全部搬好")
eq(loose(w), sorted(MINE), "程式旁只剩不是程式產生的檔案")
eq(sorted(p.name for p in (w / "報表").iterdir()), sorted(REPORTS), "報表在「報表」")
eq({p.name: p.read_text(encoding="utf-8") for p in (w / "設定與紀錄").iterdir()}, OLD, "設定、紀錄在「設定與紀錄」，內容不變")
eq(core.load_typos().fix("名稱", "印表橋"), "印表機", "錯字對照表沿用")
eq(core.tidy_files(), [], "再開一次：什麼都不做")

section("又用舊版跑過（兩邊都有）：不覆蓋、不刪除")
(w / "人工確認紀錄.json").write_text("舊版後來寫的", encoding="utf-8")
(w / REPORTS[0]).write_text("同名", encoding="utf-8")
eq(core.tidy_files(), [REPORTS[0]], "同名的報表留在原地")
d = w / "設定與紀錄"
eq((d / "人工確認紀錄.json").read_text(encoding="utf-8"), OLD["人工確認紀錄.json"], "用資料夾裡的那份")
eq([p.read_text(encoding="utf-8") for p in d.glob("人工確認紀錄_舊位置_*.json")], ["舊版後來寫的"], "舊位置的改名留著")
eq((w / "報表" / REPORTS[0]).read_text(encoding="utf-8"), REPORTS[0], "報表沒有被覆蓋")

section("搬不動（檔案開著）")
w = workdir("23_檔案收進資料夾_開著")
(w / "人工確認紀錄.json").write_text(OLD["人工確認紀錄.json"], encoding="utf-8")
(w / REPORTS[1]).write_text("x", encoding="utf-8")
with mock.patch.object(core.os, "replace", side_effect=PermissionError):
    check(core.data_path("人工確認紀錄.json") == w / "人工確認紀錄.json", "先繼續用舊位置的，標記不會不見")
    check(REPORTS[1] in core.tidy_files(), "回報搬不動的")
eq(core.tidy_files(), [], "下次開程式再搬")
eq(loose(w), [], "都搬好了")

section("開畫面：舊版的標記、設定升級後沿用")
u = UI("23_檔案收進資料夾")


def s1(u):
    u.select(1)
    u.click(u.app.btn_mark_page)
    u.app._save_layout()
    u.close()


u.run(lambda u: u.start(True, s1))
for n in ("人工確認紀錄.json", "介面設定.json"):  # 變回舊版的樣子：放在程式旁
    (u.w / "設定與紀錄" / n).rename(u.w / n)
(u.w / "設定與紀錄").rmdir()
saved = json.loads((u.w / "介面設定.json").read_text(encoding="utf-8"))
core.tidy_files()
u2 = UI.__new__(UI)
u2.__dict__.update(u.__dict__)
u2.app = u.ui.App()
u2.app.report_callback_exception = u2._exc
u2._front()


def s2(u):
    check(u.app.ov.was_checked(u.app.results[1][0][0]), "之前按「整頁無異常」的標記還在")
    eq(u.app._layout.get("split_h"), saved["split_h"], "版面設定還在")
    eq(loose(u.w), [], "程式旁沒有散落的檔案")
    u.close()


u2.run(lambda u: u.start(True, s2))
finish()
