import logging
import os
import re
import sys
from pathlib import Path
from typing import Dict, List, Tuple

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

try:
    from google import genai
except ImportError as exc:
    raise RuntimeError(
        "Could not import 'google.genai'. Install dependencies in the current "
        "environment before starting the app. For local development, use the "
        "project virtual environment at '.venv'. Current interpreter: "
        f"{sys.executable}"
    ) from exc

load_dotenv()

API_KEY = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
if not API_KEY:
    raise RuntimeError(
        "Missing GEMINI_API_KEY. Add it to your environment or a local .env file."
    )

client = genai.Client(api_key=API_KEY)
MODEL_NAME = "gemini-2.5-flash"
DOCUMENT_INSTRUCTION = (
    "You are a helpful assistant. Answer questions based only on the sanitized "
    "document text provided in this chat. If the answer is not in the document, "
    "say that clearly."
)

SUPPORTED_TEXT_EXTENSIONS = {
    ".txt",
    ".md",
    ".csv",
    ".json",
    ".html",
    ".htm",
    ".xml",
}
MAX_TEXT_CHARS = 100_000
AUDIT_LOG_PATH = os.getenv("PII_AUDIT_LOG", "pii_audit.log")

PII_PATTERNS: List[Tuple[str, re.Pattern[str], str]] = [
    (
        "email",
        re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE),
        "[EMAIL]",
    ),
    (
        "ssn",
        re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),
        "[SSN]",
    ),
    (
        "phone",
        re.compile(
            r"(?:(?<=\s)|^)(?:\+?1[-.\s]?)?(?:\(?\d{3}\)?[-.\s]?)\d{3}[-.\s]?\d{4}(?=\s|$)"
        ),
        "[PHONE]",
    ),
    (
        "credit_card",
        re.compile(r"\b(?:\d[ -]*?){13,16}\b"),
        "[PAYMENT_CARD]",
    ),
    (
        "ip_address",
        re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b"),
        "[IP_ADDRESS]",
    ),
]

logging.basicConfig(
    filename=AUDIT_LOG_PATH,
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)
audit_logger = logging.getLogger("pii_audit")

app = FastAPI()
BASE_DIR = Path(__file__).resolve().parent

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

sanitized_document_text = None
chat_session = None


def detect_and_redact_pii(text: str) -> Tuple[str, Dict[str, int]]:
    redacted_text = text
    detections: Dict[str, int] = {}

    for pii_type, pattern, replacement in PII_PATTERNS:
        matches = pattern.findall(redacted_text)
        if matches:
            detections[pii_type] = len(matches)
            redacted_text = pattern.sub(replacement, redacted_text)

    return redacted_text, detections


def audit_event(event: str, filename: str, detections: Dict[str, int], action: str) -> None:
    safe_filename = Path(filename).name or "unknown"
    audit_logger.info(
        "event=%s file=%s action=%s pii_categories=%s",
        event,
        safe_filename,
        action,
        detections or {},
    )


def extract_text_from_upload(file_name: str, content: bytes) -> str:
    extension = Path(file_name).suffix.lower()
    if extension not in SUPPORTED_TEXT_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=(
                "Only text-based documents are supported for PII-safe uploads: "
                ".txt, .md, .csv, .json, .html, .htm, .xml"
            ),
        )

    for encoding in ("utf-8", "utf-8-sig", "latin-1"):
        try:
            return content.decode(encoding)
        except UnicodeDecodeError:
            continue

    raise HTTPException(
        status_code=400,
        detail="Could not decode the uploaded file as text.",
    )


@app.get("/")
async def serve_index():
    return FileResponse(BASE_DIR / "index.html")


@app.post("/upload")
async def upload_document(file: UploadFile = File(...)):
    global chat_session, sanitized_document_text

    content = await file.read()
    document_text = extract_text_from_upload(file.filename, content)
    if len(document_text) > MAX_TEXT_CHARS:
        raise HTTPException(
            status_code=400,
            detail=f"Document is too large. Limit uploads to {MAX_TEXT_CHARS} characters.",
        )

    sanitized_document_text, detections = detect_and_redact_pii(document_text)
    audit_event("upload_scan", file.filename, detections, "redacted_before_model")

    chat_session = client.chats.create(model=MODEL_NAME)
    chat_session.send_message(
        message=(
            f"{DOCUMENT_INSTRUCTION}\n\n"
            f"Document name: {file.filename}\n"
            "Sanitized document text begins below.\n\n"
            f"{sanitized_document_text}"
        )
    )

    pii_message = "PII was detected and redacted." if detections else "No PII detected."
    return {"message": f"Document '{file.filename}' processed successfully. {pii_message}"}


@app.post("/chat")
async def chat_with_doc(message: str = Form(...)):
    global chat_session
    if not chat_session or not sanitized_document_text:
        raise HTTPException(status_code=400, detail="Please upload a document first!")

    sanitized_message, inbound_detections = detect_and_redact_pii(message)
    audit_event("chat_request_scan", "chat_message", inbound_detections, "redacted_before_model")

    response = chat_session.send_message(sanitized_message)
    safe_response, outbound_detections = detect_and_redact_pii(response.text)
    audit_event("chat_response_scan", "chat_message", outbound_detections, "redacted_before_user")
    return {"response": safe_response, "pii_detected": bool(inbound_detections or outbound_detections)}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
