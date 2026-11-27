#!/usr/bin/env bash
# Remove o Rafael. Dados são mantidos, a menos que --remove-data seja passado e confirmado.
#   ./uninstall.sh [--install-dir DIR] [--remove-data] [--yes]
set -euo pipefail

INSTALL_DIR="$(cd "$(dirname "$0")" && pwd)"
DATA_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/rafael"
REMOVE_DATA=0
YES=0
while [ $# -gt 0 ]; do
  case "$1" in
    --install-dir) INSTALL_DIR="$2"; shift 2 ;;
    --remove-data) REMOVE_DATA=1; shift ;;
    --yes) YES=1; shift ;;
    *) echo "opção desconhecida: $1" >&2; exit 2 ;;
  esac
done

if [ ! -f "$INSTALL_DIR/rafael-install.json" ]; then
  echo "Nenhuma instalação do Rafael em $INSTALL_DIR (marcador ausente). Nada foi removido." >&2
  exit 1
fi
if [ "$YES" -eq 0 ]; then
  read -r -p "Remover o programa Rafael de $INSTALL_DIR ? (s/N) " answer
  case "$answer" in s|S|sim|y|yes) ;; *) echo "Cancelado."; exit 0 ;; esac
fi

link="$HOME/.local/bin/rafael"
if [ -L "$link" ] && [ "$(readlink "$link")" = "$INSTALL_DIR/venv/bin/rafael" ]; then
  rm -f "$link"
fi
rm -rf "$INSTALL_DIR"
echo "Programa removido de $INSTALL_DIR."

if [ "$REMOVE_DATA" -eq 1 ] && [ -f "$DATA_DIR/rafael.db" ]; then
  confirmed=$YES
  if [ "$YES" -eq 0 ]; then
    echo "ATENÇÃO: isto apaga PERMANENTEMENTE notas, lembretes, sessões e auditoria em $DATA_DIR"
    read -r -p "Digite APAGAR para confirmar: " typed
    [ "$typed" = "APAGAR" ] && confirmed=1
  fi
  if [ "$confirmed" -eq 1 ]; then rm -rf "$DATA_DIR"; echo "Dados removidos."
  else echo "Dados mantidos em $DATA_DIR."; fi
else
  echo "Seus dados foram mantidos em $DATA_DIR (use --remove-data para apagá-los)."
fi
