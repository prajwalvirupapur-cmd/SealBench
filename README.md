# SEALBENCH — Chat-Style Image Watermark Detector & Decoder

A chat-style web app implementing the **SealBench** watermark analysis protocol (ICLR 2027 submission) with a React + Tailwind frontend and a Python FastAPI + PyTorch backend.

> **Honesty & Demo Mode Notice**
> SealBench is a **benchmark** evaluating 15 watermarking methods (11 post-hoc + 4 in-generation), not a single neural detector model. Because the paper's private method keys, identity codebooks (100-identity post-hoc / 1,024-key RingID), and exact per-method calibration files are not publicly released, this app runs **connected publicly installable decoders** (`TrustMark`, `invisible-watermark` DWT-DCT / DWT-DCT-SVD) and displays a persistent **Demo mode** banner. Non-detection never claims *"no watermark exists"*.

---

## Features

- **Chat-style Interface**: Custom SVG logo, collapsible sidebar with local past analyses (`localStorage`), "New analysis" button, dark/light mode, smooth animations, keyboard accessibility, mobile responsive, no login.
- **Image-as-Prompt Input**: Drag & drop, file upload, clipboard paste (`Ctrl+V`), or live camera capture (`PNG`, `JPG`, `WEBP`, max `10 MB`).
- **Live Progress Streaming**: Real-time NDJSON steps (`Preprocessing → Detection → Decoding → Further analysis`).
- **Stage 1 — Detection**: Returns `Watermarked`, `Not detected by SealBench`, or `Uncertain`, reporting exactly which decoders checked the image and which SealBench methods are not connected.
- **Stage 2 — Decoding & Metrics**: Decoded message, confidence, bit-stream visualization, and SealBench metrics:
  - **ASI (`LPIPS-AlexNet`)** — computed against the unattacked reference image when provided (otherwise honestly marked `N/A`), and computed on every stressed copy in Stage 3d.
  - **QSR (Appendix D.2)** — exact normalization & `≤ 6`-token scoring rule using either a configured frozen `Qwen2.5-7B-Instruct` OpenAI-compatible endpoint or the Table 27 reader-free baseline when stored QA pairs are supplied (otherwise honestly marked `N/A`).
- **Stage 3 — Fallback Forensics (for `Not detected` or `Uncertain`)**:
  - Public decoders (`invisible-watermark` DWT-DCT / DWT-DCT-SVD, `TrustMark`).
  - Metadata inspection: **EXIF**, PNG text chunks, **XMP**, and **C2PA** (`c2pa-python` + binary marker fallback).
  - Visual signal inspection: **LSB bit-planes** (bits 0–2, RGB/R/G/B) and **2D FFT log-magnitude spectrum** with radial power profile.
  - **18 SealBench Table 5 stress tests** (JPEG `70/50/30`, Gaussian blur `5/7/9`, noise `σ=5/10/20`, crop `0.8/0.7/0.5`, resize `0.7/0.5/0.3`, rotation `5°/10°/15°`) with real `LPIPS-AlexNet` ASI and decoder stability reporting.
- **Privacy & Export**: Uploaded images are deleted immediately after processing (`try/finally`). Downloadable **JSON** and **Markdown** reports.

---

## Key Protocol Assumptions (Documented Transparently)

1. **Public decoders only:** `TrustMark` (one of the 11 SealBench post-hoc methods) and `invisible-watermark` (`dwtDct`, `dwtDctSvd`). The remaining 14 SealBench methods are registered as pluggable adapters marked *not connected*.
2. **Three-state verdict:** The paper defines a binary rule (`score > τ` at 1% FPR, with reported thresholds in `[0.57, 0.65]` for the 7 sentence-capable post-hoc methods, Appendix F.10). The `Uncertain` band is an app-level convention.
3. **5-bit message codec:** Alphabet ordered as `a–z`, space, `. , ' - ?` (indices `0–31`), matching Appendix D.1's 32-symbol specification (exact index order was not printed in the PDF).
4. **ASI & QSR on single uploads:** Reported honestly as `N/A` unless the user opens **Reference check** and supplies an unattacked reference image / expected message / stored QA JSON.

---

## Local Setup

### Quickest way on Windows (one click)
Double-click **`start-sealbench.bat`** in the project root folder. It automatically opens both the backend (`http://127.0.0.1:8000`) and frontend (`http://localhost:5173`) in the correct directory and avoids PowerShell's `npm.ps1` execution-policy block.

