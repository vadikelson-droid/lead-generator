"""Generate app icon for Lead Generator"""
from PIL import Image, ImageDraw, ImageFont

def create_icon():
    sizes = [256, 128, 64, 48, 32, 16]
    images = []

    for size in sizes:
        img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)

        # Background circle
        pad = max(1, size // 16)
        draw.ellipse([pad, pad, size - pad, size - pad], fill="#0B2559", outline="#BF8A1E", width=max(1, size // 16))

        # "LG" text
        font_size = size // 3
        try:
            font = ImageFont.truetype("segoeui.ttf", font_size)
        except Exception:
            try:
                font = ImageFont.truetype("arial.ttf", font_size)
            except Exception:
                font = ImageFont.load_default()

        text = "LG"
        bbox = draw.textbbox((0, 0), text, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        x = (size - tw) // 2
        y = (size - th) // 2 - bbox[1]
        draw.text((x, y), text, fill="#BF8A1E", font=font)

        images.append(img)

    # Save .ico
    images[0].save("app.ico", format="ICO", sizes=[(s, s) for s in sizes], append_images=images[1:])
    print("[+] Created app.ico")

if __name__ == "__main__":
    create_icon()
