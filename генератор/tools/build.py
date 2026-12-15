"""Encode rendered frames, mux the soundtrack, build the preview cover + hook, export previews.

Pipeline:
  1. frames + mix.wav            -> _build_raw.mp4  (H.264 + AAC)
  2. preview_hook.generate()     -> preview_cover.png/.jpg + hook.mp4
                                    (animated 2.2 s intro with synthesised SFX)
  3. hook + raw                  -> loudnorm I=-14 LUFS -> out.mp4
  4. cover                       -> embedded mp4 poster (attached_pic)
  5. previews                    -> preview_loop.gif + contact_sheet.jpg

Usage:
    python tools/build.py [--frames frames] [--audio audio/mix.wav] [--out out.mp4]
                          [--episode episodes/<slug>] [--hook-seconds 2.2]
                          [--no-hook] [--no-cover]
"""
import argparse
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (ROOT, os.path.join(ROOT, "engine")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import settings as S  # noqa: E402
import preview_hook as PH  # noqa: E402


def run(cmd):
    print("+", " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True)


def _video_frames(path):
    """Frame count of the built file (concat can drop one frame at the seam)."""
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames",
                          "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0", path],
                         capture_output=True, text=True).stdout.strip()
    try:
        return int(out.split(",")[0])
    except ValueError:
        return 0


def rm(path):
    try:
        os.remove(path)
    except OSError:
        pass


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
    crf = str(S.get("video.crf", 18))
    preset = S.get("video.preset", "medium")
    lufs = float(S.get("audio.lufs", -14.0))
    tp = float(S.get("audio.true_peak", -1.5))
    lra = float(S.get("audio.lra", 9))
    out_dir = os.path.dirname(args.out) or "."

    if not os.path.isdir(args.frames):
        sys.exit(f"frames dir not found: {args.frames}")
    n = len([f for f in os.listdir(args.frames) if f.startswith("f")])
    if n == 0:
        sys.exit(f"no frames in {args.frames} — run the episode with --render first")
    dur = round(n / fps, 3)
    print(f"frames: {n} -> {dur}s")

    raw = os.path.join(out_dir, "_build_raw.mp4")
    run(["ffmpeg", "-y", "-v", "error", "-framerate", str(fps),
         "-i", os.path.join(args.frames, "f%04d.png"), "-i", args.audio,
         "-c:v", "libx264", "-preset", preset, "-crf", crf, "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", raw])

    # ---- preview: cover + animated hook
    pv = S.get("preview", {}) or {}
    want_cover = not args.no_cover and pv.get("enabled", True)
    want_hook = (not args.no_hook) and pv.get("enabled", True) and pv.get("hook", True)
    episode_dir = args.episode or PH.guess_episode_dir()
    cover_jpg = hook_mp4 = None
    hook_dur = 0.0
    try:
        res = PH.generate(args.frames, episode_dir, out_dir=out_dir, want_cover=want_cover,
                          want_hook=want_hook, hook_seconds=args.hook_seconds)
        cover_jpg = res.get("cover_jpg")
        hook_mp4 = res.get("hook")
        hook_dur = float(res.get("hook_seconds") or 0.0) if hook_mp4 else 0.0
        if res.get("cover_jpg"):
            print(f"cover: {res['cover_jpg']}  (frame t={res['t']}s, episode="
                  f"{os.path.basename(episode_dir) if episode_dir else 'auto'})")
        if hook_mp4:
            print(f"hook:  {hook_mp4}  ({hook_dur:.2f}s, {int(round(hook_dur * fps))} frames)")
    except Exception as e:  # preview must never break the render
        print(f"preview: skipped ({type(e).__name__}: {e})")

    # ---- hook + episode -> loudnorm -> out.mp4
    joined = raw
    if hook_mp4 and os.path.isfile(hook_mp4):
        joined = os.path.join(out_dir, "_build_join.mp4")
        PH.prepend_hook(hook_mp4, raw, joined, fps=fps)
        print(f"joined: {hook_dur:.2f}s hook + {dur:.2f}s episode")
    total = round(dur + hook_dur, 3)
    final = os.path.join(out_dir, "_build_final.mp4")
    run(["ffmpeg", "-y", "-v", "error", "-i", joined, "-c:v", "copy",
         "-af", f"loudnorm=I={lufs}:TP={tp}:LRA={lra}", "-c:a", "aac", "-b:a", "192k",
         "-t", str(total), "-movflags", "+faststart", final])

    # ---- embed the cover as the mp4 poster (Explorer / players show it as the preview)
    poster = os.path.join(out_dir, "_build_poster.mp4")
    if cover_jpg and os.path.isfile(cover_jpg) and PH.attach_cover(final, cover_jpg, poster):
        os.replace(poster, args.out)
        print(f"poster: embedded {os.path.basename(cover_jpg)} into {args.out}")
    else:
        os.replace(final, args.out)

    # ---- chat previews
    gif = os.path.join(out_dir, "preview_loop.gif")
    run(["ffmpeg", "-y", "-v", "error", "-i", args.out, "-t", "5", "-vf",
         "fps=12,scale=300:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=96[p];"
         "[b][p]paletteuse=dither=bayer", gif])

    n_hook = int(round(hook_dur * fps))
    n_tot = _video_frames(args.out) or (n + n_hook)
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

    for tmp in (raw, os.path.join(out_dir, "_build_join.mp4"), final, poster):
        if tmp not in (args.out,):
            rm(tmp)
    subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                    "format=duration,size:stream=width,height,nb_frames",
                    "-of", "default=nw=1", args.out])


if __name__ == "__main__":
    main()
