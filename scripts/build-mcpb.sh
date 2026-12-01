#!/usr/bin/env bash
# Build the Claude Desktop extension for a released version of webread.
#   scripts/build-mcpb.sh 0.2.0 [out_dir]  ->  out_dir/webread-0.2.0.mcpb
set -euo pipefail
version="$1"
out="${2:-dist}"
root="$(cd "$(dirname "$0")/.." && pwd)"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

cp -r "$root/mcpb/." "$work/"
jq --arg v "$version" '.version = $v' "$root/mcpb/manifest.json" > "$work/manifest.json"
sed -i.bak "s/@VERSION@/$version/g" "$work/pyproject.toml" && rm "$work/pyproject.toml.bak"

mkdir -p "$out"
npx -y @anthropic-ai/mcpb@2 validate "$work/manifest.json"
npx -y @anthropic-ai/mcpb@2 pack "$work" "$out/webread-$version.mcpb"
