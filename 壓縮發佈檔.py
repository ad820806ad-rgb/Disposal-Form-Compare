"""把 發佈\\報廢需求單比對 壓縮成 zip（打包exe.bat 會呼叫）。
剛打包完的檔案常被防毒軟體掃描而暫時鎖住，所以遇到「檔案被佔用」會等一下重試。"""
import sys
import time
import zipfile
from pathlib import Path

here = Path(__file__).resolve().parent
src = here / "發佈" / "報廢需求單比對"
out = here / "發佈" / "報廢需求單比對.zip"


def read_with_retry(p: Path, tries=20):
    for i in range(tries):
        try:
            return p.read_bytes()
        except PermissionError:
            time.sleep(1.5)
    raise PermissionError(f"檔案一直被佔用：{p}")


with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
    files = [p for p in src.rglob("*") if p.is_file()]
    for i, p in enumerate(files, 1):
        z.writestr(str(Path(src.name) / p.relative_to(src)), read_with_retry(p))
        if i % 200 == 0:
            print(f"  {i}/{len(files)}")
print(f"zip 完成：{out}（{out.stat().st_size / 1024 / 1024:.0f} MB）")
sys.exit(0)
