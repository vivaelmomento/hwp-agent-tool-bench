"""Experiment: remove the stored line-layout cache from an HWPX so that Hangul re-flows on open.

Usage: python harness/strip_lineseg.py <in.hwpx> <out.hwpx>
Only Contents/section*.xml is touched: every <hp:linesegarray>...</hp:linesegarray> element is
removed. All other ZIP entries are copied as they are (mimetype stays first and stored).
This is a finishing-step experiment for the pipeline, not a result of any benchmarked tool.
"""
from __future__ import annotations

import re
import sys
import zipfile

PATTERN = re.compile(rb"<hp:linesegarray>.*?</hp:linesegarray>|<hp:linesegarray\s*/>", re.S)


def main() -> None:
    src, dst = sys.argv[1], sys.argv[2]
    removed = 0
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(dst, "w") as zout:
        for info in zin.infolist():
            data = zin.read(info.filename)
            if re.fullmatch(r"Contents/section\d+\.xml", info.filename):
                data, n = PATTERN.subn(b"", data)
                removed += n
            zout.writestr(info, data, compress_type=info.compress_type)
    print(f"removed {removed} linesegarray elements -> {dst}")


if __name__ == "__main__":
    main()
