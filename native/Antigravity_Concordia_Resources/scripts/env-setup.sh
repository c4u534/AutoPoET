#!/usr/bin/env bash
set -euo pipefail
# Antigravity Remote Agents Cloud Environment Setup Script (Zero-Float C11 + Rust + Disassembly Gate)
if command -v apt-get >/dev/null 2>&1; then
  sudo apt-get update -qq
  sudo apt-get install -y -qq build-essential gcc clang binutils sqlite3
fi
if ! command -v cargo >/dev/null 2>&1; then
  curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh -s -- -y
fi
export PATH="$HOME/.cargo/bin:$PATH"
rustup target add wasm32-unknown-unknown || true
echo "Antigravity Zero-Float Environment Ready -> $(uname -m)"
