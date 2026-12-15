# Sketch → 3D

Upload a photo of a hand-drawn pen sketch with dimensions (room, wall elevation, plan) and get a photoreal render.
Gemini (free tier) straightens and reads the sketch and writes the prompt; Cloudflare Workers AI (FLUX.2, free daily allowance) draws the image.

## Run on your PC
Double-click `start.bat` (or `python server.py`), open http://localhost:5178 and enter your own keys in ⚙.

## Host it (Render.com, free)
Web service, runtime Python, start command `python server.py`, health check `/healthz`. Set these environment variables:

| Variable | Value |
|---|---|
| `GEMINI_API_KEY` | free key from aistudio.google.com/apikey |
| `CF_ACCOUNT_ID` | Cloudflare account ID |
| `CF_API_TOKEN` | Cloudflare token with Workers AI permission |
| `ACCESS_CODE` | passcode your team types in the page |
| `CF_MODEL` | optional, e.g. `black-forest-labs/flux-2-klein-4b` for ~80 renders/day |

The keys stay on the server; visitors only enter the passcode. Without the three keys, the hosted page asks each visitor for their own.
