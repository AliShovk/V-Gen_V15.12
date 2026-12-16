"""Encode rendered frames, mux the soundtrack, build the preview cover + hook, export previews.

Pipeline:
  1. render cover and hook source (no lossy intermediates)
  2. concatenate unencoded frames and audio, then encode H.264 + normalized AAC
  3. embed the cover and export hook.mp4, preview_loop.gif and contact_sheet.jpg

Usage:
    python tools/build.py [--frames frames] [--audio audio/mix.wav] [--out out.mp4]
                          [--episode episodes/<slug>] [--hook-seconds 2.2]
                          [--no-hook] [--no-cover]
"""
import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (ROOT, os.path.join(ROOT, "engine")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import settings as S  # noqa: E402
import preview_hook as PH  # noqa: E402
from frame_cache import frame_files  # noqa: E402


def run(cmd):
    print("+", " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True)


def encode(args, fps, n, picture, sound, n_hook, raw, wav, final, hook_mp4):
    normal = (f"loudnorm=I={S.get('audio.lufs', -14)}:TP={S.get('audio.true_peak', -1.5)}:"
              f"LRA={S.get('audio.lra', 9)}")
    cmd = ["ffmpeg", "-y", "-v", "error", "-framerate", str(fps),
           "-i", os.path.join(args.frames, "f%04d.png"), "-i", args.audio]
    def audio_to_frames(count):
        return (f"aformat=sample_rates={PH.SR}:channel_layouts=stereo,"
                f"apad,atrim=end_sample={round(count * PH.SR / fps)},asetpts=PTS-STARTPTS")

    main_audio = audio_to_frames(n)
    keyframe = []
    if n_hook:
        cmd += ["-f", "rawvideo", "-pixel_format", "rgb24", "-video_size", f"{PH.W}x{PH.H}",
                "-framerate", str(fps), "-i", raw, "-i", wav]
        filters = ("[2:v]setsar=1[hv];[0:v]setsar=1[mv];"
                   f"[3:a]{audio_to_frames(n_hook)}[ha];[1:a]{main_audio}[ma];"
                   f"[hv][ha][mv][ma]concat=n=2:v=1:a=1[v][a];[a]{normal}[audio]")
        cmd += ["-filter_complex", filters, "-map", "[v]", "-map", "[audio]"]
        keyframe = ["-force_key_frames", f"{n_hook / fps:.9f}"]
    else:
        cmd += ["-map", "0:v:0", "-map", "1:a:0", "-af", f"{main_audio},{normal}"]
    cmd += picture + sound + keyframe + ["-r", str(fps), "-t", f"{(n + n_hook) / fps:.9f}", final]
    if n_hook:
        cmd += ["-map", "2:v:0", "-map", "3:a:0", *picture, *sound,
                "-t", f"{n_hook / fps:.9f}", hook_mp4]
    run(cmd)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames", default=S.get("paths.frames_dir", "frames"))
    ap.add_argument("--audio", default=S.get("paths.audio", "audio/mix.wav"))
    ap.add_argument("--out", default=S.get("paths.out", "out.mp4"))
    ap.add_argument("--episode", default=None,
                    help="episodes/<slug> — preview.json lives there (auto-detected if omitted)")
    ap.add_argument("--hook-seconds", type=float, default=None)
    ap.add_argument("--no-hook", action="store_true", help="cover only, no animated intro")
    ap.add_argument("--no-cover", action="store_true", help="skip cover image")
    args = ap.parse_args()

    fps = int(S.get("video.fps", 30))
    picture = ["-c:v", "libx264", "-preset", S.get("video.preset", "medium"), "-crf",
               str(S.get("video.crf", 18)), "-pix_fmt", "yuv420p"]
    sound = ["-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart"]
    out_dir = os.path.dirname(args.out) or "."

    if not os.path.isdir(args.frames):
        sys.exit(f"frames dir not found: {args.frames}")
    frames = frame_files(args.frames)
    n = len(frames)
    if n == 0:
        sys.exit(f"no frames in {args.frames} — run the episode with --render first")
    if set(frames) != set(range(n)):
        sys.exit(f"non-contiguous frame numbers in {args.frames}")
    dur = round(n / fps, 3)
    print(f"frames: {n} -> {dur}s")

    pv = S.get("preview", {}) or {}
    want_cover = not args.no_cover and pv.get("enabled", True)
    want_hook = (not args.no_hook) and pv.get("enabled", True) and pv.get("hook", True)
    episode_dir = args.episode or PH.guess_episode_dir()
    os.makedirs(out_dir, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="_build_", dir=out_dir) as tmp:
        raw, wav, final, poster, hook_mp4 = (
            os.path.join(tmp, name) for name in ("hook.rgb", "hook.wav", "final.mp4", "poster.mp4", "hook.mp4"))
        cover_jpg, n_hook = None, 0
        if want_cover or want_hook:
            try:
                base, spec = PH.prepare_preview(args.frames, episode_dir, fps=fps, hook_seconds=args.hook_seconds)
                if want_cover:
                    _, cover_jpg = PH.save_cover(PH.compose_cover(base, spec), out_dir)
                    print(f"cover: {cover_jpg}  (frame t={spec['t']}s)")
                if want_hook:
                    n_hook = PH.write_hook_source(base, spec, raw, wav)
                    print(f"hook: {n_hook / fps:.2f}s, {n_hook} frames")
            except Exception as e:  # preview must never break the render
                print(f"preview: skipped ({type(e).__name__}: {e})")
        encode(args, fps, n, picture, sound, n_hook, raw, wav, final, hook_mp4)
        hook_path = Path(out_dir) / "hook.mp4"
        if n_hook:
            os.replace(hook_mp4, hook_path)
        if cover_jpg and pv.get("embed_cover", True) and PH.attach_cover(final, cover_jpg, poster):
            os.replace(poster, args.out)
            print(f"poster: embedded {os.path.basename(cover_jpg)} into {args.out}")
        else:
            os.replace(final, args.out)
        if not n_hook and Path(args.out) != hook_path:
            hook_path.unlink(missing_ok=True)

    # ---- chat previews
    gif = os.path.join(out_dir, "preview_loop.gif")
    run(["ffmpeg", "-y", "-v", "error", "-i", args.out, "-t", "5", "-vf",
         "fps=12,scale=300:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=96[p];"
         "[b][p]paletteuse=dither=bayer", gif])

    n_tot = n + n_hook
    if n_hook:
        picks = [int(n_hook * 0.55)] + [int(n_hook + (n - 1) * k / 7) for k in range(1, 8)]
    else:
        picks = [int((n_tot - 1) * k / 7) for k in range(8)]
    picks = sorted({max(0, min(n_tot - 1, i)) for i in picks})
    sel = "+".join(f"eq(n\\,{i})" for i in picks)
    sheet = os.path.join(out_dir, "contact_sheet.jpg")
    run(["ffmpeg", "-y", "-v", "error", "-i", args.out, "-vf",
         f"select='{sel}',scale=270:-1,tile=4x2:padding=6:color=0x1a1a1c",
         "-frames:v", "1", "-update", "1", sheet])

    subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                    "format=duration,size:stream=width,height,nb_frames",
                    "-of", "default=nw=1", args.out])


if __name__ == "__main__":
    main()
