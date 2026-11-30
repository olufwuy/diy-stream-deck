"""Запуск Стримдека без окна консоли: двойной клик по этому файлу (.pyw открывается pythonw.exe).

Для отладки с логом в консоли — `py app/main.py` из терминала.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import main  # noqa: E402

sys.exit(main.main())
