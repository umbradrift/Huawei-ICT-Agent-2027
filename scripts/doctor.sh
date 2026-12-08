#!/usr/bin/env bash
set -euo pipefail

case "$#:${1:-}" in
  0:) check_network=true ;;
  1:--offline) check_network=false ;;
  1:-h|1:--help)
    printf 'Usage: bash scripts/doctor.sh [--offline]\n'
    exit 0
    ;;
  *)
    printf 'Usage: bash scripts/doctor.sh [--offline]\n' >&2
    exit 2
    ;;
esac

cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
failed=0

tool_version() {
  local label=$1 output
  shift
  if ! command -v "$1" >/dev/null 2>&1; then
    printf '%s: unavailable\n' "$label"
    return 1
  fi
  if ! output=$("$@" 2>&1); then
    printf '%s: installed command did not report a compatible version\n' "$label"
    return 1
  fi
  printf '%s: %s\n' "$label" "${output%%$'\n'*}"
}

probe_url() {
  local label=$1 url=$2 status
  if ! status=$(curl --disable --silent --show-error --location \
      --proto '=https' --proto-redir '=https' --connect-timeout 8 --max-time 18 \
      --output /dev/null --write-out '%{http_code}' "$url" 2>/dev/null); then
    printf '%s: unavailable (no complete HTTPS response)\n' "$label"
    return 0
  fi
  case "$status" in
    2??|3??) printf '%s: reachable (HTTP %s)\n' "$label" "$status" ;;
    *) printf '%s: request failed (HTTP %s)\n' "$label" "$status" ;;
  esac
}

printf '== Resources ==\n'
if [[ -r /etc/os-release ]]; then
  sed -n 's/^PRETTY_NAME="\{0,1\}\([^"]*\)"\{0,1\}$/OS: \1/p' /etc/os-release
fi
uname -srmo
if command -v nproc >/dev/null 2>&1; then
  printf 'Logical CPUs available to process: %s\n' "$(nproc)"
fi
if [[ -r /proc/meminfo ]]; then
  awk '/^(MemTotal|MemAvailable|SwapTotal):/ {print}' /proc/meminfo
fi
df -h .
for limit in cpu.max memory.max memory.swap.max; do
  if [[ -r "/sys/fs/cgroup/$limit" ]]; then
    printf 'cgroup %s: %s\n' "$limit" "$(<"/sys/fs/cgroup/$limit")"
  fi
done

printf '\n== Base tools ==\n'
printf 'Bash: %s\n' "$BASH_VERSION"
tool_version Git git --version || failed=1
tool_version curl curl --version || failed=1
if git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  printf 'Git worktree: present\n'
else
  printf 'Git worktree: unavailable\n'
  failed=1
fi

printf '\n== Optional toolchains ==\n'
tool_version Python python3 --version || true
tool_version pip python3 -m pip --version || true
tool_version venv python3 -m ensurepip --version || true
tool_version Node.js node --version || true
tool_version npm npm --version || true
tool_version GitHub-CLI gh --version || true
tool_version Docker docker --version || true
if command -v docker >/dev/null 2>&1 && command -v timeout >/dev/null 2>&1; then
  if server=$(timeout 8s docker version --format '{{.Server.Version}}' 2>/dev/null); then
    printf 'Docker engine: %s\n' "$server"
  else
    printf 'Docker engine: unavailable\n'
  fi
fi
tool_version Podman podman --version || true
tool_version Go go version || true
tool_version Rust rustc --version || true
tool_version .NET dotnet --version || true
tool_version PowerShell pwsh --version || true
tool_version Wine wine --version || true
tool_version MinGW-w64 x86_64-w64-mingw32-gcc --version || true
tool_version GCC gcc --version || true
tool_version GNU-ld ld --version || true
tool_version Make make --version || true

if [[ "$check_network" == true ]] && command -v curl >/dev/null 2>&1; then
  printf '\n== Network (advisory, no credentials sent) ==\n'
  probe_url 'GitHub' 'https://github.com/' &
  probe_url 'GitHub REST API' 'https://api.github.com/' &
  probe_url 'PyPI' 'https://pypi.org/simple/' &
  probe_url 'npm' 'https://registry.npmjs.org/npm' &
  probe_url 'Huawei ICT portal' 'https://e.huawei.com/cn/talent/' &
  probe_url 'Huawei Cloud' 'https://www.huaweicloud.com/product/agentarts.html' &
  probe_url 'Huawei Cloud console' 'https://console.huaweicloud.com/' &
  probe_url 'AgentArts SDK documentation' 'https://support.huaweicloud.com/highcode-agentarts/agentarts_10_037.html' &
  wait
fi

if [[ "$check_network" == true ]] && command -v timeout >/dev/null 2>&1 &&
    git remote get-url origin >/dev/null 2>&1; then
  printf '\n== Git origin read check ==\n'
  if GIT_TERMINAL_PROMPT=0 GCM_INTERACTIVE=never timeout 20s git ls-remote --exit-code origin HEAD >/dev/null 2>&1; then
    printf 'Git origin HEAD: readable from this checkout\n'
  else
    printf 'Git origin HEAD: unavailable from this checkout (check connection and credentials)\n'
  fi
fi

if ((failed != 0)); then
  printf '\nBase diagnostics: failed\n'
else
  printf '\nBase diagnostics: passed (optional toolchains and network reported separately)\n'
fi
exit "$failed"
