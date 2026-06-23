"""测试运行脚本。

用法：
    python run_tests.py                 # 跑所有测试
    python run_tests.py -k sanitizer     # 只跑匹配关键字的测试
    python run_tests.py --cov            # 跑覆盖率
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent


def main() -> int:
    args = [str(ROOT / "tests")]
    args.extend(sys.argv[1:])
    return pytest.main(args)


if __name__ == "__main__":
    sys.exit(main())
