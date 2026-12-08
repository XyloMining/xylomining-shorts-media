"""Show a QR code + short link on the right-hand panel of a built long-form video from a given time to the end
(no extra cut, so viewers see it while the last scene is still playing). Re-runnable: works from endcard/base.mp4 (the untouched render).

    python -m longform.add_qr_overlay longform/out/<slug>/video.mp4 longform/shots/<qr>.png bit.ly/xylomonth START_SECONDS
"""
import pathlib, shutil, subprocess, sys
from PIL import Image, ImageDraw
from yt_auto import config
from yt_auto.fonts import fit, font
from yt_auto.render import hex_rgb

W, H = 1920, 1080


def panel(cfg, qr_path, short, out_png):
    accent, ff = hex_rgb(cfg["video"]["accent"]), cfg["video"].get("font_path", "")
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    X0, X1, Y0, Y1 = 980, 1830, 170, 840
    d.rounded_rectangle([X0, Y0, X1, Y1], 36, fill=(8, 10, 22, 255), outline=accent + (255,), width=5)
    cx = (X0 + X1) // 2
    d.text((cx, Y0 + 62), "Full write-up and my links", font=fit("Full write-up and my links", 780, 60, 46, 30, ff, max_lines=1)[0], fill=(255, 255, 255, 255), anchor="mm")
    s = 410
    qr = Image.open(qr_path).convert("RGB").resize((s, s), Image.LANCZOS)
    qx, qy = cx - s // 2, Y0 + 120
    d.rounded_rectangle([qx - 14, qy - 14, qx + s + 14, qy + s + 14], 22, fill=(255, 255, 255, 255))
    img.paste(qr, (qx, qy))
    d.text((cx, qy + s + 60), short, font=fit(short, 780, 90, 70, 40, ff, max_lines=1)[0], fill=accent + (255,), anchor="mm")
    img.save(out_png)


def main(video, qr, short, start):
    cfg = config.load()
    video = pathlib.Path(video)
    work = video.parent / "endcard"
    base = work / "base.mp4"
    if not base.exists():
        work.mkdir(exist_ok=True)
        shutil.copy(video, base)
    png = work / "qr_panel.png"
    panel(cfg, qr, short, png)
    tmp = work / "overlay.mp4"
    flt = f"[0:v][1:v]overlay=0:0:enable='gte(t,{start})'[v]"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(base), "-i", str(png), "-filter_complex", flt, "-map", "[v]", "-map", "0:a",
                    "-c:v", "libx264", "-preset", "medium", "-crf", "25", "-pix_fmt", "yuv420p", "-r", "30", "-c:a", "copy", "-movflags", "+faststart", str(tmp)], check=True)
    shutil.move(tmp, video)
    print(video, "ok")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4]))
