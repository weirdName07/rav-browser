"""Regenerate the offline host data from a locally downloaded AdAway hosts.txt."""
import argparse
from hashlib import sha256
from pathlib import Path
import re

HEADER = """# AdAway default blocklist, adapted for rav (sorted unique hostnames, without localhost)
# Kicelo, Dominik Schuermann and AdAway contributors
# https://github.com/AdAway/adaway.github.io/commits/master
# https://raw.githubusercontent.com/AdAway/adaway.github.io/master/hosts.txt
# CC BY 3.0 https://creativecommons.org/licenses/by/3.0/
# Source SHA256 {digest}
"""


def extract(data):
    if b"CC Attribution 3.0" not in data:
        raise ValueError("Review the upstream license before importing")
    hosts = set()
    for line in data.decode("utf-8").splitlines():
        fields = line.partition("#")[0].split()
        if not fields or fields[0] not in {"0.0.0.0", "127.0.0.1"}:
            continue
        for name in fields[1:]:
            name = name.lower().rstrip(".")
            if name == "localhost":
                continue
            if len(name) > 253 or not re.fullmatch(r"(?:[a-z0-9-]{1,63}\.)+[a-z]{2,63}", name):
                raise ValueError(f"Unexpected host {name!r}")
            hosts.add(name)
    if not 1000 < len(hosts) < 50000:
        raise ValueError("Unexpected list size")
    return HEADER.format(digest=sha256(data).hexdigest()) + "\n".join(sorted(hosts)) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("hosts", type=Path)
    source = parser.parse_args().hosts
    output = Path(__file__).resolve().parents[1] / "shared" / "adaway.txt"
    output.write_text(extract(source.read_bytes()), encoding="utf-8", newline="\n")