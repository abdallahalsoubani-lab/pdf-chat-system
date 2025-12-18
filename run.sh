#!/usr/bin/env bash
set -Eeuo pipefail

APP_DIR="${HOME}/demo-app"
APP_MODULE="pdf_api:app"
VENV_DIR="${HOME}/llm-demo"
REQ_FILE="${APP_DIR}/requirements.txt"
LOG_DIR="${APP_DIR}/logs"
RELOAD=""

if [[ $# -eq 0 ]]; then
  PORTS_TO_KILL=("8000")
else
  PORTS_TO_KILL=("$@")
fi

TARGET_PORT="${PORTS_TO_KILL[-1]}"
ts() { date +%F_%H-%M-%S; }
LOG_FILE="${LOG_DIR}/pdfchat_$(ts).log"

echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "🚀 PDF Chat - Arabic RAG System"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "⚙️  الإعدادات:"
echo "   APP_DIR   = ${APP_DIR}"
echo "   APP_MOD   = ${APP_MODULE}"
echo "   VENV_DIR  = ${VENV_DIR}"
echo "   LOG_DIR   = ${LOG_DIR}"
echo "   TARGET    = ${TARGET_PORT}"
echo "   KILL_PORTS= ${PORTS_TO_KILL[*]}"
echo

kill_by_port() {
  local p="$1"
  echo "🧹 محاولة إنهاء أي عملية تستمع على المنفذ ${p}..."
  (fuser -k "${p}/tcp" 2>/dev/null && echo "   ✅ fuser أنهى العمليات على ${p}") || echo "   ℹ️ لا شيء على ${p}"
  if command -v lsof >/dev/null 2>&1; then
    mapfile -t PIDS < <(lsof -ti tcp:"${p}" || true)
    if [[ ${#PIDS[@]} -gt 0 ]]; then
      echo "   🔪 قتل PIDs: ${PIDS[*]}"
      kill -9 "${PIDS[@]}" || true
    fi
  fi
}

kill_old_servers() {
  echo "🧹 إنهاء أي uvicorn/gunicorn قديمة تخص ${APP_MODULE}..."
  pkill -9 -f "uvicorn .*${APP_MODULE}" 2>/dev/null || true
  pkill -9 -f "gunicorn .*${APP_MODULE}" 2>/dev/null || true
  pkill -9 -f "python[^ ]* .*uvicorn .*${APP_MODULE}" 2>/dev/null || true
  pkill -9 -f "pdf_api" 2>/dev/null || true
}

wait_for_health() {
  local url="http://127.0.0.1:${TARGET_PORT}/health"
  echo -n "⏳ انتظار جاهزية السيرفر على ${url} "
  for _ in {1..60}; do
    if curl -fsS --max-time 1 "$url" >/dev/null 2>&1; then
      echo; echo "✅ السيرفر جاهز!"
      return 0
    fi
    echo -n "."
    sleep 0.5
  done
  echo; echo "⚠️ لم يستجب /health ضمن الوقت المتوقع."
  return 1
}

check_env_file() {
  local env_file="${APP_DIR}/.env"
  if [[ ! -f "${env_file}" ]]; then
    echo "⚠️  ملف .env غير موجود!"
    echo "   يرجى إنشاؤه أولاً في: ${env_file}"
    return 1
  fi
  
  if ! grep -q "OPENAI_API_KEY=sk-" "${env_file}" 2>/dev/null; then
    echo "⚠️  OPENAI_API_KEY غير موجود"
    return 1
  fi
  
  echo "✅ ملف .env موجود وصالح"
  return 0
}

check_google_credentials() {
  local env_file="${APP_DIR}/.env"
  if grep -q "GOOGLE_APPLICATION_CREDENTIALS" "${env_file}" 2>/dev/null; then
    local cred_path=$(grep "GOOGLE_APPLICATION_CREDENTIALS" "${env_file}" | cut -d'=' -f2)
    if [[ -f "${cred_path}" ]]; then
      echo "✅ Google credentials موجود: ${cred_path}"
    else
      echo "⚠️  Google credentials مفقود: ${cred_path}"
    fi
  fi
}

check_system_deps() {
  echo "🔍 فحص أدوات النظام..."
  if command -v tesseract >/dev/null 2>&1; then
    echo "✅ Tesseract OCR: $(tesseract --version 2>&1 | head -n1)"
  else
    echo "⚠️  Tesseract OCR غير مثبت"
    echo "   للتثبيت: sudo apt-get install tesseract-ocr tesseract-ocr-ara"
  fi
  
  if command -v pdftoppm >/dev/null 2>&1; then
    echo "✅ Poppler: مثبت"
  else
    echo "⚠️  Poppler غير مثبت"
    echo "   للتثبيت: sudo apt-get install poppler-utils"
  fi
}

echo "📁 إنشاء مجلد اللوجات إن لم يكن موجودًا..."
mkdir -p "${LOG_DIR}"
mkdir -p "${APP_DIR}/chroma_db"

echo "🔐 فحص ملف .env..."
if ! check_env_file; then
  echo "❌ يرجى إعداد ملف .env أولاً"
  exit 1
fi

check_google_credentials
check_system_deps
echo

echo "🧪 تفعيل/إنشاء البيئة الافتراضية..."
if [[ -f "${VENV_DIR}/bin/activate" ]]; then
  source "${VENV_DIR}/bin/activate"
  echo "✅ البيئة الافتراضية مُفعّلة"
else
  echo "📦 إنشاء بيئة افتراضية جديدة..."
  python3 -m venv "${VENV_DIR}"
  source "${VENV_DIR}/bin/activate"
  echo "✅ البيئة الافتراضية أُنشئت"
fi

echo "📦 تحديث pip..."
pip install --upgrade pip --quiet

echo "📦 تثبيت المتطلبات..."
if [[ -f "${REQ_FILE}" ]]; then
  echo "   جاري تثبيت من: ${REQ_FILE}"
  pip install -r "${REQ_FILE}" --quiet
  echo "✅ المتطلبات مُثبّتة"
else
  echo "⚠️  لا يوجد requirements.txt"
fi
echo

for p in "${PORTS_TO_KILL[@]}"; do
  kill_by_port "${p}"
done
kill_old_servers
echo

echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "🚀 تشغيل PDF Chat API على http://0.0.0.0:${TARGET_PORT}"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
cd "${APP_DIR}"
nohup uvicorn "${APP_MODULE}" --host 0.0.0.0 --port "${TARGET_PORT}" ${RELOAD} >"${LOG_FILE}" 2>&1 &

UVICORN_PID=$!
echo "🆔 PID الجديد: ${UVICORN_PID}"
echo "🪵 اللوج: ${LOG_FILE}"
echo

if wait_for_health; then
  echo
  echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
  echo "✅ PDF Chat System جاهز!"
  echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
  echo
  echo "📡 API Endpoints:"
  echo "   🏠 Home:     http://0.0.0.0:${TARGET_PORT}/"
  echo "   💚 Health:   http://0.0.0.0:${TARGET_PORT}/health"
  echo "   📚 Docs:     http://0.0.0.0:${TARGET_PORT}/docs"
  echo "   📤 Ingest:   POST http://0.0.0.0:${TARGET_PORT}/ingest"
  echo "   💬 Chat:     POST http://0.0.0.0:${TARGET_PORT}/chat"
  echo
  echo "🌐 للوصول من الخارج: http://<SERVER_IP>:${TARGET_PORT}"
  echo
  echo "📒 آخر 30 سطر من اللوج:"
  echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
  tail -n 30 "${LOG_FILE}" || true
  echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
  echo
  echo "🪵 لمتابعة اللوج: tail -f ${LOG_FILE}"
  echo "🛑 لإيقاف السيرفر: kill ${UVICORN_PID}"
  echo
else
  echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
  echo "❌ فشل التحقق من الصحة"
  echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
  echo "🪵 افحص اللوج: tail -f ${LOG_FILE}"
  exit 1
fi

