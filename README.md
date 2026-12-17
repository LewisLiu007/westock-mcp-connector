# 腾讯自选股 MCP —— 分享与接入说明

把这份说明和配套的 3 个脚本发给别人，他们就能把「腾讯自选股 MCP」加进自己的 AI 客户端（Claude Code / Cursor / Cline / Windsurf / ChatGPT 等）。

---

## ⚠️ 0. 先读这段安全警告（最重要）

**token 是私人的。** 它登录的是**你本人**的腾讯自选股账号 —— 你的自选股、模拟交易、提醒都在里面。

- 🚫 **绝不要把 token 发给任何人**，也不要把 `token.json` / `client.json` / `pending.json` 打包发出去。
- ✅ 每个使用者必须**用自己的账号**各自跑一遍注册 + 授权，生成**自己的** token。
- 你分享出去的只是**脚本**，不是凭证。

### 可分享 vs 绝不分享

| ✅ 可以分享（打包发给对方） | 🚫 绝不分享（是你本人账号凭证） |
|---|---|
| `westock_auth.py` | `client.json` |
| `westock-headers-json.sh` | `token.json` |
| `westock-headers.sh` | `pending.json` |
| 本 `README.md` | |

> 打包前务必 `ls` 确认目录里**没有** `client.json` / `token.json` / `pending.json`。对方会自己生成这三个文件。

---

## 1. 为什么不能用客户端自带的「一键 OAuth 登录」

这个 MCP 的动态客户端注册**只接受一个固定回调地址**：

```
workbuddy://workbuddy/mcp/connector:westock-mcp/oauth/callback
```

而所有 MCP 客户端内置的「用 OAuth 登录」按钮都会用 `http://localhost:端口/callback` 去注册 —— 服务端一律拒成 `invalid_redirect_uri`，**必然失败**。

所以唯一可行路径：**绕过客户端的 OAuth，自己用脚本拿 token，再把 `Authorization: Bearer <token>` 头塞进去。** 下面整套流程就是干这个的。别去点客户端里的 OAuth 登录，白折腾。

---

## 2. 一次性前置（Bootstrap）

### 2.1 需要装什么

- **Python 3**（脚本纯标准库，无第三方依赖）。检查：`python3 --version`
- **Node 18+** —— *仅当*你用 Cursor / Cline / Windsurf / ChatGPT 这类需要 `mcp-remote` 桥接的客户端时才需要。Claude Code 不需要 Node。检查：`node -v`

### 2.2 放文件 + 加权限

把这 3 个脚本放到一个你自己的目录，例如 `~/westock-mcp/`：`westock_auth.py`、`westock-headers-json.sh`、`westock-headers.sh`。

**脚本无需改动，开箱即用：**
- `westock_auth.py` 的 shebang 已是 `#!/usr/bin/env python3`（取 PATH 里的 python3，适配任何机器）；内部所有 json 文件用 `os.path.dirname(os.path.abspath(__file__))` 定位，**与所在目录无关**，放哪都能跑。
- 两个 helper 已是**自解析目录**版（`DIR="$(cd "$(dirname "$0")" && pwd)"`），不含任何绝对路径，和 `westock_auth.py` 放同一目录即可。

仅需加可执行权限：

```bash
cd ~/westock-mcp                      # 换成你自己的目录
chmod +x westock_auth.py westock-headers-json.sh westock-headers.sh
```

> 参考：两个 helper 的内容（已随包提供，无需手写）
> `westock-headers-json.sh`（给 Claude Code，输出 JSON）：
> ```bash
> #!/bin/bash
> DIR="$(cd "$(dirname "$0")" && pwd)"
> TOKEN="$(python3 "$DIR/westock_auth.py" token)"
> printf '{"Authorization": "Bearer %s"}\n' "$TOKEN"
> ```
> `westock-headers.sh`（给 mcp-remote，输出一行 header）：
> ```bash
> #!/bin/bash
> DIR="$(cd "$(dirname "$0")" && pwd)"
> echo "Authorization: Bearer $(python3 "$DIR/westock_auth.py" token)"
> ```

### 2.3 注册 + 授权 + 换 token

```bash
# ① 动态注册自己的客户端（生成 client.json）
python3 westock_auth.py register

# ② 打印授权 URL（同时保存 pending.json，内含 state）
python3 westock_auth.py url
```

**手动一步 —— 从浏览器抓授权码**（无法自动化，因为回调是 `workbuddy://...`，浏览器地址栏不显示它）：

1. 打开浏览器**开发者工具（DevTools）→ Network（网络）标签页 → 勾选「Preserve log / 保留日志」**。
2. 在同一个浏览器里打开上一步打印的授权 URL，用**自己的**腾讯自选股账号登录并授权。
3. 看到「授权成功」后，在 Network 列表里找那条通常标红的 `callback?code=...&state=...` 请求。
4. 从它的 **Request URL** 里复制 `code=` 后面的值（其 `state` 应与当前 `pending.json` 里的一致）。

