"""Export visually approved cards as one checked, flat ZIP."""
import argparse
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from zipfile import ZIP_STORED, ZipFile

from PIL import Image, ImageOps

SIZE = (1500, 2000)
FORMATS = {"JPEG", "PNG", "WEBP"}


def encode_card(path):
    with Image.open(path) as source:
        if source.format not in FORMATS or getattr(source, "n_frames", 1) != 1:
            raise ValueError(f"{path}: нужен один кадр JPEG, PNG или WebP.")
        source.verify()
    with Image.open(path) as source:
        source.load()
        card = ImageOps.exif_transpose(source)
        w, h = card.size
        # Permit only rounding to the nearest pixel when a generator emits 3:4.
        if abs(4 * w - 3 * h) > 2:
            raise ValueError(f"{path}: формат {w}×{h}, нужен 3:4 без растяжения.")
        if "A" in card.getbands() or "transparency" in card.info:
            if card.convert("RGBA").getchannel("A").getextrema()[0] != 255:
                raise ValueError(f"{path}: есть прозрачность, нужен готовый непрозрачный кадр.")
        icc = card.info.get("icc_profile") if card.mode == "RGB" else None
        card = ImageOps.fit(card.convert("RGB"), SIZE, Image.Resampling.LANCZOS)
        output = BytesIO()
        card.save(output, "JPEG", quality=95, subsampling=0, optimize=True, icc_profile=icc)
        return output.getvalue()


def validate_zip(path, names):
    with ZipFile(path) as archive:
        if archive.namelist() != names or archive.testzip() is not None:
            raise ValueError("ZIP не прошёл проверку состава или целостности.")
        for name in names:
            data = archive.read(name)
            with Image.open(BytesIO(data)) as card:
                if card.format != "JPEG" or card.size != SIZE:
                    raise ValueError(f"{name}: внутри ZIP нет JPEG 1500×2000.")
                card.load()


def package(article, slides, dest, replace=False):
    if not re.fullmatch(r"[\w-]{1,80}", article):
        raise ValueError("Артикул должен состоять из букв, цифр, дефиса или подчёркивания.")
    if not slides or min(slides) < 1:
        raise ValueError("Нужен хотя бы один слайд с положительным номером.")
    target = dest / f"{article}_карточки.zip"
    if target.exists() and not replace:
        raise ValueError(f"{target}: архив уже есть. Для намеренной замены используй --replace.")
    names, seen = [], set()
    tmp = None
    try:
        # Use the same filesystem for atomic publication. Remove the temp file on error.
        with NamedTemporaryFile(dir=dest, prefix=".cards-", suffix=".tmp", delete=False) as handle:
            tmp = Path(handle.name)
            with ZipFile(handle, "w", compression=ZIP_STORED) as archive:
                for number, path in sorted(slides.items()):
                    data = encode_card(path)
                    digest = sha256(data).digest()
                    if digest in seen:
                        raise ValueError(f"Слайд {number}: точный дубль изображения.")
                    seen.add(digest)
                    name = f"{article}_WB{number if number > 1 else ''}.jpg"
                    archive.writestr(name, data)
                    names.append(name)
        validate_zip(tmp, names)
        if target.exists() and not replace:
            raise ValueError(f"{target}: архив уже есть.")
        tmp.replace(target)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--article", required=True)
    parser.add_argument("--dest", type=Path, default=Path.cwd(), help="Существующий каталог выдачи.")
    parser.add_argument("--slide", required=True, action="append", nargs=2, metavar=("N", "FILE"))
    parser.add_argument("--replace", action="store_true", help="Заменить существующий ZIP этого артикула.")
    args = parser.parse_args()
    try:
        slides = {}
        for label, file in args.slide:
            number = int(label)
            if number in slides:
                raise ValueError(f"Номер слайда {number} повторён.")
            slides[number] = Path(file)
        print(package(args.article, slides, args.dest, args.replace).resolve())
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
