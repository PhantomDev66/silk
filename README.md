<div align="center">
  <img src="https://github.githubassets.com/images/modules/logos_page/GitHub-Mark.png" width="80" height="80" alt="Silk Logo" style="display:none;">
  <h1>🕸️ Silk</h1>
  <p><b>The Web, without the browser.</b></p>
  <p><i>A TLS-native web client and extraction engine engineered specifically for AI Agents.</i></p>

  [![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)]()
  [![MCP Compatible](https://img.shields.io/badge/MCP-compatible-green.svg)]()
  [![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)]()
  
  [**Read in Spanish (Español)**](README.es.md)
</div>

---

## 🚫 The Problem

If you're building an AI agent that needs to read the web, you have two options today:

**Option A — `requests` or `httpx`**  
Fast, lightweight. Blocked by Cloudflare on the first try. Can't handle modern web defenses.

**Option B — Launch a Headless Browser (Playwright/Puppeteer)**  
Reliable, but terrible for automation at scale. It requires 300MB of Chromium, 2-3 seconds of startup latency per request, massive RAM consumption, and a server bill that scales horribly.

**There is no Option C.**  
*Until now.*

---

## ✨ Enter Silk

Silk is a web client that behaves exactly like a real browser at the network level (perfect TLS fingerprinting, HTTP/2 negotiation, valid header ordering, session management) **without launching a single browser process.** 

By staying entirely at the TLS level, Silk gives you **a 90% bypass rate** on modern anti-bot infrastructure, executing in **< 0.5s** per request, and returning pristine, noise-free Markdown optimized for Large Language Models.

### Why you'll love it:
- 🚀 **Zero Bloat:** Installs in seconds. No Chromium binaries. 
- 🥷 **Invisble:** Impersonates modern Chrome, Firefox, and Safari at the cryptographic TLS layer.
- 🧹 **LLM-Ready:** Automatically strips ads, navbars, and cookie banners, extracting only the raw content as clean Markdown.
- 🤖 **MCP Native:** Ships with a built-in Model Context Protocol server. Plug it instantly into Claude Code, Cursor, or Windsurf.
- 📜 **YAML Flow Engine:** Write complex login, navigation, and extraction pipelines using simple YAML files.

---

## 📦 Installation

```bash
pip install silk-web
```

---

## 🚀 Quickstart

### 1. Give your AI Agent superpowers (MCP Server)

Silk acts as a bridge between your local AI and the real web. Start the MCP server:

```bash
# For local agents (stdio transport)
silk serve

# For remote orchestration (SSE transport)
silk serve --transport sse --port 3000
```
*Your agent instantly gains tools like `web_session`, `web_crawl`, `web_search`, and `web_fetch`.*

### 2. Powerful CLI

Run massive automations directly from your terminal:

```bash
# Fetch and convert any page to clean Markdown
silk fetch https://news.ycombinator.com

# Deep-crawl a domain for an AI knowledge base
silk crawl https://docs.example.com --max-pages 50

# Execute an automated extraction Flow
silk run my_flow.yaml
```

### 3. As a Python Library

```python
import asyncio
import silk

async def main():
    # Fetch a protected site effortlessly
    page = await silk.fetch("https://example.com", profile="chrome_linux")
    
    # page.markdown contains ultra-clean, LLM-ready text
    print(page.markdown)

if __name__ == "__main__":
    asyncio.run(main())
```

---

## ⚙️ Declarative YAML Flows (v0.2)

Don't write brittle scraping scripts. Silk features a native YAML engine to handle complex multi-step sessions:

```yaml
name: Extract Pricing
context: chrome_macos
steps:
  - fetch: "https://saas-startup.com"
  - assert:
      - contains: "Sign Up"
  - fetch: "https://saas-startup.com/pricing"
  - extract: "div.pricing-table"
```
```bash
silk run extract_pricing.yaml
```

---

## 🛡️ Benchmark & Bypass Rates

Silk currently achieves a **90% success rate** bypassing standard Cloudflare, Datadome, and Akamai TLS-fingerprinting checks natively. 

*(Note: Sites enforcing strict JS-execution challenges like Cloudflare Turnstile or PerimeterX require an actual V8 engine and are purposely excluded from Silk's design philosophy to keep the library blazingly fast).*

---

## ⚠️ Disclaimer

Silk is developed for **educational and research purposes only**. The authors and contributors are not responsible for any misuse of this tool, including but not limited to unauthorized data extraction, violating Terms of Service, or any other malicious activities. Use responsibly and respect the target servers.

---

## 📄 License

Silk is released under the MIT License. Built for the next generation of autonomous AI.