拿到 code 后：

```bash
# ③ 换 token（生成 token.json）。参数可直接粘 code，也可粘整条 callback URL
python3 westock_auth.py exchange '<粘贴刚才复制的 code>'

# ④ 验证：应打印出一串 access_token
python3 westock_auth.py token
```

第 ④ 步能打印出 token 就成功了。之后 token 会在到期前 120 秒自动用 refresh_token 续期，**无需再手动授权**。

---

## 3. 各客户端接入方法

下文 `$DIR` 代表你自己放脚本的绝对目录（如 `/home/you/westock-mcp`）。**配置里一律用展开后的绝对路径**，不要用 `~`（多数客户端不展开它）。

---

### 3.1 Claude Code（推荐，原生支持，已验证可连 ✅）

Claude Code 原生支持 `headersHelper`：每次连接、以及遇到 401/403 时都会重跑你的脚本，脚本内部自动续 token —— **配一次，长期免维护**。

**方式 A（推荐）：headersHelper 自愈**

一条命令搞定（用户作用域，所有项目可用）：

```bash
claude mcp add-json --scope user westock '{
  "type": "http",
  "url": "https://stockbuddy.qq.com/cgi/cgi-bin/openai/mcp/mcp",
  "headersHelper": "/绝对路径/westock-mcp/westock-headers-json.sh"
}'
```

等价写法：直接在 `~/.claude.json` 顶层的 `mcpServers` 对象里手写：

```json
{
  "mcpServers": {
    "westock": {
      "type": "http",
      "url": "https://stockbuddy.qq.com/cgi/cgi-bin/openai/mcp/mcp",
      "headersHelper": "/绝对路径/westock-mcp/westock-headers-json.sh"
    }
  }
}
```

配置前先手动确认 helper 能出 token：

```bash
/绝对路径/westock-mcp/westock-headers-json.sh
# 应输出：{"Authorization": "Bearer <一串 token>"}
```

**方式 B（快速但会过期，不推荐长期用）：静态 header**

```bash
claude mcp add --transport http --scope user westock \
  https://stockbuddy.qq.com/cgi/cgi-bin/openai/mcp/mcp \
  --header "Authorization: Bearer $(/绝对路径/westock-mcp/westock_auth.py token)"
```
静态 token 约 100 小时后过期，过期要手动 `claude mcp remove westock -s user` 再重新 add。优先用方式 A。

**生效与验证：** 改完配置要**重开一个 Claude Code 会话**才加载（当前会话不热重连）。重开后：

```bash
claude mcp get westock    # 看 Status 是否 Connected
claude mcp list           # 确认 westock 在列
```
显示 `✔ Connected` 即成功。

---

### 3.2 Cursor / Cline / Windsurf（用 mcp-remote 桥接，需 Node 18+）

这些客户端没有 `headersHelper`，只吃 stdio 的 `{command, args}`。用 `mcp-remote` 在本地起一个 stdio↔HTTP 代理，通过 `--header-command` 每次（含 401 时）调你的 `westock-headers.sh` 取最新 token。

**要填入的 mcpServers 配置（三家通用）：**

```json
{
  "mcpServers": {
    "westock": {
      "command": "npx",
      "args": [
        "-y", "mcp-remote@0.18.3",
        "https://stockbuddy.qq.com/cgi/cgi-bin/openai/mcp/mcp",
        "--header-command", "/绝对路径/westock-mcp/westock-headers.sh",
        "--no-oauth",
        "--transport", "http-only"
      ]
    }
  }
}
```

关键点：
- `--no-oauth` **必须加**：关掉 mcp-remote 自己的 OAuth（否则会撞 `workbuddy://` 回调限制而失败），改用 header-command 提供 token。
- `--header-command` 指向你的 `westock-headers.sh`（输出一行 `Authorization: Bearer ...`，自动续期）。
- `--transport http-only`：WeStock 是 streamable-http，锁定 HTTP 省掉 SSE 探测。

**配置放哪：**

- **Cursor**：全局 `~/.cursor/mcp.json`；或项目内 `.cursor/mcp.json`；或 Settings → MCP → Add/Edit。
  > 路径为长期文档所述，本次未从官方文档重新核实；以 UI「编辑配置」打开的文件为准。
- **Cline**（已核实）：CLI 版 `~/.cline/data/settings/cline_mcp_settings.json`（可用 `CLINE_MCP_SETTINGS_PATH` 改位置）；插件版点 Cline 面板 **MCP Servers** 图标 → **Configure** → **Configure MCP Servers**。结构同上。
- **Windsurf**：推荐走 UI：Cascade → Customize / Plugins → MCP（或 Manage MCPs）→ 添加自定义 server / 编辑原始配置。传统文件 `~/.codeium/windsurf/mcp_config.json`（可能随版本变化，以 UI 打开的为准）。改完点 Refresh 重载。

