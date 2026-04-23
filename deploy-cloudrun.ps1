param(
    [Parameter(Mandatory = $true)]
    [string]$ProjectId,

    [string]$Region = "us-central1",
    [string]$ServiceName = "document-agent-ai",
    [string]$SecretName = "gemini-api-key",

    [Parameter(Mandatory = $true)]
    [string]$GeminiApiKey
)

$ErrorActionPreference = "Stop"

gcloud config set project $ProjectId
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com secretmanager.googleapis.com

gcloud secrets describe $SecretName *> $null
if ($LASTEXITCODE -ne 0) {
  $GeminiApiKey | gcloud secrets create $SecretName --data-file=-
} else {
  $GeminiApiKey | gcloud secrets versions add $SecretName --data-file=-
}

gcloud run deploy $ServiceName `
  --source . `
  --region $Region `
  --platform managed `
  --allow-unauthenticated `
  --memory 512Mi `
  --cpu 1 `
  --concurrency 10 `
  --min-instances 0 `
  --max-instances 1 `
  --set-secrets GEMINI_API_KEY=${SecretName}:latest
