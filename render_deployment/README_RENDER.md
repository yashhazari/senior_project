# Render Deployment Guide

This folder contains everything you need to deploy your app on **Render**.

## Directory Structure

```
repo-root/
├── src/
│   ├── main.py
│   ├── backend_solver.py
│   ├── data_process.py
│   ├── helper_calculations.py
│   ├── manual_edits.py
│   └── (templates/, static/, etc.)
└── render_deployment/
    ├── requirements.txt
    ├── Procfile
    ├── render.yaml
    └── README_RENDER.md
```

---

## Step 1 — Push to GitHub

Commit everything, including both `src/` and `render_deployment/`, then push to your main branch.

---

## Step 2 — Create a Render Web Service

1. Go to [Render.com](https://render.com)
2. Click **New → Web Service**
3. Choose "Build and deploy from a Git repository"
4. Pick your repo

Then set the following:

| Setting | Value |
|----------|--------|
| Runtime | Python |
| Build Command | `pip install -r render_deployment/requirements.txt` |
| Start Command | `gunicorn src.main:app --chdir src --bind 0.0.0.0:${PORT}` |
| Region | Oregon |
| Plan | Free (or upgrade if needed) |

> You can also deploy via **Blueprints** by connecting this repo and Render will auto-detect `render.yaml`.

---

## Step 3 — Verify App Works

Render will build and deploy automatically. When successful, you'll get a public URL like:

```
https://course-scheduler.onrender.com
```

---

## Step 4 — Local Testing (Optional)

You can test locally with:

```bash
pip install -r render_deployment/requirements.txt
cd src
gunicorn main:app --bind 0.0.0.0:8000
```

Then open http://localhost:8000

---

## Notes

- **Do not run solver code at import.** Wrap `backend_solver_compute()` in:
  ```python
  if __name__ == "__main__":
      backend_solver_compute()
  ```
- The Render filesystem is ephemeral (temporary). If you write export files, they’ll persist only while the service is running.
- If you need persistent storage, use Render Disks or S3.
