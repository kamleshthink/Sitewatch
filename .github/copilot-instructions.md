# Project: AI-Assisted Construction Progress & Safety Monitor

## Goal
An engineer uploads site photos. The system shows (1) a suggested construction stage,
(2) visible PPE violations and possible site risks, (3) changed regions versus an earlier
photo from the same viewpoint, and (4) a priority list for inspection.
It is a decision-support tool. It never declares a site "safe".

## Stack
- backend/: Python 3.11+, FastAPI, SQLModel, SQLite locally (DATABASE_URL), pytest
- frontend/: React + Vite + TypeScript + Tailwind CSS
- ml/: training scripts (Ultralytics YOLO26)

## Domain rules
- Stages: excavation, foundation, structural_frame, masonry, roofing, finishing, unclear
- PPE violation classes: no_helmet, no_vest, no_boots, no_gloves, no_goggle
- Finding status: unverified -> confirmed | rejected, changed only by a human
- Finding source: detector | ai_suggestion | manual
- Every model output is shown with its source and status. Never auto-confirm.
- An empty result is shown as "No issues detected by the system - manual check still required".
- No face recognition, no identifying or tracking individual workers.

## Already written and tested - reuse, do not rewrite
backend/app/services/risk.py, change.py, detector.py, gemini_observer.py

## Working rules
- Work on one task at a time. List the files you will change before editing.
- Add or update tests for every backend change and run `pytest` from backend/.
- Never invent library APIs. If unsure, say so and ask me to check the official docs.
- Secrets only from environment variables. Never commit .env.
- Validate uploads: JPEG/PNG only, max 10 MB, re-encode with Pillow, random filenames.
- Keep functions small and typed. No new dependency without telling me why.
- Stop after the task's acceptance checks pass and summarise what changed.
