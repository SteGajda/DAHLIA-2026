"""Generate the static bootloader splash at build time; not imported by the app."""

from __future__ import annotations

import argparse
import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def _font(size: int, *, bold: bool = False) -> ImageFont.FreeTypeFont:
    windows_font = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / (
        "segoeuib.ttf" if bold else "segoeui.ttf"
    )
    for name in (str(windows_font), "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def create_splash(icon: Path, version: str, output: Path) -> None:
    """Keep the original logo and render a versioned, fully opaque PNG."""
    image = Image.new("RGB", (520, 360), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, 519, 359), outline="#dedee7", width=2)
    with Image.open(icon) as source:
        logo = source.convert("RGBA")
    logo.thumbnail((144, 144), Image.Resampling.LANCZOS)
    image.paste(logo, ((520 - logo.width) // 2, 30), logo)
    draw.text((260, 192), "DAHLIA", font=_font(34, bold=True), fill="#102c3a", anchor="mt")
    draw.text((260, 243), f"v{version}", font=_font(16), fill="#777780", anchor="mt")
    draw.text((260, 294), "Uruchamianie aplikacji…", font=_font(17), fill="#6B5DD3", anchor="mt")
    output.parent.mkdir(parents=True, exist_ok=True)
    image.save(output, format="PNG")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--icon", type=Path, required=True)
    parser.add_argument("--version", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    create_splash(args.icon, args.version, args.output)


if __name__ == "__main__":
    main()
