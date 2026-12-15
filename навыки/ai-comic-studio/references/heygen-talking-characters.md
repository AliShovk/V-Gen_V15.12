# Real face animation via HeyGen (image → talking character)

Puppet animation moves heads and bodies; it cannot move lips or eyelids convincingly. HeyGen
image-to-video does exactly that from a single still: upload the frame, give it a script or your own
audio, and it returns a talking character with blinking and lip-sync. For a character who speaks on
camera this is the difference between "a still that wobbles" and "a person talking".

## Setup on Windows (no CLI installer for Windows)

The official `install.sh` only handles Linux and Darwin — on MSYS it dies with
`unsupported OS: MINGW64_NT-...`. Install the release asset by hand instead:

```bash
curl -sL -o heygen_cli.zip https://github.com/heygen-com/heygen-cli/releases/download/v0.10.0/heygen_v0.10.0_windows_amd64.zip
curl -sL -o checksums.txt https://github.com/heygen-com/heygen-cli/releases/download/v0.10.0/checksums.txt
sha256sum heygen_cli.zip   # compare with the windows_amd64 line before trusting it
python -c "import zipfile;zipfile.ZipFile('heygen_cli.zip').extractall(r'C:/Users/<user>/.hermes/bin')"
```

## Authentication: which credential you pick decides which purse pays

HeyGen has **two separate balances**: the web/subscription credits and a prepaid **API wallet**.
Pricing is per generated second (Avatar IV Photo ≈ $0.05/s), the API wallet tops up from $5, and an
API key can only draw on the wallet.

| Command | Bills | Works when |
|---|---|---|
| `heygen auth login --api-key` | API wallet | wallet has funds |
| `heygen auth login --oauth` | subscription credits | a plan with credits (including promo "avatar_iv_free_credit") |
| `heygen auth login --device` | subscription credits | only with a real TTY |

Two traps:

- **Never set `HEYGEN_API_KEY` in the environment when you want subscription credits.** The env var
  always overrides the stored OAuth session, silently switching the whole run to the empty API wallet
  (symptom: every call, even TTS, returns `insufficient_credit`). `heygen auth status` should say
  `type: oauth`, `billing_type: subscription`.
- **`--device` is refused without a TTY** ("requires an attended terminal"); a background or piped
  shell is not enough.

## Driving `--oauth` from an agent session

The CLI prints the authorize URL, opens the browser itself and then **blocks for 5 minutes** waiting for
the callback — which looks exactly like a hung tool call. Launch it detached and hand the user the URL
while the window is open:

```python
subprocess.Popen([EXE, "auth", "login", "--oauth"], stdout=log, stderr=subprocess.STDOUT,
                 env=env, creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP)
```

Then read the URL out of the log and open it for the user (`os.startfile(url)`) — do not make them hunt
for the tab. If the window lapses, relaunch and issue a fresh URL; the old one is dead.

## Which purse pays decides which wall you hit

The two credentials are not interchangeable, and each has its own failure mode:

- **OAuth / subscription** — works on the free plan, but the plan caps Avatar IV by *duration per month*.
  The account/quota endpoint can advertise e.g. `avatar_iv_free_credit: 3` while the second render dies
  with `AVATAR_IV_VIDEO_GENERATION_DURATION_LIMIT_REACHED` ("You've reached your Avatar IV monthly
  limit"). Treat the advertised promo count as unverified: make the first render the one you actually
  need, not a throwaway test.
- **API key + funded wallet** — pay-per-second (Avatar IV Photo ≈ $0.05/s), no monthly cap. This is the
  route to use once credits are bought; switching is `heygen auth login --api-key` (or the
  `HEYGEN_API_KEY` env var), and the CLI holds only one credential at a time, so logging in with the key
  replaces the OAuth session.

The free-plan render is also capped at **720p** (`resolution_not_allowed` on 1080p) and carries a
repeating diagonal **watermark**. Both are plan artifacts — a paid API render is expected to be clean
and 1080p-capable, but verify the first paid clip before generating a batch.

Budget the work in generated seconds: the KafelLab ad needed 5.0 s of talking head (two lines in one
shot) ≈ $0.25, and the same clips get reused for inserts elsewhere in the cut, so the second shot costs
nothing extra.

## Generating the clip

```bash
heygen video create -d request.json          # no --wait: the shell would block for minutes
heygen video get <video_id>                  # poll every 25 s; ~4.6 min for a 4 s clip
```

```json
{
  "type": "image",
  "image": {"type": "url", "url": "https://resource2.heygen.ai/image/<asset>/original.png"},
  "script": "Красивая! А как она будет выглядеть у меня в ванной?",
  "voice_id": "33eaa886db964e428117f890b803adb9",
  "resolution": "720p",
  "aspect_ratio": "auto",
  "title": "KafelLab buyer take 1"
}
```

- Put the body in a file and pass the path to `-d`: Cyrillic inline JSON through bash quoting is a
  reliable way to get "Request body must be valid JSON".
- Upload stills first (`POST /v3/assets`, multipart) — the returned `resource2.heygen.ai` URL is what
  the image field wants. Crop to the target aspect ratio before uploading and leave headroom above the
  head, or the face ends up jammed against the top edge.
- Russian voices: `heygen voice list --language Russian` (Eldar and Oric are male, Anya/Nadia female).
- Free plan: **720p only** (`resolution_not_allowed` on 1080p) and the output carries a repeating
  diagonal HeyGen watermark — fine for a quality test, unusable for a delivered ad. Say so up front
  rather than after the user spots it.

## Downloading the result: the CDN truncates

On this network the HeyGen CDN kills full-file transfers after ~16 KB (`wsarecv: connection attempt
failed`, or a curl that hangs until the timeout) while the API control plane is fine. Python's
`requests` cannot get through at all — its TLS fingerprint gets reset, curl's does not. What works is
many small **range requests with curl**, appending and self-correcting the offset from the file size:

```bash
SIZE=$(stat -c%s "$OUT"); END=$((SIZE+16383))
curl -sL --http1.1 --max-time 20 -r "$SIZE-$END" "$URL" >> "$OUT"
```

Loop until the byte count matches `Content-Range` from a `Range: bytes=0-0` probe, halving the chunk
when a request returns nothing. A 765 KB clip lands in ~76 requests / under a minute. Verify with
`ffprobe` (expect 720x1280 at 25 fps for a 9:16 source) — do not assume the file is intact from the
size alone.

## Verify the render by looking at it

Extract four frames across the clip and check them with vision: the character must stay intact (no
melting), the eyes must blink, and the mouth must change shape. A still cannot prove sync — if exact
sync matters, feed the pipeline **your own audio** (`audio_url` / `audio_asset_id` instead of
`script` + `voice_id`) so the lips follow the voice track already cut into the ad; a HeyGen-generated
voice will not match an existing voiceover's timing.
