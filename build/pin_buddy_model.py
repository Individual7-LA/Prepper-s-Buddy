import hashlib
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BUDDY = os.path.join(HERE, "..", "app", "buddy.py")

code = open(BUDDY, encoding="utf8").read()
for path in sys.argv[1:]:
    name = os.path.basename(path)
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    size = os.path.getsize(path)
    entry = re.compile(r'("file": "' + re.escape(name) + r'",\n\s+"url": [^\n]+\n\s+"size": )\d+(,\n\s+"sha256": )"[0-9a-f]*"')
    code, count = entry.subn(lambda m: f'{m.group(1)}{size}{m.group(2)}"{digest.hexdigest()}"', code)
    if not count:
        sys.exit(f"{name} isn't in MODEL_DOWNLOADS")
    print(f"{name}: {size} bytes, sha256 {digest.hexdigest()}")
open(BUDDY, "w", encoding="utf8").write(code)
