#!/usr/bin/env python3
import os, subprocess, sys, shlex

MEDIA_DIR = sys.argv[1] if len(sys.argv) > 1 else "media"

GIF_CMD = (
    "ffmpeg -y -i {src} "
    "-vf \"scale='min(1280,iw)':'min(720,ih)':force_original_aspect_ratio=decrease,fps=24\" "
    "-c:v libx264 -pix_fmt yuv420p -profile:v baseline -level 3.0 "
    "-x264-params keyint=48:min-keyint=48:no-scenecut=1:bframes=0 "
    "-movflags +faststart -preset veryfast -crf 28 -an {dst}"
)

VID_CMD = (
    "ffmpeg -y -i {src} "
    "-vf \"scale='min(1280,iw)':'min(720,ih)':force_original_aspect_ratio=decrease,fps=24\" "
    "-c:v libx264 -pix_fmt yuv420p -profile:v baseline -level 3.0 "
    "-x264-params keyint=48:min-keyint=48:no-scenecut=1:bframes=0 "
    "-movflags +faststart -preset veryfast -crf 28 "
    "-c:a aac -b:a 96k -ac 2 {dst}"
)

def run(cmd):
    print(">>", cmd)
    return subprocess.call(shlex.split(cmd))

def main():
    for root, _, files in os.walk(MEDIA_DIR):
        for f in files:
            src = os.path.join(root, f)
            base, ext = os.path.splitext(src)
            ext = ext.lower()

            # GIF animado -> MP4 leve
            if ext == ".gif":
                dst = base + ".mp4"
                if os.path.isfile(dst):  # já convertido
                    continue
                run(GIF_CMD.format(src=src, dst=dst))
                continue

            # Vídeo -> MP4 leve (pula se já é um _720p.mp4)
            if ext in (".mp4", ".webm", ".mov", ".mkv", ".avi", ".m4v", ".mts", ".m2ts", ".ts"):
                # só reconverte se não tiver "720p" no nome
                if "720p" in f.lower():
                    continue
                dst = base + "_720p.mp4"
                if os.path.isfile(dst):
                    continue
                run(VID_CMD.format(src=src, dst=dst))

if __name__ == "__main__":
    main()
