#!/bin/bash
# Claude Code headersHelper：输出 JSON 对象 {header: value}
# 脚本自解析所在目录，无需改路径
DIR="$(cd "$(dirname "$0")" && pwd)"
TOKEN="$(python3 "$DIR/westock_auth.py" token)"
printf '{"Authorization": "Bearer %s"}\n' "$TOKEN"
