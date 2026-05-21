#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────
#  Neural Flow Baq — Script de arranque (Linux / macOS)
# ─────────────────────────────────────────────────────────────
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND="$SCRIPT_DIR/backend"
FRONTEND="$SCRIPT_DIR/frontend"

# Colores
RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'
CYAN='\033[0;36m'; BOLD='\033[1m'; RESET='\033[0m'

echo -e "${BOLD}${CYAN}"
echo "  ███╗   ██╗███████╗██╗   ██╗██████╗  █████╗ ██╗"
echo "  ████╗  ██║██╔════╝██║   ██║██╔══██╗██╔══██╗██║"
echo "  ██╔██╗ ██║█████╗  ██║   ██║██████╔╝███████║██║"
echo "  ██║╚██╗██║██╔══╝  ██║   ██║██╔══██╗██╔══██║██║"
echo "  ██║ ╚████║███████╗╚██████╔╝██║  ██║██║  ██║███████╗"
echo "  ╚═╝  ╚═══╝╚══════╝ ╚═════╝ ╚═╝  ╚═╝╚═╝  ╚═╝╚══════╝"
echo -e "  ${YELLOW}Flow Baq — Control Adaptativo de Semáforos con PPO${RESET}"
echo ""

# ── Verificar SUMO ──────────────────────────────────────────
if [ -z "$SUMO_HOME" ]; then
  echo -e "${YELLOW}⚠ SUMO_HOME no está configurado.${RESET}"
  echo "  Intenta: export SUMO_HOME=/usr/share/sumo"
  echo ""
fi

if ! command -v sumo &> /dev/null; then
  echo -e "${RED}✗ 'sumo' no encontrado en PATH.${RESET}"
  echo "  Instala SUMO: https://sumo.dlr.de/docs/Installing/index.html"
  exit 1
fi
echo -e "${GREEN}✓ SUMO encontrado: $(which sumo)${RESET}"

# ── Verificar Python ────────────────────────────────────────
if [ ! -d "$BACKEND/venv" ]; then
  echo -e "${YELLOW}⚙ Creando virtualenv Python...${RESET}"
  cd "$BACKEND"
  python3 -m venv venv
  source venv/bin/activate
  echo -e "${YELLOW}⚙ Instalando dependencias Python...${RESET}"
  pip install --quiet -r requirements.txt
  echo -e "${GREEN}✓ Dependencias instaladas${RESET}"
  cd "$SCRIPT_DIR"
fi

# ── Verificar Node.js ───────────────────────────────────────
if ! command -v node &> /dev/null; then
  echo -e "${RED}✗ Node.js no encontrado.${RESET}"
  echo "  Instala desde: https://nodejs.org"
  exit 1
fi
echo -e "${GREEN}✓ Node.js: $(node --version)${RESET}"

if [ ! -d "$FRONTEND/node_modules" ]; then
  echo -e "${YELLOW}⚙ Instalando dependencias npm...${RESET}"
  cd "$FRONTEND"
  npm install --silent
  cd "$SCRIPT_DIR"
  echo -e "${GREEN}✓ npm install completado${RESET}"
fi

# ── Función de limpieza ─────────────────────────────────────
cleanup() {
  echo -e "\n${YELLOW}Deteniendo servicios...${RESET}"
  kill "$BACKEND_PID" 2>/dev/null || true
  kill "$FRONTEND_PID" 2>/dev/null || true
  exit 0
}
trap cleanup SIGINT SIGTERM

# ── Iniciar backend ─────────────────────────────────────────
echo ""
echo -e "${CYAN}▶ Iniciando backend Flask...${RESET}"
cd "$BACKEND"
source venv/bin/activate
python api.py &
BACKEND_PID=$!
cd "$SCRIPT_DIR"

# Esperar a que el backend arranque
sleep 3
if kill -0 "$BACKEND_PID" 2>/dev/null; then
  echo -e "${GREEN}✓ Backend en http://localhost:5000${RESET}"
else
  echo -e "${RED}✗ El backend no pudo iniciarse. Revisa los logs.${RESET}"
  exit 1
fi

# ── Iniciar frontend ────────────────────────────────────────
echo -e "${CYAN}▶ Iniciando frontend Vite...${RESET}"
cd "$FRONTEND"
npm run dev &
FRONTEND_PID=$!
cd "$SCRIPT_DIR"

sleep 2
echo -e "${GREEN}✓ Frontend en http://localhost:3000${RESET}"

echo ""
echo -e "${BOLD}${GREEN}═══════════════════════════════════════════${RESET}"
echo -e "${BOLD}  Neural Flow Baq está corriendo 🚦${RESET}"
echo -e "  Abre: ${CYAN}http://localhost:3000${RESET}"
echo -e "${BOLD}${GREEN}═══════════════════════════════════════════${RESET}"
echo -e "  Presiona ${YELLOW}Ctrl+C${RESET} para detener\n"

# Mantener vivo
wait
