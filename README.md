# Document Agent AI

Small FastAPI app that lets you upload a text-based document and ask questions against it using Google's GenAI API.

## What You Need

- Python 3.12+ for local runs
- Docker Desktop for container runs
- A Google API key for Gemini

## Environment Setup

Create a `.env` file in the project root:

```env
GEMINI_API_KEY=your_google_api_key_here
```

You can copy the value format from [`.env.example`](/d:/Document_Agent_Ai/Document/.env.example).

Optional:

```env
PII_AUDIT_LOG=pii_audit.log
```

## Run Locally

Create and use a virtual environment, then install dependencies:

```powershell
cd D:\Document_Agent_Ai\Document
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```

If PowerShell activation is blocked, run the app directly with:

```powershell
.\.venv\Scripts\python.exe app.py
```

Open:

```text
http://127.0.0.1:8000/
```

## Run With Docker

Build and run with Docker Compose:

```powershell
cd D:\Document_Agent_Ai\Document
docker compose up --build
```

Or with plain Docker:

```powershell
docker build -t document-agent-ai .
docker run --rm -p 8000:8000 --env-file .env document-agent-ai
```

Open:

```text
http://localhost:8000/
```

## Deploy To Google Cloud Run

Prerequisites:

- Google Cloud SDK installed
- A Google Cloud project with billing enabled
- `gcloud auth login` completed
- Permission to use Cloud Run, Cloud Build, Artifact Registry, and Secret Manager

Free-tier-friendly deployment:

```powershell
cd D:\Document_Agent_Ai\Document
.\deploy-cloudrun.ps1 -ProjectId YOUR_PROJECT_ID -GeminiApiKey YOUR_GEMINI_API_KEY
```

This deploy script configures:

- `min-instances=0`
- `max-instances=1`
- `memory=512Mi`
- `cpu=1`
- `concurrency=10`
- `GEMINI_API_KEY` from Secret Manager

These settings are chosen to stay small and free-tier-friendly for light usage.

## Project Files

- `app.py`: FastAPI backend and Gemini integration
- `index.html`: browser UI
- `requirements.txt`: Python dependencies
- `.env.example`: sample environment file
- `Dockerfile`: container image definition
- `compose.yaml`: local container orchestration
- `deploy-cloudrun.ps1`: Cloud Run deployment helper

## PII Protection

- Uploaded documents are scanned locally before anything is sent to Gemini.
- Detected emails, phone numbers, SSNs, payment card numbers, and IP addresses are redacted before the model call.
- Chat prompts are scanned before sending, and model responses are scanned again before they are returned to the user.
- Audit events are written to `pii_audit.log` by default without storing the raw sensitive text.

## Supported Uploads

- `.txt`
- `.md`
- `.csv`
- `.json`
- `.html`
- `.htm`
- `.xml`

## Notes

- The app keeps the sanitized document text and chat session in memory for simplicity.
- Restarting the app or container clears the active session.
- The `.env` file is not included in the Docker image.
- Binary document formats like PDF and DOCX are not currently supported in the PII-safe flow.

