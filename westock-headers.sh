#!/bin/bash
# mcp-remote --header-command：输出 "Name: value" 行
DIR="$(cd "$(dirname "$0")" && pwd)"
TOKEN="$(python3 "$DIR/westock_auth.py" token)"
echo "Authorization: Bearer $TOKEN"
