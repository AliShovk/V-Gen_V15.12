---
name: cutout-puppet-animation
description: Use when a still character must be cut up and animated.
---

# Cutout puppet rig from a single still ("разрезать на части и оживить")

Turns one transparent PNG of a character into an animated MP4 by cutting it into body parts and animating them with affine transforms in Python (no Cartoon Animator / After Effects needed). Reusable for promo mascots (KafelLab builder, etc.).

## Pipeline (each step verified before the next)
1. **Background removal** -> transparent PNG (see the `background-removal` skill).
2. **Measure the joints from the silhouette**, never from a vision guess alone: row/column alpha profiles give
the arm band, the crotch split, the boot line. Cross-check joint markers by drawing crosses, downscaling the
crop to ~500 px wide and asking vision "на месте / выше / ниже" (large crops time out; see
`image-coordinate-verification`).
3. **Segment into parts by nearest-bone (skeleton Voronoi) inside the alpha mask**, not by rectangles:
assign every opaque pixel to the nearest bone segment among {torso, upper/fore arm L+R, thigh/shin L+R}, with the
head split off by a horizontal cut at the neck. Split the body into upper (< hip) and lower (>= hip) halves first,
or the tool belt/pouches get assigned to the thighs. Cap arm pixels with a distance limit (~105 px) or the Voronoi
steals the whole chest side.
4. **Joints**: no separate cap layers. Give each rotating part a rounded stump of its own colour at the pivot (disc, clipped to the silhouette) so the two stumps of a pair cover the full disc at any bend angle; give the BODY a "socket" disc under each shoulder/hip (hidden under the limb at rest, revealed as the socket when the limb swings away). A cap PNG drawn as its own layer with the original artwork in it reads as a ghost limb stub; an inpainted disc bulges out of the silhouette. Draw order: all parts, then legs, then body, then head+face, then arms, then hands — head/face BEHIND the arms, limbs IN FRONT of the body, otherwise a raised arm hides behind the torso and the glasses slice it.
5. **Rig**: 3x3 affine matrices chained root -> torso -> limbs; render with `Image.transform(..., AFFINE)` on the
*bbox-cropped* piece (fast) and composite manually in numpy (PIL's `alpha_composite` rejects negative offsets).
6. **Movie**: pose keyframes (t, dict of angles) with smoothstep interpolation + sine idle (breathing, weight shift),
blurred/inpainted background plate, contact shadow, caption cards, slow camera push-in, fade in/out; then
`ffmpeg -framerate 30 -i frames/f%04d.png -c:v libx264 -crf 18 -pix_fmt yuv420p -movflags +faststart out.mp4`.

## Hard-won details
- **Affine sign conventions**: forward matrix M maps source->canvas; PIL AFFINE needs the inverse, and the
piece's crop offset must be added to the corners when computing the output bbox:
`x0 = floor(min(M*(corner+off)))`, then `data = (ia, ib, (ic + ia*x0 + ib*y0) - ox, ...)`. Getting this wrong renders
parts at the origin or blank.
- **Verify the rest pose numerically**: render `{}` and compare to the source cut-out masked to `alpha>10`
(transparent RGB garbage otherwise inflates the diff). Expect <5% differing pixels, zero holes where the original
was solid: `hole = (orig_alpha>200) & (render_alpha<100)` must be 0.
- **Check poses on a contact sheet** (5 poses in one wide image ~1700 px) and ask vision for holes/tears at
shoulders, elbows, hips, knees — one image, one question.
- **A horizontal neck cut leaves a visible seam** through the hood/collar (the original artwork has its own edge
there). It is ~1 px at 1024 wide and invisible after the video downscale; feather the alpha over ±2 px only if the
camera zooms in.
- **Text/labels in the last scene**: keep end cards in the free band (~top 320 px or below the feet), otherwise
they cover the character's boots — check the final frame, not the layout maths.
- Rendering budget: ~1 s per 1080x1920 frame (450 frames = 15 s @30fps ≈ 8 min) on this PC; when only the tail
changes, re-render just a frame range and re-encode the whole sequence.
- Deliver: transparent parts in `parts/` (reusable in OpenToonz/Cartoon Animator/After Effects), the MP4, and the
background-recovered scene; ask before spending on a paid TTS voice.
- **Backdrop removal for a near-white background: skip `rembg`.** u2net under-segments low-contrast cartoon art
(17% coverage vs the true 27%, it loses whole body chunks). Instead label pale pixels (`v>=198 & s<50 & y>270`)
and drop only the components that touch the canvas border AND exceed ~20k px. That kills the soft drop shadow,
including the pale gap between the legs — which a plain white threshold never removes, because the shadow ring
cuts that gap off from the border (it stays "enclosed" and survives every later pass).
- **Verify joints with metrics, not eyes.** For each pose count connected components of `alpha>100`: a detached
glove/limb/smoke puff shows up as an extra component of >50 px (should be exactly 1 for the whole body). Then
count *enclosed* holes: a tear is a small sliver (tens of px) sitting on a joint; 5-15k px "holes" at 45-80° bends
are legitimate armpit/crotch/elbow-crease gaps — do not "fix" them. Vision calls on 1500 px sheets time out; keep
thumbnails <=400x600 and expect flaky failures.
- **`cv2.GaussianBlur(ksize=(0,0))` with sigma > ~20 is pathologically slow here** (13 caps took 10 minutes).
Two `cv2.blur` passes with kernel `~0.7*radius` on a cropped window do the same job in 20 s total.
- **A 2-3 px gap is enough to detach a part.** The neck is the usual victim: any `ty` translation on the head opens
the cut, so keep head translation <=2 px (pop with the body's scale/lift instead) or extend the head's neck stump
deep into the body. Give the smoke plume a block of pixels reaching ~60 px down behind the burnt tip for the same
reason.
- **Front-facing characters cannot walk in profile.** Build the cycle as a waddle (legs alternating in the image
plane, body counter-sway, root bob); say so instead of promising a real walk.
- Root inset (moving the shoulder/hip pivot deep inside the torso) is the WRONG fix for the shoulder notch: it
makes the limb swing across the body's face and hide behind it. Pivot at the attach point + socket disc + limb in
front is what works.
- **Dance/groove cycles: plant the feet with IK, do not "hop" the root.** Give the action an optional `post(rig,u)`
hook that runs after the pose is applied, and let a 2-bone IK pin each ankle to a floor point (alternating foot lift
for the two-step). The root then drops into the beat and the knees bend by themselves — that reads as weight,
whereas raising the root just slides the feet through the floor (a small root lift is usually cancelled by the leg
FK rotation, so the character "bounces" without ever leaving the ground).
- **Check the IK bend sign against the rest pose**: solve with the target set to the limb's own rest endpoint; the
angles must come back ~0. One sign returns rest, the other returns a fully folded (broken-looking) limb — and both
reach the target exactly, so a numeric reach test alone will not catch it.
- Proportions beat expectations: a mascot with short arms physically cannot wave above its head (shoulder Y + arm
length < head top). Design gestures the drawn limb lengths allow, and say so instead of promising otherwise.
