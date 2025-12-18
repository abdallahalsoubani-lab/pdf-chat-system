#!/usr/bin/env bash
set -Eeuo pipefail

APP_DIR="${HOME}/demo-app"
APP_MODULE="pdf_api:app"
LOG_DIR="${APP_DIR}/logs"

if [[ $# -eq 0 ]]; then
  PORTS_TO_KILL=("8000")
else
  PORTS_TO_KILL=("$@")
fi

echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "🛑 إيقاف PDF Chat Server"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "⚙️  المنافذ المستهدفة: ${PORTS_TO_KILL[*]}"
echo

kill_by_port() {
  local p="$1"
  echo "🧹 إيقاف أي عملية على المنفذ ${p}..."
  
  if command -v fuser >/dev/null 2>&1; then
    if fuser -k "${p}/tcp" 2>/dev/null; then
      echo "   ✅ fuser أنهى العمليات على ${p}"
      return 0
    fi
  fi
  
  if command -v lsof >/dev/null 2>&1; then
    mapfile -t PIDS < <(lsof -ti tcp:"${p}" 2>/dev/null || true)
    if [[ ${#PIDS[@]} -gt 0 ]]; then
      echo "   🔪 قتل PIDs: ${PIDS[*]}"
      kill -15 "${PIDS[@]}" 2>/dev/null || true
      sleep 1
      for pid in "${PIDS[@]}"; do
        if ps -p "$pid" >/dev/null 2>&1; then
          kill -9 "$pid" 2>/dev/null || true
        fi
      done
      echo "   ✅ تم إيقاف العمليات على ${p}"
      return 0
    fi
  fi
  
  echo "   ℹ️ لا توجد عمليات على ${p}"
}

kill_by_name() {
  echo "🧹 إيقاف جميع عمليات ${APP_MODULE}..."
  
  local count=0
  
  if pgrep -f "uvicorn.*${APP_MODULE}" >/dev/null 2>&1; then
    pkill -15 -f "uvicorn.*${APP_MODULE}" 2>/dev/null || true
    ((count++))
  fi
  
  if pgrep -f "pdf_api" >/dev/null 2>&1; then
    pkill -15 -f "pdf_api" 2>/dev/null || true
    ((count++))
  fi
  
  if [[ $count -gt 0 ]]; then
    echo "   ⏳ انتظار 2 ثانية..."
    sleep 2
    pkill -9 -f "uvicorn.*${APP_MODULE}" 2>/dev/null || true
    pkill -9 -f "pdf_api" 2>/dev/null || true
    echo "   ✅ تم إيقاف جميع العمليات"
  else
    echo "   ℹ️ لا توجد عمليات نشطة"
  fi
}

check_still_running() {
  local found=0
  
  for p in "${PORTS_TO_KILL[@]}"; do
    if command -v lsof >/dev/null 2>&1; then
      if lsof -ti tcp:"${p}" >/dev/null 2>&1; then
        echo "⚠️  تحذير: لا يزال هناك عملية على المنفذ ${p}"
        found=1
      fi
    fi
  done
  
  if pgrep -f "pdf_api" >/dev/null 2>&1; then
    echo "⚠️  تحذير: لا تزال هناك عمليات pdf_api نشطة"
    found=1
  fi
  
  return $found
}

for p in "${PORTS_TO_KILL[@]}"; do
  kill_by_port "${p}"
done

echo
kill_by_name
echo
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

if check_still_running; then
  echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
  echo
  echo "⚠️  بعض العمليات لا تزال تعمل!"
  echo
  echo "🔪 لإيقاف قسري:"
  echo "   pkill -9 -f pdf_api"
  echo "   fuser -k 8000/tcp"
  echo
  exit 1
else
  echo "✅ تم إيقاف جميع خدمات PDF Chat بنجاح!"
  echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
  if [[ -d "${LOG_DIR}" ]]; then
    echo
    echo "📒 ملفات اللوج:"
    ls -lht "${LOG_DIR}" | grep "pdfchat_" | head -3 || echo "   (لا توجد)"
  fi
  echo
  echo "🚀 لإعادة التشغيل: ~/demo-app/run.sh"
  echo
  exit 0
fi

