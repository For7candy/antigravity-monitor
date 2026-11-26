#!/usr/bin/env bash
set -euo pipefail

REPO_OWNER="${REPO_OWNER:-For7candy}"
REPO_NAME="${REPO_NAME:-antigravity-monitor}"
BRANCH="${BRANCH:-main}"
TARGET_DIR="${TARGET_DIR:-$HOME/.gemini/config/plugins/antigravity-quota-monitor}"

TMP_DIR="$(mktemp -d)"
cleanup() {
  rm -rf "$TMP_DIR"
}
trap cleanup EXIT

echo "[1/3] 正在从 GitHub 下载 Antigravity Monitor..."
curl -fsSL "https://github.com/${REPO_OWNER}/${REPO_NAME}/archive/refs/heads/${BRANCH}.tar.gz" -o "$TMP_DIR/repo.tar.gz"
tar -xzf "$TMP_DIR/repo.tar.gz" -C "$TMP_DIR"

SRC_DIR="$(find "$TMP_DIR" -mindepth 1 -maxdepth 1 -type d | head -n 1)"
if [[ -z "$SRC_DIR" || ! -f "$SRC_DIR/plugin.json" ]]; then
  echo "下载或解压失败：未找到 plugin.json" >&2
  exit 1
fi

echo "[2/3] 正在安装到: $TARGET_DIR"
mkdir -p "$TARGET_DIR/assets" "$TARGET_DIR/server" "$TARGET_DIR/ui"
cp -f "$SRC_DIR/plugin.json" "$SRC_DIR/mcp_config.json" "$SRC_DIR/hooks.json" "$SRC_DIR/README.md" "$SRC_DIR/LICENSE" "$TARGET_DIR/"
cp -rf "$SRC_DIR/assets/." "$TARGET_DIR/assets/"
cp -f "$SRC_DIR/server/"*.py "$TARGET_DIR/server/"
cp -rf "$SRC_DIR/ui/." "$TARGET_DIR/ui/"

echo "[3/3] 检查 Python 命令映射..."
if ! command -v python >/dev/null 2>&1 && command -v python3 >/dev/null 2>&1; then
  if [[ "$(uname -s)" == "Darwin" ]]; then
    sed -i '' 's/"python"/"python3"/g; s/"python /"python3 /g' "$TARGET_DIR/mcp_config.json" "$TARGET_DIR/hooks.json"
  else
    sed -i 's/"python"/"python3"/g; s/"python /"python3 /g' "$TARGET_DIR/mcp_config.json" "$TARGET_DIR/hooks.json"
  fi
  echo "已自动将 mcp_config.json 与 hooks.json 中的 python 适配为 python3。"
fi

echo "安装完成！可在 Antigravity 中打开「额度与上下文」或「用量与额度」面板。"