**验证 & 排错：**
- 先手动确认 helper 出 token：`/绝对路径/westock-mcp/westock-headers.sh` → 应输出 `Authorization: Bearer eyJ...`
- 连不上时：① `node -v` ≥ 18；② `--header-command` 是绝对路径且脚本已 `chmod +x`；③ 试着去掉 `--transport http-only` 让它自行协商。

---

### 3.3 ChatGPT / OpenAI 风格 & 其他任意客户端（决策树）

先判断你的客户端能不能填自定义 Authorization 头：

**情况 A：客户端能加「远程/HTTP MCP」且允许自定义 Authorization 头**

取 token：`python3 $DIR/westock_auth.py token`，然后填：
- URL：`https://stockbuddy.qq.com/cgi/cgi-bin/openai/mcp/mcp`
- Transport：Streamable HTTP（有 SSE/HTTP 选项时选 HTTP）
- Header：`Authorization: Bearer <token>`

**OpenAI Responses API（`type:"mcp"`，已验证支持）** —— 用专门的 `authorization` 字段，每次请求都要带（API 不保存），建议动态取：

```bash
curl https://api.openai.com/v1/responses \
  -H "Authorization: Bearer $OPENAI_API_KEY" \
  -H "Content-Type: application/json" \
  -d "$(jq -n --arg tok "$(python3 $DIR/westock_auth.py token)" '{
        model:"gpt-5",
        tools:[{type:"mcp",server_label:"westock",
                server_url:"https://stockbuddy.qq.com/cgi/cgi-bin/openai/mcp/mcp",
                authorization:$tok, require_approval:"never"}],
        input:"列出我的自选股"}')"
```
> 静态填进去的 token 约 100 小时过期，过期需重新 `python3 $DIR/westock_auth.py token` 取新值填回。

**情况 B：客户端只支持 OAuth / 无自定义头（如 ChatGPT 应用内 Connectors UI）**

> 已验证：ChatGPT 连接器 UI 只给 OAuth / 无鉴权两类，没有自定义头输入框，走 OAuth 又会撞 `workbuddy://` 墙。

用 `mcp-remote` stdio 桥接（需 Node 18+），配置同 §3.2：

```json
{
  "mcpServers": {
    "westock": {
      "command": "npx",
      "args": [
        "-y", "mcp-remote@0.18.3",
        "https://stockbuddy.qq.com/cgi/cgi-bin/openai/mcp/mcp",
        "--header-command", "/绝对路径/westock-mcp/westock-headers.sh",
        "--no-oauth",
        "--transport", "http-only"
      ]
    }
  }
}
```
> 注意：ChatGPT 官方网页/桌面连接器 UI 本身不吃 stdio 配置（只连远程 URL）。stdio 桥接适用于任何读 `mcpServers` 配置文件的客户端（Cursor / Cline / Windsurf / Claude Desktop 等）。若你的目标就是 ChatGPT 官方连接器而它又不让填头，在当前约束下无解 —— 只能换一个支持自定义头或 stdio 的客户端。

---

## 4. token 刷新 / 失效怎么办

- **自动续期（推荐路径）：** Claude Code 的 `headersHelper` 和 mcp-remote 的 `--header-command` 每次调用 `westock_auth.py token`，脚本会在 access_token 到期前 120 秒自动用 refresh_token 换新。正常用下去**不用管**。
- **静态 token 过期：** 方式 B / 情况 A 里手填的死 token 约 100 小时后失效。重新 `python3 $DIR/westock_auth.py token` 取新值，填回客户端即可。
- **refresh_token 也失效了**（长期没用等）：重跑一次授权 —— `python3 westock_auth.py url` → 浏览器授权抓 code → `exchange '<code>'`。无需重新 `register`（client.json 还在）。
- **报 401/403：** 先手动跑 helper 脚本看是否输出 token；输出不了就按上一条重新授权。

---

## 5. 验证状态说明（哪些亲测、哪些未测）

- ✅ **已验证：** MCP 端点、OAuth/PKCE 流程、`westock_auth.py` 的 register/url/exchange/token（含自动刷新）、Claude Code 原生 `headersHelper` 接入（本机 `claude mcp get westock` 报 Connected）、OpenAI Responses API 用 `authorization` 字段、ChatGPT 连接器 UI 无自定义头、token `expires_in=360000`≈100h、`mcp-remote` 各参数语义（据官方 README）。
- ⚠️ **未亲测（端到端）：** `mcp-remote` 对 WeStock 端点的完整握手未在作者机器上跑通（各组件分别验证过，整条链路未实测）。Cursor / Windsurf 的配置文件路径为长期文档所述、本次未从官方文档重新核实（Cline 路径已核实）。遇到问题以 §3.2 的排错步骤为主。

---

**一句话给对方：** 把这 3 个脚本 + 本 README 发给他，**别发 client.json / token.json / pending.json**；让他按 §2 自己注册授权，再按 §3 接入他自己的客户端。