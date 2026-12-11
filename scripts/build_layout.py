"""Render a deterministic 1500×2000 composition draft as SVG and PNG."""
import argparse
from base64 import b64encode
from io import BytesIO
import json
from pathlib import Path
import xml.etree.ElementTree as ET

from PIL import Image, ImageDraw, ImageFont, ImageOps

SIZE = (1500, 2000)
BG, INK = "#f4f4f4", "#262626"


def integers(value, length):
    return isinstance(value, list) and len(value) == length and all(type(n) is int for n in value)


def checked_box(value):
    if not integers(value, 4):
        raise ValueError("box должен содержать четыре целых числа [x, y, ширина, высота].")
    x, y, w, h = value
    if min(x, y) < 0 or min(w, h) <= 0 or x + w > SIZE[0] or y + h > SIZE[1]:
        raise ValueError(f"Блок {value} выходит за границы холста.")
    return value


def wrap(text, font, max_width):
    lines = []
    for paragraph in text.split("\n"):
        line = ""
        for word in paragraph.split():
            if font.getlength(word) > max_width:
                raise ValueError(f"Слово {word!r} не помещается. Измени ширину или размер текста.")
            candidate = f"{line} {word}" if line else word
            if line and font.getlength(candidate) > max_width:
                lines.append(line)
                line = word
            else:
                line = candidate
        lines.append(line)
    return lines


def photo_block(item, root, size):
    name = item.get("file")
    if not isinstance(name, str) or not name.strip():
        raise ValueError("Для photo укажи путь к оригиналу в поле file.")
    path = (root / name).resolve()
    with Image.open(path) as source:
        photo = ImageOps.exif_transpose(source)
        crop = item.get("crop")
        if crop is not None:
            if not integers(crop, 4):
                raise ValueError("crop: четыре целых [слева, сверху, справа, снизу] в пикселях.")
            l, t, r, b = crop
            if not (0 <= l < r <= photo.width and 0 <= t < b <= photo.height):
                raise ValueError("crop выходит за границы исходного фото.")
            photo = photo.crop(crop)
        photo = ImageOps.contain(photo.convert("RGBA"), size, Image.Resampling.LANCZOS)
    return path, photo


def render(spec_path, prefix, regular="DejaVuSans.ttf", bold="DejaVuSans-Bold.ttf"):
    spec = json.loads(spec_path.read_text(encoding="utf-8-sig"))
    if not isinstance(spec, dict):
        raise ValueError("Макет должен быть JSON-объектом.")
    items = spec.get("elements")
    if not isinstance(items, list) or not items or not all(isinstance(item, dict) for item in items):
        raise ValueError("Укажи непустой список elements с объектами photo и text.")
    if not any(item.get("type") == "photo" for item in items):
        raise ValueError("Макету нужно хотя бы одно оригинальное фото.")

    svg_path = prefix.with_suffix(".svg")
    png_path = prefix.with_suffix(".png")
    protected = {spec_path.resolve()}
    canvas = Image.new("RGB", SIZE, BG)
    draw = ImageDraw.Draw(canvas)
    svg = ET.Element("svg", xmlns="http://www.w3.org/2000/svg", viewBox="0 0 1500 2000",
                     width=str(SIZE[0]), height=str(SIZE[1]))
    ET.SubElement(svg, "rect", x="0", y="0", width="1500", height="2000", fill=BG)
    for index, item in enumerate(items, 1):
        try:
            x, y, w, h = checked_box(item.get("box"))
            kind = item.get("type")
            if kind == "photo":
                path, photo = photo_block(item, spec_path.parent, (w, h))
                protected.add(path)
                px, py = x + (w - photo.width) // 2, y + (h - photo.height) // 2
                canvas.paste(photo, (px, py), photo)
                data = BytesIO()
                photo.save(data, "PNG")
                ET.SubElement(svg, "image", x=str(px), y=str(py), width=str(photo.width),
                              height=str(photo.height), href="data:image/png;base64," +
                              b64encode(data.getvalue()).decode("ascii"))
            elif kind == "text":
                text = item.get("text")
                size = item.get("size", 60)
                weight = item.get("bold", False)
                align = item.get("align", "left")
                if not isinstance(text, str) or not text.strip():
                    raise ValueError("Для text нужна непустая строка.")
                if type(size) is not int or not 1 <= size <= 500 or type(weight) is not bool:
                    raise ValueError("Поле size: целое от 1 до 500, bold: true или false.")
                if align not in ("left", "center", "right"):
                    raise ValueError("Поле align: left, center или right.")
                font = ImageFont.truetype(bold if weight else regular, size)
                family, style = font.getname()
                ascent, descent = font.getmetrics()
                step = ascent + descent
                lines = wrap(text, font, w)
                if len(lines) * step > h:
                    raise ValueError("Текст не помещается по высоте. Увеличь блок или сократи текст.")
                anchor = {"left": "l", "center": "m", "right": "r"}[align]
                tx = {"left": x, "center": x + w / 2, "right": x + w}[align]
                for n, line in enumerate(lines):
                    baseline = y + ascent + n * step
                    bounds = draw.textbbox((tx, baseline), line, font=font, anchor=anchor + "s")
                    if bounds[0] < x - 1 or bounds[2] > x + w + 1 or bounds[1] < y or bounds[3] > y + h:
                        raise ValueError("Строка не помещается в блок.")
                    draw.text((tx, baseline), line, font=font, anchor=anchor + "s", fill=INK)
                    ET.SubElement(svg, "text", x=str(tx), y=str(baseline), fill=INK, attrib={
                        "font-family": family, "font-size": str(size),
                        "font-weight": "bold" if weight else "normal",
                        "font-style": "italic" if "italic" in style.lower() else "normal",
                        "text-anchor": {"left": "start", "center": "middle", "right": "end"}[align],
                    }).text = line
            else:
                raise ValueError("Поддерживаются только photo и text.")
        except (OSError, ValueError) as error:
            raise ValueError(f"Блок {index}: {error}") from error

    if {svg_path.resolve(), png_path.resolve()} & protected:
        raise ValueError("Макет не должен перезаписывать входные файлы.")
    prefix.parent.mkdir(parents=True, exist_ok=True)
    ET.ElementTree(svg).write(svg_path, encoding="utf-8", xml_declaration=True)
    canvas.save(png_path, "PNG")
    return svg_path, png_path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path, help="JSON с координатами, текстом и исходными фото.")
    parser.add_argument("--out", required=True, type=Path, help="Путь черновика без расширения.")
    parser.add_argument("--font", default="DejaVuSans.ttf")
    parser.add_argument("--bold-font", default="DejaVuSans-Bold.ttf")
    args = parser.parse_args()
    try:
        for output in render(args.spec, args.out, args.font, args.bold_font):
            print(output)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
