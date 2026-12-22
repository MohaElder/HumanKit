"""Optional local CMUdict export for device speech. Pass cmudict/data and dist."""

import gzip
from pathlib import Path
import json
import re
import shutil
import sys


def export(source, dest):
    words = {}
    for row in (source / "cmudict.dict").read_text().splitlines():
        fields = row.partition("#")[0].split()
        if len(fields) < 2 or not re.fullmatch("[a-z']+", fields[0]):
            continue
        words.setdefault(fields[0], " ".join(fields[1:]))
    if not words:
        raise ValueError("No dictionary entries")
    shutil.copyfile(source / "LICENSE", dest / "CMUdict-LICENSE.txt")
    data = json.dumps(words, separators=(",", ":")).encode()
    (dest / "english.bin").write_bytes(gzip.compress(data, mtime=0))
    print(len(words), "English pronunciation entries")


if __name__ == "__main__":
    export(*(Path(p) for p in sys.argv[1:]))
