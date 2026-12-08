"""Append an end card (QR + short link) to a built long-form video without re-rendering it.

    python -m longform.add_endcard longform/out/<slug>/video.mp4 longform/shots/<qr>.png bit.ly/xylomonth [seconds]
"""
import pathlib, shutil, subprocess, sys
from PIL import Image, ImageDraw
from yt_auto import config
from yt_auto.fonts import fit, font
from yt_auto.render import draw_dots, hex_rgb, make_bg

W, H = 1920, 1080


def card(cfg, qr_path, short, out_png):
    accent, ff = hex_rgb(cfg["video"]["accent"]), cfg["video"].get("font_path", "")
    img = make_bg(W, H)
    d = ImageDraw.Draw(img, "RGBA")
    draw_dots(d, W, H, 3.0)
    d.text((90, 52), cfg["video"].get("brand_tag", cfg["brand"]).upper(), font=font(38, ff), fill=accent + (255,))
    f, lines, size = fit("Full write-up and all my links", 840, 300, 96, 56, ff, max_lines=3)
    y = 300
    for ln in lines:
        d.text((90, y), ln, font=f, fill=(255, 255, 255, 255), anchor="lt")
        y += int(size * 1.15)
    sf = fit(short, 840, 130, 110, 60, ff, max_lines=1)[0]
    d.text((90, y + 40), short, font=sf, fill=accent + (255,), anchor="lt")
    d.text((90, y + 190), "Scan the code or type the link", font=font(40, ff), fill=(255, 255, 255, 200), anchor="lt")
    qr = Image.open(qr_path).convert("RGB")
    s = 760
    qr = qr.resize((s, s), Image.LANCZOS)
    x0, y0 = 1010 + (810 - s) // 2, (H - s) // 2
    d.rounded_rectangle([x0 - 16, y0 - 16, x0 + s + 16, y0 + s + 16], 28, fill=(255, 255, 255, 255))
    img.paste(qr, (x0, y0))
    d.text((W // 2, 1030), "Referral links, I may receive a benefit if you sign up. Costs and risks apply. My numbers, not typical. Not financial advice.",
           font=font(28, ff), fill=(255, 255, 255, 190), anchor="mm")
    img.convert("RGB").save(out_png)


def main(video, qr, short, secs=8):
    cfg = config.load()
    video = pathlib.Path(video)
    work = video.parent / "endcard"
    work.mkdir(exist_ok=True)
    png = work / "card.png"
    card(cfg, qr, short, png)
    seg = work / "card.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-framerate", "30", "-i", str(png), "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono",
                    "-t", str(secs), "-c:v", "libx264", "-preset", "medium", "-crf", "25", "-pix_fmt", "yuv420p", "-r", "30",
                    "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-ac", "1", "-shortest", str(seg)], check=True)
    base = work / "base.mp4"
    if not base.exists():
        shutil.copy(video, base)           # keep the untouched render so this can be re-run
    lst = work / "list.txt"
    lst.write_text(f"file '{base.resolve()}'\nfile '{seg.resolve()}'\n")
    tmp = work / "joined.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", "-movflags", "+faststart", str(tmp)], check=True)
    shutil.move(tmp, video)
    print(video, "ok")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]) if len(sys.argv) > 4 else 8)
