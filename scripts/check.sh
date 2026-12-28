#!/usr/bin/env bash
# Checagem rápida do Dev Hub (Linux ou Git Bash), inclusive a partir de um clone novo.
# Roda as etapas em paralelo, mostra o log das que falharem e a lista de falhas no final.
#
# Fica só no CI:
# - `npm run build`: sobrescreveria o frontend/dist que o app local serve;
# - testes exclusivos de Windows (launcher e ProactorEventLoop), pulados no Linux.
cd "$(dirname "${BASH_SOURCE[0]}")/.." || exit 1

tmp=$(mktemp -d) || exit 1
trap 'rm -rf "$tmp"' EXIT

names=()
pids=()

start() {
  names+=("$1")
  shift
  "$@" > "$tmp/${#pids[@]}.log" 2>&1 < /dev/null &
  pids+=($!)
}

# Espera as etapas iniciadas; sai com 1 se alguma falhou.
finish() {
  local failed=() i
  for i in "${!pids[@]}"; do
    if wait "${pids[$i]}"; then
      echo "ok: ${names[$i]}"
    else
      echo "== ${names[$i]}"
      cat "$tmp/$i.log"
      failed+=("${names[$i]}")
    fi
  done
  names=()
  pids=()
  [ "${#failed[@]}" -eq 0 ] && return
  echo
  echo "Falharam:"
  printf -- '- %s\n' "${failed[@]}"
  exit 1
}

in_frontend() {
  cd frontend && "$@"
}

find_python() {
  python=.venv/bin/python
  [ -x "$python" ] || python=.venv/Scripts/python.exe
}

setup_backend() {
  local base=python3
  "$base" -c "" || base=python
  [ -x "$python" ] || "$base" -m venv .venv || return 1
  find_python
  "$python" -m pip install -q -e "backend[dev]"
}

# Sempre a .venv: o pytest global da máquina não tem as dependências do projeto.
find_python
"$python" -c "import fastapi, httpx, pytest, pytest_asyncio, ruff" > /dev/null 2>&1 ||
  start "instalar backend" setup_backend
[ -d frontend/node_modules ] || start "instalar frontend" in_frontend npm ci
finish
find_python

start "ruff" "$python" -m ruff check backend
# Em duas partes por tempo. A segunda usa --ignore para incluir sozinha os testes novos.
# --basetemp: a pasta padrão do pytest falha se sobrar nela um link sem permissão.
slow=(backend/tests/test_github.py backend/tests/test_ollama.py)
start "pytest (GitHub e Ollama)" "$python" -m pytest -q -p no:cacheprovider \
  --basetemp="$tmp/pytest-1" "${slow[@]}"
start "pytest (demais)" "$python" -m pytest -q -p no:cacheprovider \
  --basetemp="$tmp/pytest-2" "${slow[@]/#/--ignore=}" backend/tests
start "tsc" in_frontend npx tsc --noEmit
start "vitest" in_frontend npm test
finish
echo "Tudo certo."
