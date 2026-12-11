"""Download selected optional style references and validate their bytes."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from urllib.request import urlopen


BASE = "https://raw.githubusercontent.com/mrkdek/infografika-skill/main/references/"
ROOT = Path(__file__).resolve().parents[1]
MAX_BYTES = 16 * 1024 * 1024
SIGNATURES = {".png": b"\x89PNG\r\n\x1a\n", ".jpg": b"\xff\xd8\xff"}


def valid(data, name, digest):
    return (
        len(data) <= MAX_BYTES
        and data.startswith(SIGNATURES[Path(name).suffix])
        and sha256(data).hexdigest() == digest
    )


def main():
    hashes = json.loads((ROOT / "scripts" / "reference-sha256.json").read_text())
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("names", nargs="*", help="Имена из каталога, например 2.jpg. Без имён — все.")
    parser.add_argument("--dest", type=Path, default=ROOT / "references")
    args = parser.parse_args()
    names = list(dict.fromkeys(args.names or hashes))
    for name in names:
        if name not in hashes or Path(name).name != name or Path(name).suffix not in SIGNATURES:
            parser.error(f"Неизвестный референс: {name}")

    args.dest.mkdir(parents=True, exist_ok=True)
    for name in names:
        target = args.dest / name
        try:
            if target.exists():
                with target.open("rb") as current:
                    if not valid(current.read(MAX_BYTES + 1), name, hashes[name]):
                        parser.exit(1, f"{target}: отличается от оригинала и не перезаписан.\n")
            else:
                with urlopen(BASE + name, timeout=20) as response:
                    data = response.read(MAX_BYTES + 1)
                if not valid(data, name, hashes[name]):
                    parser.exit(1, f"{name}: файл не прошёл проверку формата и SHA-256.\n")
                with target.open("xb") as output:
                    output.write(data)
        except OSError as error:
            parser.exit(1, f"{name}: {error}\n")
        print(target)


if __name__ == "__main__":
    main()
