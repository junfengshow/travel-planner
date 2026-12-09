#!/usr/bin/env bash

set -euo pipefail

root_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
frontend_url=http://127.0.0.1:5173
backend_url=http://127.0.0.1:8787
agent_url=http://127.0.0.1:8788

for dependency in node npm uv; do
  if ! command -v "$dependency" >/dev/null 2>&1; then
    printf '缺少 %s，请安装后重新启动。\n' "$dependency" >&2
    exit 1
  fi
done

# 启动前检查固定端口，避免误连到其他项目的服务。
node - 5173 8787 8788 <<'JS'
const { createServer } = require('node:net')
for (const port of process.argv.slice(2)) {
  const server = createServer()
  server.once('error', (error) => {
    console.error(`无法监听 127.0.0.1:${port}（${error.code}），请检查端口占用。`)
    process.exitCode = 1
  })
  server.listen({ host: '127.0.0.1', port: Number(port) }, () => server.close())
}
JS

cd "$root_dir"
if [[ ! -x node_modules/.bin/vite ]]; then
  printf '首次启动，正在安装前端依赖…\n'
  npm ci
fi
uv sync --locked --project apps/travel-agents
uv sync --locked --project apps/travel-agent-api

backend_pid=''
agent_pid=''
frontend_pid=''
cleanup() {
  # 仅停止本次脚本创建的进程组，同时清理热重载进程。
  for pid in "$backend_pid" "$agent_pid" "$frontend_pid"; do
    if [[ -n "$pid" ]]; then
      kill -TERM -- "-$pid" 2>/dev/null || true
    fi
  done
  wait 2>/dev/null || true
}

set -m
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

(
  cd apps/travel-agents
  exec uv run --locked --no-sync uvicorn travel.api:app --host 127.0.0.1 --port 8787 --reload
) &
backend_pid=$!

(
  cd apps/travel-agent-api
  exec uv run --locked --no-sync uvicorn travel_agent_api.api:app --host 127.0.0.1 --port 8788 --reload
) &
agent_pid=$!

npm run dev --workspace travel-web -- --port 5173 --strictPort &
frontend_pid=$!

node - "$backend_pid" "$agent_pid" "$frontend_pid" "$frontend_url" <<'JS'
const { setTimeout: delay } = require('node:timers/promises')
const [backendPid, agentPid, frontendPid, base] = process.argv.slice(2)
const targets = [base, base + '/api/health', base + '/api/travel-agent/capabilities']

async function ready() {
  const deadline = Date.now() + 30000
  while (Date.now() < deadline) {
    try {
      for (const pid of [backendPid, agentPid, frontendPid]) process.kill(Number(pid), 0)
    } catch {
      throw new Error('有服务提前退出，请查看上方日志。')
    }
    const checks = await Promise.all(targets.map(async (url) => {
      const response = await fetch(url, { signal: AbortSignal.timeout(1000) })
      await response.body?.cancel()
      return response.ok
    })).catch(() => [])
    if (checks.length === targets.length && checks.every(Boolean)) return
    await delay(200)
  }
  throw new Error('等待服务启动超时，请查看上方日志。')
}

ready().catch((error) => {
  console.error(error.message)
  process.exitCode = 1
})
JS

printf '\n项目已启动\n前端  %s/\n旅行助手  %s/travel-agent\n原规划 API 文档  %s/api/docs\n旅行助手 API 文档  %s/api/travel-agent/docs\n按 Ctrl+C 停止所有服务。\n\n' "$frontend_url" "$frontend_url" "$backend_url" "$agent_url"

while kill -0 "$backend_pid" 2>/dev/null && kill -0 "$agent_pid" 2>/dev/null && kill -0 "$frontend_pid" 2>/dev/null; do
  sleep 0.5
done
printf '有服务已退出，正在停止其余服务。\n' >&2
exit 1
