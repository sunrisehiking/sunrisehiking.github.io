#!/usr/bin/env python3
"""Draws the two logo pictures from web/wordmark-*.html in the colours of first
light (yellow sky down to a red horizon). Run on the Mac after changing either."""
import os, subprocess, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
LIGHT = [(0, (255, 226, 92)), (.3, (255, 184, 46)), (.58, (255, 122, 20)), (.82, (236, 58, 20)), (1, (206, 24, 24))]


def shade(t):
    for (a, x), (b, y) in zip(LIGHT, LIGHT[1:]):
        if t <= b:
            k = (t - a) / (b - a)
            return [p + (q - p) * k for p, q in zip(x, y)]
    return LIGHT[-1][1]


for kind, W, H in (("stacked", 2000, 1100), ("line", 2600, 500)):
    tmp = tempfile.mkdtemp(); png = tmp + "/a.png"
    subprocess.run([CHROME, "--headless=new", "--user-data-dir=" + tmp + "/p", "--hide-scrollbars", "--default-background-color=00000000",
                    "--virtual-time-budget=9000", f"--window-size={W},{H}", "--screenshot=" + png, f"file://{ROOT}/web/wordmark-{kind}.html"],
                   capture_output=True, check=True)
    px = bytearray(subprocess.run(["ffmpeg", "-v", "error", "-i", png, "-f", "rawvideo", "-pix_fmt", "rgba", "-"], capture_output=True, check=True).stdout)
    row = W * 4
    lit = [max(px[y * row:(y + 1) * row][c::4][x] for c in (0,) for x in range(0, W, 3)) > 128 for y in range(H)]
    y = 0
    while y < H:                      # each line of letters gets the whole gradient
        if not lit[y]:
            y += 1; continue
        end = y
        while end < H and lit[end]:
            end += 1
        for r in range(y - 2, end + 2):
            col = shade(min(1, max(0, (r - y) / max(1, end - y - 1))))
            for i in range(r * row, (r + 1) * row, 4):
                m = max(px[i], px[i + 1], px[i + 2])
                if m:                 # m = how much of the pixel is letter, not black edge
                    px[i], px[i + 1], px[i + 2] = (int(c * m / 255) for c in col)
        y = end
    alpha = px[3::4]
    ys = [r for r in range(H) if max(alpha[r * W:(r + 1) * W]) > 8]
    xs = [x for x in range(W) if max(alpha[x::W]) > 8]
    x0, y0, w, h = xs[0], ys[0], xs[-1] - xs[0] + 1, ys[-1] - ys[0] + 1
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W}x{H}", "-i", "-", "-vf", f"crop={w}:{h}:{x0}:{y0}:exact=1", "-frames:v", "1", tmp + "/b.png"], input=bytes(px), check=True)
    subprocess.run(["cwebp", "-quiet", "-q", "90", "-alpha_q", "100", tmp + "/b.png", "-o", f"{ROOT}/static/sunrise-{kind}.webp"], check=True)
    print(kind, w, h, "(put these in layouts/partials/wordmark.html)")
