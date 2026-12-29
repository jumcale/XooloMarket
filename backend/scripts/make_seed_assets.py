"""Generate the placeholder seed photos in backend/seed_assets/ (PLAN A14).

Run once from backend/: `python scripts/make_seed_assets.py`. The output is committed, so the seed
itself doesn't depend on fonts or randomness. Images are drawn from scratch: no third-party content.
"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent.parent / "seed_assets"

# Brand-adjacent backgrounds (emerald / stone / sand) so cards look intentional, not broken.
PALETTE = [("#065f46", "#ecfdf5"), ("#44403c", "#fafaf9"), ("#92400e", "#fffbeb")]
SPECIES = {
    "camel": ("Camel", "Geel"),
    "cattle": ("Cattle", "Lo'"),
    "sheep": ("Sheep", "Ido"),
    "goat": ("Goat", "Ri"),
}


def draw(species: str, variant: int) -> Image.Image:
    bg, fg = PALETTE[variant % len(PALETTE)]
    img = Image.new("RGB", (1200, 900), bg)
    d = ImageDraw.Draw(img)
    big = ImageFont.load_default(size=140)
    small = ImageFont.load_default(size=56)
    en, so = SPECIES[species]
    d.rounded_rectangle((80, 80, 1120, 820), radius=48, outline=fg, width=6)
    d.text((600, 380), so, font=big, fill=fg, anchor="mm")
    d.text((600, 540), en, font=small, fill=fg, anchor="mm")
    d.text((600, 760), "Sample photo · Sawir tusaale", font=small, fill=fg, anchor="mm")
    return img


def main() -> None:
    OUT.mkdir(exist_ok=True)
    for species in SPECIES:
        for variant in range(3):
            path = OUT / f"{species}-{variant + 1}.webp"
            draw(species, variant).save(path, "WEBP", quality=80, method=6)
            print(path.name)  # noqa: T201


if __name__ == "__main__":
    main()
