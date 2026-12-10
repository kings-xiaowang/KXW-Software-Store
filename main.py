"""KXW SOFTWARE STORE 启动入口。

用法：
    python main.py
"""

from __future__ import annotations

import sys

from kxw.app import run

if __name__ == "__main__":
    sys.exit(run())