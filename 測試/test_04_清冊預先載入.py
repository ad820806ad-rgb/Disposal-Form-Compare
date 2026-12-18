"""清冊預先載入（開畫面）：開程式就讀、比對時不重讀、清冊換新才重讀、壞檔顯示讀取失敗、換回來再讀。只用假資料。"""
import os
import shutil
import time

from 共用 import UI, check, core, eq, finish, has, section

calls = []
orig = core.load_register


def counting(paths):
    calls.append([p.name for p in paths])
    time.sleep(0.5)  # 模擬大清冊讀比較久
    return orig(paths)


core.load_register = counting
u = UI("04_清冊預先載入")
app = u.app
reg = u.w / "清冊"
bad = u.w / "壞清冊"
bad.mkdir()
(bad / "壞掉的清冊.xlsx").write_bytes(b"not an excel file")
lbl = lambda: app.lbl_register_n.cget("text")  # noqa: E731


def s1(u):
    section("開程式就預先載入")
    u.wait(lambda: "已載入" in lbl(), s2, "預先載入")


def s2(u):
    has(lbl(), "已載入 3 筆", "清冊顯示已載入 3 筆")
    eq(len(calls), 1, "讀了 1 次")
    u.start(True, s3)


def s3(u):
    section("比對時不重讀")
    eq(len(calls), 1, "第一輪沒有重讀清冊")
    eq(len(u.rows()), 3, "第一輪完成")
    section("清冊換新才重讀")
    f = reg / "假財產清冊.xlsx"
    st = f.stat()
    os.utime(f, ns=(st.st_atime_ns, st.st_mtime_ns + 5_000_000_000))
    app._preload_register()
    u.wait(lambda: len(calls) >= 2 and "已載入" in lbl(), s4, "改檔後重讀")


def s4(u):
    eq(len(calls), 2, "檔案改過才重讀 1 次")
    u.start(False, s5)


def s5(u):
    eq(len(calls), 2, "第二輪沒有重讀")
    section("壞掉的清冊")
    app.var_register.set(str(bad))
    u.wait(lambda: "失敗" in lbl(), s6, "壞檔")


def s6(u):
    has(lbl(), "讀取失敗", "顯示讀取失敗")
    check(any(m[0] == "error" for m in u.msgs), "跳出錯誤訊息")
    app.var_register.set(str(reg))
    u.wait(lambda: "已載入" in lbl(), s7, "換回")


def s7(u):
    has(lbl(), "已載入 3 筆", "換回原本的清冊")
    u.close()


u.run(s1)
finish()
