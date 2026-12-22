"""每週更新：行情檔（個股名單、贏 0050 頁用）與說法驗證。沒到期就立刻結束；失敗保留舊資料。"""
import os
import subprocess
import sys
import time

import claims
import market_data

HERE = os.path.dirname(os.path.abspath(__file__))


def due(path, days=6.5):
    return not os.path.exists(path) or time.time() - os.path.getmtime(path) > days * 86400


def main():
    jobs = [f for f, p in (("market_data.py", market_data.PRICES), ("claims.py", claims.OUT)) if due(p)]
    procs = [subprocess.Popen([sys.executable, "-X", "utf8", os.path.join(HERE, f)]) for f in jobs]
    codes = [p.wait() for p in procs]
    print("每週更新：" + ("、".join("%s=%d" % x for x in zip(jobs, codes, strict=True)) or "還沒到期"))
    return max(codes, default=0)


if __name__ == "__main__":
    sys.exit(main())
