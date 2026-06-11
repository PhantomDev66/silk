<div align="center">
  <img src="https://github.githubassets.com/images/modules/logos_page/GitHub-Mark.png" width="80" height="80" alt="Silk Logo" style="display:none;">
  <h1>🕸️ Silk</h1>
  <p><b>La Web, sin el navegador.</b></p>
  <p><i>Un cliente web nativo-TLS y motor de extracción diseñado específicamente para Agentes de IA.</i></p>

  [![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)]()
  [![MCP Compatible](https://img.shields.io/badge/MCP-compatible-green.svg)]()
  [![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)]()
  
  [**Read in English**](README.md)
</div>

---

## 🚫 El Problema

Si estás construyendo un agente de IA que necesita leer información de internet, hoy en día solo tienes dos opciones:

**Opción A — `requests` o `httpx`**  
Rápido y ligero. Pero Cloudflare te bloqueará en el primer intento. No puede lidiar con las defensas web modernas.

**Opción B — Lanzar un Navegador Headless (Playwright/Puppeteer)**  
Confiable, pero terrible para automatizar a escala. Requiere descargar 300MB de Chromium, tiene una latencia de 2 a 3 segundos de arranque por petición, un consumo masivo de RAM, y tu factura de servidores escalará horriblemente.

**No existe la Opción C.**  
*Hasta ahora.*

---

## ✨ Conoce Silk

Silk es un cliente web que se comporta exactamente como un navegador real a nivel de red (fingerprinting TLS perfecto, negociación HTTP/2, orden de cabeceras válido, manejo de sesiones) **sin necesidad de lanzar un solo proceso de navegador.** 

Al mantenerse puramente a nivel de la capa TLS, Silk te brinda **una tasa de éxito del 90%** evadiendo la infraestructura anti-bot moderna, ejecutándose en **< 0.5s** por petición, y retornando un Markdown prístino y libre de ruido optimizado específicamente para Modelos de Lenguaje Grandes (LLMs).

### Por qué te encantará:
- 🚀 **Cero Peso Extra:** Se instala en segundos. Sin binarios de Chromium.
- 🥷 **Invisible:** Falsifica la identidad de Chrome, Firefox y Safari modernos directamente en la capa criptográfica TLS.
- 🧹 **Listo para LLMs:** Elimina automáticamente anuncios, barras de navegación y banners de cookies, extrayendo únicamente el contenido en Markdown limpio.
- 🤖 **Nativo en MCP:** Incluye un servidor Model Context Protocol integrado. Conéctalo al instante en Claude Code, Cursor o Windsurf.
- 📜 **Motor de Flujos YAML:** Escribe pipelines complejos de login, navegación y extracción usando simples archivos YAML.

---

## 📦 Instalación

```bash
pip install silk-web
```

---

## 🚀 Inicio Rápido

### 1. Dale superpoderes a tu Agente IA (Servidor MCP)

Silk actúa como un puente entre tu IA local y la web real. Inicia el servidor MCP:

```bash
# Para agentes locales (transporte stdio)
silk serve

# Para orquestación remota (transporte SSE)
silk serve --transport sse --port 3000
```
*Tu agente obtendrá acceso instantáneo a herramientas como `web_session`, `web_crawl`, `web_search` y `web_fetch`.*

### 2. CLI Poderoso

Ejecuta automatizaciones masivas directamente desde tu terminal:

```bash
# Obtén cualquier página y conviértela a Markdown limpio
silk fetch https://news.ycombinator.com

# Rastrea (crawl) un dominio completo para alimentar una base de conocimiento IA
silk crawl https://docs.example.com --max-pages 50

# Ejecuta un Flujo de extracción automatizado
silk run mi_flujo.yaml
```

### 3. Como una Librería de Python

```python
import asyncio
import silk

async def main():
    # Accede a un sitio protegido sin esfuerzo
    page = await silk.fetch("https://example.com", profile="chrome_linux")
    
    # page.markdown contiene texto ultra limpio y listo para LLMs
    print(page.markdown)

if __name__ == "__main__":
    asyncio.run(main())
```

---

## ⚙️ Flujos Declarativos en YAML (v0.2)

No escribas scripts de scraping frágiles. Silk incluye un motor YAML nativo para manejar sesiones multi-paso complejas:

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

## 🛡️ Benchmarks y Tasa de Evasión

Actualmente, Silk alcanza un **90% de éxito** evadiendo nativamente los bloqueos estándar de huella TLS de Cloudflare, Datadome y Akamai. 

*(Nota: Los sitios que imponen desafíos estrictos de ejecución de JavaScript, como Cloudflare Turnstile o PerimeterX, requieren un motor V8 real y han sido excluidos deliberadamente de la filosofía de diseño de Silk para mantener la librería increíblemente rápida y ligera).*

---

## ⚠️ Aviso Legal

Silk ha sido desarrollado **exclusivamente con fines educativos y de investigación**. Los autores y colaboradores no se hacen responsables por el mal uso de esta herramienta, incluyendo, entre otros, la extracción de datos no autorizada, la violación de Términos de Servicio o cualquier otra actividad maliciosa. Úsala de forma responsable y respeta los servidores objetivo.

---

## 📄 Licencia

Silk está publicado bajo la Licencia MIT. Construido para la próxima generación de IA autónoma.