### Manual setup

#### 1. Backend (Python 3.11 + FastAPI + PyTorch)

```powershell
cd "C:\Users\Prajwal Virupapura\Desktop\SealBench\backend"
python -m venv .venv
.\.venv\Scripts\uvicorn.exe main:app --reload --port 8000
```

> **Note:** On first run, `TrustMark` and `LPIPS-AlexNet` automatically download their pretrained weights into your local user cache.

Interactive OpenAPI docs: **http://127.0.0.1:8000/docs**

Run backend tests:

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

#### 2. Frontend (React + Vite + Tailwind)

```powershell
cd "C:\Users\Prajwal Virupapura\Desktop\SealBench\frontend"
npm.cmd install
npm.cmd run dev
```

Open **http://localhost:5173** (Vite proxies `/api/*` → `http://127.0.0.1:8000/*`).

---

## Share Online (GitHub + GitHub Pages + Free Backend)

GitHub Pages hosts **static frontend files only** (it cannot run Python/PyTorch). To give your professor a working live link:

1. **Push this repo to GitHub:**
   ```powershell
   cd "C:\Users\Prajwal Virupapura\Desktop\SealBench"
   git remote add origin https://github.com/<YOUR-USERNAME>/SealBench.git
   git push -u origin main
   ```
2. **Enable GitHub Pages (Frontend UI):**
   - Go to **Repo → Settings → Pages → Source: GitHub Actions**.
   - Pushing to `main` automatically runs [`.github/workflows/deploy-pages.yml`](.github/workflows/deploy-pages.yml) and publishes your app at `https://<YOUR-USERNAME>.github.io/SealBench/`.
3. **Deploy the Python Backend (Free via Render Blueprint):**
   - Go to [render.com](https://render.com) → **New → Blueprint** → select your `SealBench` GitHub repo.
   - Render detects [`render.yaml`](render.yaml) and builds `backend/Dockerfile` automatically.
   - Copy the deployed backend URL (e.g. `https://sealbench-backend.onrender.com`).
4. **Connect Frontend ↔ Backend:**
   - In your GitHub repo: **Settings → Secrets and variables → Actions → Variables → New repository variable** named `VITE_API_BASE` = `https://sealbench-backend.onrender.com`.
   - Re-run the **Deploy Frontend to GitHub Pages** workflow (or paste that URL right into the app's **Backend not reachable** bar!).

---

## API Reference

| Endpoint | Method | Description |
| --- | --- | --- |
| `/health` | `GET` | Service status, CPU/CUDA device, LPIPS status, Demo mode flag, connected decoders. |
| `/methods` | `GET` | All 15 SealBench methods (Table 2), public decoders, calibration range, and 18 Table 5 conditions. |
| `/analyze` | `POST` | Multipart upload (`image`, optional `reference_image`, `expected_message`, `qa_json`, `run_stress_on_detected`). Returns full JSON report. Deletes upload after processing. |
| `/analyze/stream` | `POST` | Same inputs as `/analyze`; streams NDJSON progress events ending with `step: "complete"`. |
| `/report/markdown` | `POST` | Converts analysis JSON into a downloadable `.md` report. |
| `/demo/watermark` | `POST` | Test helper: embeds a real `dwtDct`, `dwtDctSvd`, or `trustmark` watermark into an uploaded image and returns a PNG. |

Example `curl`:

```bash
curl -X POST http://127.0.0.1:8000/analyze \
  -F "image=@sample.png"
```

---

## Deployment (Docker Compose)

```bash
docker compose up --build
```

- Frontend (Nginx): **http://localhost:8080**
- Backend (FastAPI): **http://localhost:8000**

For cloud deployment:
- **Backend:** Deploy `backend/Dockerfile` on any container host with ≥ 2 GB RAM (or GPU instance for faster LPIPS/TrustMark). Set `SEALBENCH_CORS_ORIGINS` to your frontend origin.
- **Frontend:** Build `frontend/` (`npm run build`) and deploy `dist/` to Vercel, Netlify, or Cloudflare Pages, setting `VITE_API_BASE` to your backend URL (or use the included Nginx reverse proxy config).
- **Optional QSR Reader LLM:** Point `SEALBENCH_QSR_READER_API_URL` at an OpenAI-compatible vLLM / Ollama / Hugging Face endpoint serving `Qwen/Qwen2.5-7B-Instruct`.
