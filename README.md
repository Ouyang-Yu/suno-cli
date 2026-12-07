# suno-cli (`suno-mcp`)

[English](#english) | [中文](#中文)

---

## English

Zero-dependency Python 3.10+ CLI client for **Suno's official MCP Streamable HTTP API** (`https://api.suno.com/mcp`) with built-in **OAuth 2.1 (RFC 9728 / RFC 8414 + Dynamic Client Registration + PKCE)** and automatic `refresh_token` renewal.

### Why `suno-cli`?

Connecting Suno's remote MCP server directly to an AI coding agent injects **40+ tool schemas** into every single conversation turn. `suno-cli` lets you disable the always-on Suno MCP server (`"disabled": true`) and invoke Suno on demand from the terminal (`suno-mcp` / `suno-cli`) — **zero context overhead** when you are not making music.

### Installation

#### 1. One-Line Installer (macOS / Linux)
```bash
curl -fsSL https://raw.githubusercontent.com/Ouyang-Yu/suno-cli/main/install.sh | bash
```

#### 2. One-Line Installer (Windows PowerShell)
```powershell
irm https://raw.githubusercontent.com/Ouyang-Yu/suno-cli/main/install.ps1 | iex
```

#### 3. `uv` / `uvx`
```bash
# Install globally
uv tool install git+https://github.com/Ouyang-Yu/suno-cli

# Or run without installing
uvx --from git+https://github.com/Ouyang-Yu/suno-cli suno-mcp --help
```

#### 4. `pipx`
```bash
pipx install git+https://github.com/Ouyang-Yu/suno-cli
```

#### 5. `pip`
```bash
pip install git+https://github.com/Ouyang-Yu/suno-cli
```

#### 6. Homebrew (macOS / Linux)
```bash
brew tap Ouyang-Yu/suno-cli https://github.com/Ouyang-Yu/suno-cli
brew install suno-cli
```

#### 7. Direct Single-File Download
```bash
curl -fsSL https://raw.githubusercontent.com/Ouyang-Yu/suno-cli/main/src/suno_mcp/cli.py -o ~/.local/bin/suno-mcp
chmod +x ~/.local/bin/suno-mcp
```

#### 8. AI Agent Skill (Claude Code / Antigravity / Codex)
```bash
npx skills add Ouyang-Yu/suno-cli
```

### Quick Start

```bash
# 1. One-time OAuth 2.1 PKCE login in your browser
suno-mcp login

# 2. Check plan, credits, and allowed models
suno-mcp usage

# 3. Generate a song and wait until complete
suno-mcp create --title "Midnight Rain" --style "lo-fi jazz, warm piano" --instrumental --wait

# 4. Cover / remix an existing clip
suno-mcp cover <clip-id> --style "acoustic folk" --variety 0 --audio-influence 0.7 --style-influence 0.85 --wait

# 5. Discover & call any of the 40+ Suno MCP tools
suno-mcp tools --search audio
suno-mcp schema audio-edit
suno-mcp call audio-edit --json '{"id": "<clip-id>", "title": "New Title"}'
```

### Credentials & Security
- Tokens are stored locally at `~/.config/suno-mcp/auth.json` (or `$SUNO_MCP_AUTH_FILE`) with `0600` file permissions.
- Expired access tokens are refreshed automatically via `refresh_token`.
- Run `suno-mcp logout` anytime to remove local credentials.

---

## 中文

零依赖的 Python 3.10+ 命令行工具，直连 **Suno 官方 MCP Streamable HTTP 接口**（`https://api.suno.com/mcp`），内置标准 **OAuth 2.1（动态客户端注册 DCR + PKCE）** 与 `refresh_token` 自动续期。

### 为什么要做这个工具？

如果直接在 AI Agent 中常驻挂载 Suno MCP，每次对话都会把 **40 多个工具定义**塞进上下文，白白消耗 Token 且容易干扰工具路由。使用 `suno-cli` 后，可以在 `mcp_config.json` 中把 `suno` 设为 `"disabled": true`，需要做歌时再由 Agent 通过命令行按需调用 `suno-mcp`，**平时 0 上下文占用**。

### 安装方式

#### 1. 一键脚本（macOS / Linux）
```bash
curl -fsSL https://raw.githubusercontent.com/Ouyang-Yu/suno-cli/main/install.sh | bash
```

#### 2. 一键脚本（Windows PowerShell）
```powershell
irm https://raw.githubusercontent.com/Ouyang-Yu/suno-cli/main/install.ps1 | iex
```

#### 3. `uv` / `uvx`
```bash
# 全局安装
uv tool install git+https://github.com/Ouyang-Yu/suno-cli

# 或免安装直接运行
uvx --from git+https://github.com/Ouyang-Yu/suno-cli suno-mcp --help
```

#### 4. `pipx` / `pip`
```bash
pipx install git+https://github.com/Ouyang-Yu/suno-cli
# 或
pip install git+https://github.com/Ouyang-Yu/suno-cli
```

#### 5. Homebrew（macOS / Linux）
```bash
brew tap Ouyang-Yu/suno-cli https://github.com/Ouyang-Yu/suno-cli
brew install suno-cli
```

#### 6. 单文件直接下载（无需包管理器）
```bash
curl -fsSL https://raw.githubusercontent.com/Ouyang-Yu/suno-cli/main/src/suno_mcp/cli.py -o ~/.local/bin/suno-mcp
chmod +x ~/.local/bin/suno-mcp
```

#### 7. 安装为 AI Agent Skill
```bash
npx skills add Ouyang-Yu/suno-cli
```

### 快速上手

```bash
# 1. 浏览器完成一次 OAuth 授权
suno-mcp login

# 2. 查看剩余积分与可用模型
suno-mcp usage

# 3. 文生歌并自动等待完成
suno-mcp create --title "夜雨" --style "lo-fi jazz, warm piano" --instrumental --wait

# 4. 翻唱 / 改编已有歌曲
suno-mcp cover <clip-id> --style "acoustic folk" --variety 0 --audio-influence 0.7 --style-influence 0.85 --wait

# 5. 查看或调用任意 Suno MCP 工具
suno-mcp tools --search audio
suno-mcp schema audio-edit
suno-mcp call audio-edit --json '{"id": "<clip-id>", "title": "新标题"}'
```

### 凭据与安全
- 授权凭据仅保存在本地 `~/.config/suno-mcp/auth.json`（可通过 `SUNO_MCP_AUTH_FILE` 自定义路径），POSIX 权限为 `0600`。
- Token 过期自动刷新；随时可执行 `suno-mcp logout` 清除本地凭据。
