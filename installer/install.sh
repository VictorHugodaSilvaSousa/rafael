#!/usr/bin/env bash
# Instala o Rafael para o usuário atual no Linux (sem root).
#
#   ./install.sh [--install-dir DIR] [--python PYTHON] [--skip-init]
#
# Mesmo fluxo do install.ps1: confere SHA256SUMS, usa um Python 3.11+ já instalado,
# cria um venv isolado, instala dependências só com hashes (runtime.lock) e o wheel
# conferido, cria o lançador ~/.local/bin/rafael e roda "rafael init".
# Não usa sudo, não baixa scripts e não toca nos dados (~/.local/share/rafael).
set -euo pipefail

INSTALL_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/rafael-app"
PYTHON=""
SKIP_INIT=0
BUNDLE="$(cd "$(dirname "$0")" && pwd)"
MARKER="rafael-install.json"

while [ $# -gt 0 ]; do
  case "$1" in
    --install-dir) INSTALL_DIR="$2"; shift 2 ;;
    --python) PYTHON="$2"; shift 2 ;;
    --skip-init) SKIP_INIT=1; shift ;;
    *) echo "opção desconhecida: $1" >&2; exit 2 ;;
  esac
done

step() { printf '==> %s\n' "$1"; }
fail() { printf 'ERRO: %s\n' "$1" >&2; exit 1; }

step "Conferindo a integridade do pacote (SHA256SUMS)"
[ -f "$BUNDLE/SHA256SUMS" ] || fail "SHA256SUMS não encontrado em $BUNDLE"
(cd "$BUNDLE" && sha256sum --check --quiet --strict SHA256SUMS) || fail "checksum não confere"
WHEEL="$(cd "$BUNDLE" && ls rafael-*.whl)"
[ "$(printf '%s\n' "$WHEEL" | wc -l)" -eq 1 ] || fail "o pacote deve conter exatamente um wheel"

step "Procurando Python 3.11 ou superior"
for candidate in "$PYTHON" python3 python; do
  [ -n "$candidate" ] || continue
  if command -v "$candidate" >/dev/null 2>&1 &&
     "$candidate" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' 2>/dev/null; then
    PYTHON="$(command -v "$candidate")"
    break
  fi
  PYTHON=""
done
[ -n "$PYTHON" ] || fail "Python 3.11+ não encontrado (instale python3.11 e python3.11-venv)"
echo "    usando $PYTHON ($("$PYTHON" -c 'import platform; print(platform.python_version())'))"

step "Preparando $INSTALL_DIR"
if [ -d "$INSTALL_DIR" ] && [ -n "$(ls -A "$INSTALL_DIR")" ] && [ ! -f "$INSTALL_DIR/$MARKER" ]; then
  fail "$INSTALL_DIR já existe e não é uma instalação do Rafael"
fi
mkdir -p "$INSTALL_DIR"
rm -rf "$INSTALL_DIR/venv"
"$PYTHON" -m venv "$INSTALL_DIR/venv"
VPY="$INSTALL_DIR/venv/bin/python"
PIP=("$VPY" -m pip --disable-pip-version-check --no-input install --quiet)

step "Instalando dependências (somente versões e hashes do runtime.lock)"
"${PIP[@]}" --require-hashes --only-binary ':all:' -r "$BUNDLE/runtime.lock"
step "Instalando o Rafael"
"${PIP[@]}" --no-deps --no-index "$BUNDLE/$WHEEL"
VERSION="$("$INSTALL_DIR/venv/bin/rafael" --version)"
echo "    $VERSION"

step "Criando lançador"
mkdir -p "$HOME/.local/bin"
ln -sf "$INSTALL_DIR/venv/bin/rafael" "$HOME/.local/bin/rafael"
cp "$BUNDLE/uninstall.sh" "$INSTALL_DIR/uninstall.sh"
chmod +x "$INSTALL_DIR/uninstall.sh"
printf '{"product": "rafael", "version": "%s", "install_dir": "%s"}\n' "$VERSION" "$INSTALL_DIR" \
  > "$INSTALL_DIR/$MARKER"

if [ "$SKIP_INIT" -eq 0 ]; then
  step "Inicializando (banco local e segredo de login)"
  "$INSTALL_DIR/venv/bin/rafael" init
fi

echo
echo "Rafael instalado."
echo "  Programa: $INSTALL_DIR"
echo "  Dados:    ${XDG_DATA_HOME:-$HOME/.local/share}/rafael (não são removidos ao desinstalar)"
echo "  Iniciar:  rafael dev   (garanta que ~/.local/bin está no PATH)"
echo "  Painel:   http://127.0.0.1:8765"
