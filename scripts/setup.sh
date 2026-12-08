#!/usr/bin/env bash
set -euo pipefail

case "$#:${1:-}" in
  0:) install_missing=false ;;
  1:--install-missing) install_missing=true ;;
  1:-h|1:--help)
    printf 'Usage: bash scripts/setup.sh [--install-missing]\n'
    exit 0
    ;;
  *)
    printf 'Usage: bash scripts/setup.sh [--install-missing]\n' >&2
    exit 2
    ;;
esac

missing=()
for tool in git curl; do
  if ! command -v "$tool" >/dev/null 2>&1; then
    missing+=("$tool")
  fi
done

if (("${#missing[@]}" == 0)); then
  printf 'Base tools ready: Bash, Git, curl. No installation needed.\n'
  exit 0
fi

printf 'Missing base tools: %s\n' "${missing[*]}" >&2
if [[ "$install_missing" == false ]]; then
  printf 'On Debian/Ubuntu, rerun with --install-missing if apt access is available.\n' >&2
  exit 1
fi

if ! command -v apt-get >/dev/null 2>&1; then
  printf 'Install these tools using your system package manager.\n' >&2
  exit 1
fi

apt=(apt-get)
if ((EUID != 0)); then
  if ! command -v sudo >/dev/null 2>&1 || ! sudo -n true 2>/dev/null; then
    printf 'Installing system packages requires root or non-interactive sudo.\n' >&2
    exit 1
  fi
  apt=(sudo -n apt-get)
fi

"${apt[@]}" update
"${apt[@]}" install -y --no-install-recommends "${missing[@]}"
exec bash "${BASH_SOURCE[0]}"
