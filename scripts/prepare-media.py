#!/usr/bin/env python3
"""Makes web copies of what browsers can't show: videos become H.264 MP4 (at
most 1080p) with a still, HEIC photos become JPG. Runs before Hugo. Results go
to assets/generated (not in git) and are reused until the file changes."""
import hashlib, json, os, re, shutil, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC, OUT = os.path.join(ROOT, "assets/media"), os.path.join(ROOT, "assets/generated")
VIDEO, HEIC = {".mov", ".mp4", ".m4v"}, {".heic", ".heif"}


def run(cmd):
    return subprocess.run(cmd, check=True, capture_output=True, text=True, stdin=subprocess.DEVNULL).stdout


def digest(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()[:16]


def probe(path):
    d = json.loads(run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", path]))
    v = next(s for s in d["streams"] if s["codec_type"] == "video")
    tags = d["format"].get("tags", {})
    # Apple's tag is local time, like a photo's; creation_time is UTC.
    when = tags.get("com.apple.quicktime.creationdate") or tags.get("creation_time") or ""
    return v, round(float(d["format"].get("duration", 0))), when[:19]


def video(path, key):
    mp4, jpg = (os.path.join(OUT, key + e) for e in (".mp4", ".jpg"))
    v, seconds, when = probe(path)
    fit = r"scale=w='if(gte(iw,ih),-2,min(1080,trunc(iw/2)*2))':h='if(gte(iw,ih),min(1080,trunc(ih/2)*2),-2)'"
    chain = [fit, "format=yuv420p"]
    if v.get("color_transfer") in ("arib-std-b67", "smpte2084") and " zscale " in run(["ffmpeg", "-hide_banner", "-filters"]):
        chain = [fit, "zscale=t=linear:npl=100", "format=gbrpf32le", "zscale=p=bt709", "tonemap=hable:desat=0",
                 "zscale=t=bt709:m=bt709:r=tv", "format=yuv420p"]
    if not os.path.exists(mp4):
        tmp = mp4 + ".part.mp4"
        run(["ffmpeg", "-y", "-v", "error", "-i", path, "-map", "0:v:0", "-map", "0:a:0?", "-map_metadata", "-1", "-vf", ",".join(chain),
             "-c:v", "libx264", "-preset", "medium", "-crf", "23", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", tmp])
        os.replace(tmp, mp4)
    if not os.path.exists(jpg):
        run(["ffmpeg", "-y", "-v", "error", "-ss", str(min(1, seconds / 2)), "-i", mp4, "-frames:v", "1", "-q:v", "3", jpg])
    return {"type": "video", "video": f"generated/{key}.mp4", "still": f"generated/{key}.jpg", "duration": seconds, "date": when}


def heic(path, key):
    jpg = os.path.join(OUT, key + ".jpg")
    if not os.path.exists(jpg):
        if shutil.which("heif-convert"):
            run(["heif-convert", "-q", "92", path, jpg])
        else:
            run(["sips", "-s", "format", "jpeg", path, "--out", jpg])
    when = ""
    if shutil.which("exiftool"):
        when = run(["exiftool", "-s3", "-d", "%Y-%m-%dT%H:%M:%S", "-DateTimeOriginal", path]).strip()
    elif shutil.which("sips"):
        m = re.search(r"creation: (\d+):(\d+):(\d+) (\S+)", run(["sips", "-g", "creation", path]))
        when = "{}-{}-{}T{}".format(*m.groups()) if m else ""
    return {"type": "photo", "still": f"generated/{key}.jpg", "date": when}


def main():
    os.makedirs(OUT, exist_ok=True)
    index, keep = {}, {"index.json"}
    for folder, _, names in os.walk(SRC):
        for name in sorted(names):
            path, ext = os.path.join(folder, name), os.path.splitext(name)[1].lower()
            if name.startswith(".") or ext not in VIDEO | HEIC:
                continue
            rel, key = os.path.relpath(path, SRC), digest(path)
            try:
                index[rel] = (video if ext in VIDEO else heic)(path, key)
            except (subprocess.CalledProcessError, StopIteration) as e:
                # One bad file must not take the site down: it is left out.
                print(f"::warning::Skipped {rel}: {(getattr(e, 'stderr', '') or 'no video in it').strip()[-300:]}")
                continue
            keep |= {key + ".mp4", key + ".jpg"}
            print("ready:", rel, flush=True)
    for name in os.listdir(OUT):
        if name not in keep:
            os.remove(os.path.join(OUT, name))
    with open(os.path.join(OUT, "index.json"), "w") as fh:
        json.dump(index, fh, indent=1)


if __name__ == "__main__":
    sys.exit(main())
