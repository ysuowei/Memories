
import ast
import sys
from pathlib import Path

files_to_check = [
    "app/modules/memory/schemas.py",
    "app/modules/memory/service.py",
    "app/modules/memory/repository.py",
    "app/modules/memory/router.py",
]

all_ok = True
for f in files_to_check:
    try:
        ast.parse(Path(f).read_text(encoding="utf-8"), filename=f)
        print(f"OK {f}")
    except SyntaxError as e:
        print(f"ERROR {f}:")
        print(f"  Line {e.lineno}: {e.text}")
        print(f"  {e.msg}")
        all_ok = False

if all_ok:
    print("\nAll backend files syntax OK")
    sys.exit(0)
else:
    print("\nSome files have syntax errors")
    sys.exit(1)
