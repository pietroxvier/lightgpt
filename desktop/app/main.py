import sys
from pathlib import Path

# Add project root to sys.path if not present
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.container import ApplicationContainer
from ui.qt.app_window import run_qt_app


def main():
    container = ApplicationContainer(base_dir=ROOT_DIR)
    raise SystemExit(run_qt_app(container))


if __name__ == "__main__":
    main()
