# Sitewatch — Construction Progress & Safety Monitor

Sitewatch turns site photos into a reviewable visual record: a suggested stage, possible PPE and site-risk findings, visible changes between photos from the same zone, and an explainable inspection-priority list. It is decision support only; it never certifies that a site is safe.

## Run locally

Requirements: Python 3.11+, Node.js LTS, and npm.

1. Copy `.env.example` to `.env` in the project root. AI observations are disabled by default. Keep any credentials in environment variables; never commit `.env`.
2. From `backend/`, create and activate a virtual environment, then install dependencies:

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   python -m pytest
   uvicorn app.main:app --reload
   ```

3. In a second terminal:

   ```powershell
   cd frontend
   npm install
   npm run dev
   ```

4. Open `http://127.0.0.1:5173`. The API documentation is at `http://127.0.0.1:8000/docs`.

SQLite and local uploads are the defaults. Uploads accept real JPEG/PNG images up to 10 MB, normalize orientation, strip image metadata, resize to a 1920-pixel maximum side, and save with random names.

## Analysis configuration

- `PPE_WEIGHTS` points to a trained Ultralytics PPE model. Put the model file at `backend/weights/ppe.pt` for the default setting. Without it, analysis reports a clear detector error rather than fabricating detections.
- Gemini stage/risk suggestions are off unless `AI_OBSERVATIONS_ENABLED=true` and `GEMINI_API_KEY` is configured. Model name is configurable with `GEMINI_MODEL`.
- Detector results and AI suggestions remain unverified; only a human review changes finding status.

## Architecture

- `backend/app/main.py`: FastAPI endpoints, upload normalization, persistence, asynchronous analysis, review workflow, priorities, and photo comparisons.
- `backend/app/services/`: existing detector, vision observation, OpenCV change detection, and transparent risk-score helpers.
- `frontend/`: React + TypeScript dashboard with responsive project/zone management, photo review, priorities, comparisons, and printable reports.
- `ml/train_ppe.py`: training entry point; training requires an appropriate GPU/runtime and dataset setup.

## Limitations

The starter detector weights are not included. Model quality must be measured on site-specific held-out photos before operational use. Gemini is optional and may send uploaded images to Google's API when enabled; review its current data-use terms before using private/client photos. Change detection needs photos from the same viewpoint. No face recognition, worker identification, or tracking is performed. Risk weights are an initial explainable heuristic, not a safety standard. No measured model metrics are claimed here.

Ultralytics Construction-PPE dataset credit: CC BY 4.0. Ultralytics YOLO code/model licensing may require AGPL-3.0 compliance or a commercial license; verify terms for your intended use before distribution or deployment.
