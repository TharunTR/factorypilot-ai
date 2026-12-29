# Final Submission Checklist

- [ ] Track (`Open Initiative`) verified in participant dashboard and final submission form
- [x] GitHub repository `https://github.com/TharunTR/factorypilot-ai` confirmed **Public**
- [x] Zero secrets/API keys committed (`.env` ignored, `.env.example` accurate)
- [x] At least 1 (target: 3) Sarvam AI products integrated in working code (**7/7 live-verified**: `saaras:v4`, `sarvam-105b` / `sarvam-105b-conversations`, `bulbul:v4-flash`, `sarvam-vision-v1`, `embeddinggemma-2`, `mayura:v1`, `sarvam-prism`)
- [x] Manual fallback verified when Sarvam APIs are unavailable
- [x] Backend tests (`35/35`), frontend typecheck/build (`92 modules`), and `docker compose config` verified *(Docker daemon not running locally)*
- [x] `README.md` includes clear setup instructions and architecture overview
- [x] Working live demo URL verified with **`Sarvam Live`**: https://factorypilot-ai-nu.vercel.app (`"sarvam_configured": true`, live smoke test `sarvam-105b` `953.1ms` & `bulbul:v4-flash` `2132.78ms`, `0` console/HTTP errors) — *add `SECRET_KEY` in Vercel Dashboard to replace the default JWT signing fallback*
- [ ] Walkthrough video recorded (if required by final submission form)
- [ ] Product feedback form submitted by project owner
- [ ] Final submission form submitted before **2026-12-30 00:00 IST**
