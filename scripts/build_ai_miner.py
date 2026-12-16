"""One-off Short: Xylo's own screen recording of creating a GoMining AI miner, narrated and captioned.
Run from the repo root: python scripts/build_ai_miner.py RECORDING.mp4"""
import math
import pathlib
import subprocess
import sys

from PIL import ImageDraw

from yt_auto import config
from yt_auto.render import draw_caption, draw_dots, ease, hex_rgb, make_bg, word_groups
from yt_auto.fonts import font
from yt_auto.tts import synthesize

SRC = sys.argv[1]
OUT = pathlib.Path("ai_miner/2026-12-16_aiminer")
OUT.mkdir(parents=True, exist_ok=True)

SCENES = [
    "I just made my first AI miner on GoMining. Here is exactly what I did.",
    "I picked the smallest size, one teraflop, as a small test. Then I paid from my USDC balance.",
    "Confirm, and it shows up next to my Bitcoin miner, which is about one hundred and twenty terahash.",
    "Then you pick a deal. I chose the thirty day NEAR AI deal, paid in USDC. The longer deals show a slightly lower daily payout.",
    "The app says my first payout arrives tomorrow. Those figures are the app's, not a promise, so I will show my real payouts. Would you try one?",
]
# boundaries in the source recording (seconds) that each scene covers
B = [0.0, 4.0, 12.0, 21.0, 31.0, 38.2]

cfg = config.load()
cfg["tts"]["clause_sync"] = True
v = cfg["video"]
W, H, FPS = v["width"], v["height"], 15
accent = hex_rgb(v["accent"])
ff = v.get("font_path", "")

wav, timing, used = synthesize(cfg, SCENES, OUT / "audio")
total = timing[-1]["end"] + v["tail_seconds"]
print("narration", used, round(total, 1), "s")

# phone clip: each scene gets its slice of the recording, speed-matched to the narration
PW = 700
parts = []
for i, tm in enumerate(timing):
    dur = (timing[i + 1]["start"] if i + 1 < len(timing) else total) - tm["start"]
    src = B[i + 1] - B[i]
    f = OUT / f"p{i}.mp4"
    sp = max(0.6, min(1.8, src / dur))  # playback speed; holds the last frame if the clip is shorter
    vf = f"trim={B[i]}:{B[i+1]},setpts=(PTS-STARTPTS)/{sp:.4f},scale={PW}:-2,fps=30,tpad=stop_mode=clone:stop_duration=5,trim=0:{dur:.3f}"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", SRC, "-vf", vf, "-an", "-c:v", "libx264", "-crf", "18",
                    "-pix_fmt", "yuv420p", str(f)], check=True)
    parts.append(f)
(OUT / "list.txt").write_text("".join(f"file '{p.resolve().as_posix()}'\n" for p in parts))
phone = OUT / "phone.mp4"
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(OUT / "list.txt"), "-c", "copy", str(phone)], check=True)

groups = [word_groups(s, tm["speech"], clauses=tm.get("clauses")) for s, tm in zip(SCENES, timing)]
bg = make_bg(W, H)
tag = font(40, ff)
big = font(170, ff)
sub = font(54, ff)
out = OUT / "video.mp4"
# title plate on its own transparent clip so it sits ABOVE the phone recording
from PIL import Image
ov = OUT / "title.mov"
op = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W}x{H}", "-r", "30", "-i", "-",
                       "-c:v", "qtrle", "-pix_fmt", "argb", str(ov)], stdin=subprocess.PIPE)
for n in range(int(2.4 * 30)):
    t = n / 30
    fade = 1.0 if t < 2.0 else max(0.0, (2.4 - t) / 0.4)
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dd = ImageDraw.Draw(lay)
    dd.rounded_rectangle([90, 520, W - 90, 980], 48, fill=(8, 8, 20, int(235 * fade)))
    dd.text((W // 2, 640), "MY FIRST", font=big, fill=(255, 255, 255, int(255 * fade)), anchor="mm")
    dd.text((W // 2, 790), "AI MINER", font=big, fill=accent + (int(255 * fade),), anchor="mm")
    dd.text((W // 2, 920), "GOMINING, STEP BY STEP", font=sub, fill=(255, 255, 255, int(230 * fade)), anchor="mm")
    op.stdin.write(lay.tobytes())
op.stdin.close(); op.wait()
PX, PY = (W - PW) // 2, 150
cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
       "-i", str(phone), "-i", str(wav), "-i", str(ov),
       "-filter_complex", f"[0:v][1:v]overlay={PX}:{PY}:shortest=1[a];[a][3:v]overlay=0:0:eof_action=pass[v]", "-map", "[v]", "-map", "2:a",
       "-t", f"{total:.2f}", "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p", "-r", "30",
       "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(out)]
proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
for n in range(int(total * FPS)):
    t = n / FPS
    idx = next((i for i, tm in enumerate(timing) if t < tm["end"]), len(timing) - 1)
    lt = t - timing[idx]["start"]
    img = bg.copy()
    d = ImageDraw.Draw(img, "RGBA")
    draw_dots(d, W, H, t)
    d.rectangle([0, 0, int(W * t / total), 12], fill=accent + (255,))
    d.text((60, 50), v.get("brand_tag", cfg["brand"]).upper(), font=tag, fill=accent + (255,))
    d.text((W - 60, 50), "MY OWN AI MINER", font=tag, fill=(255, 255, 255, 230), anchor="ra")
    draw_caption(d, W, 1740, groups[idx], lt, accent, ff)
    proc.stdin.write(img.convert("RGB").tobytes())
proc.stdin.close()
err = proc.stderr.read().decode()
if proc.wait() != 0:
    raise SystemExit("ffmpeg failed: " + err[-500:])
print("done", out)
