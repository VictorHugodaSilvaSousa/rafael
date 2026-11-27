from pathlib import Path
import sys

# Scheduled tasks may start from C:\Windows\System32 rather than Rafael's root.
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from actions.nead_student_monitor import nead_student_monitor

if __name__ == "__main__":
    print(nead_student_monitor({"action": "report"}))
