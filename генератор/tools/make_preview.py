"""Build only the preview for a video: cover image + animated preview-hook.

Three ways to use it:

  # 1. from rendered frames (episode already rendered: frames/f0000.png...)
  python tools/make_preview.py --episode episodes/ant_scale_02

  # 2. grab the hero frame from an existing mp4 (no frames needed)
  python tools/make_preview.py --episode episodes/ant_scale_02 --video out.mp4

  # 3. same, and prepend the hook to the video (+ embed the cover as poster)
  python tools/make_preview.py --episode episodes/ant_scale_02 --video out.mp4 --apply

Outputs in --out-dir (default: current dir):
  preview_cover.png / preview_cover.jpg   1080x1920 cover (thumbnail for Shorts/Reels)
  hook.mp4                                 2.2 s animated hook with synthesised SFX
  <video>_preview.mp4                      with --apply: hook + episode + poster

Copy (title / badge / ring) comes from episodes/<slug>/preview.json; see docs/HOWTO.md.
"""
import argparse
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (ROOT, os.path.join(ROOT, "engine")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import settings as S  # noqa: E402
from product import resources  # noqa: E402
import preview_hook as PH  # noqa: E402


def main():
    resources.bundled_path()
    ap = argparse.ArgumentParser()
    ap.add_argument("--episode", default=None, help="episodes/<slug> (with preview.json)")
    ap.add_argument("--frames", default=S.get("paths.frames_dir", "frames"),
                    help="rendered frames dir (ignored with --video)")
    ap.add_argument("--video", default=None, help="existing mp4 to take the hero frame from")
    ap.add_argument("--t", type=float, default=None, help="timestamp of the hero frame, sec")
    ap.add_argument("--hook-seconds", type=float, default=None)
    ap.add_argument("--out-dir", default=".")
    ap.add_argument("--no-hook", action="store_true")
    ap.add_argument("--no-cover", action="store_true")
    ap.add_argument("--apply", action="store_true",
                    help="prepend the hook to the video and embed the cover as poster")
    ap.add_argument("--out-video", default=None, help="with --apply (default: <video>_preview.mp4)")
    args = ap.parse_args()

    res = PH.generate(args.frames, args.episode, out_dir=args.out_dir, video=args.video, t=args.t,
                      want_cover=not args.no_cover, want_hook=not args.no_hook,
                      hook_seconds=args.hook_seconds)
    print(f"hero frame: t={res['t']}s  title={res['spec'].get('title')}  badge={res['spec'].get('badge')}")
    if res.get("cover_jpg"):
        print("cover:", res["cover_png"], "+", res["cover_jpg"])
    if res.get("hook"):
        print(f"hook:  {res['hook']}  ({res['hook_seconds']:.2f}s)")

    if args.apply:
        if not res.get("hook"):
            sys.exit("--apply needs the hook (drop --no-hook)")
        src = args.video or S.get("paths.out", "out.mp4")
        stem, ext = os.path.splitext(src)
        dst = args.out_video or f"{stem}_preview{ext}"
        PH.prepend_hook(res["hook"], src, dst)
        if res.get("cover_jpg"):
            tmp = dst + ".tmp.mp4"
            if PH.attach_cover(dst, res["cover_jpg"], tmp):
                os.replace(tmp, dst)
        print("video:", dst)


if __name__ == "__main__":
    main()
