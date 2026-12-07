---
name: suno-cli
description: >-
  Generate, cover, inspect, and manage Suno songs from the terminal using `suno-mcp` / `suno-cli`
  without loading 40+ Suno MCP tools into agent context. Use when the user asks to generate music,
  create a cover/remix, check Suno credits, or wait for Suno tracks.
---

# Suno CLI (`suno-mcp`)

Use `suno-mcp` (or `suno-cli`) via shell commands instead of enabling the always-on Suno MCP server.

## 1. Auth & Usage Check
- Check credits and allowed models before generating:
  ```bash
  suno-mcp usage
  ```
- If it reports not logged in or token expired, ask the user to run once in their terminal:
  ```bash
  suno-mcp login
  ```

## 2. Generate & Cover
- **Simple / custom generation** (`audio-create`):
  ```bash
  suno-mcp create --title "Title" --style "indie pop, acoustic" --lyrics "..." --wait
  ```
- **Cover / remix an existing clip** (`audio-covers-create`):
  ```bash
  suno-mcp cover <clip-id> --style "guzheng, cinematic rock" --variety 0 --audio-influence 0.68 --style-influence 0.82 --wait
  ```
- **Wait for clip IDs**:
  ```bash
  suno-mcp wait <clip-id-1> <clip-id-2> --until complete
  ```

## 3. Inspect Any Suno MCP Tool
- List all 40+ remote tools: `suno-mcp tools` (filter with `--search <keyword>`)
- Inspect parameters of any tool: `suno-mcp schema audio-edit`
- Call any tool directly: `suno-mcp call audio-edit --json '{"id": "...", "title": "..."}'`
