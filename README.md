# DemoBox

**English** · [简体中文](README.zh-CN.md)

Small, self-contained browser demos of AI services, built for live customer and internal demos. Each demo shows one service's distinctive behavior on a single localhost page, and a hub starts, stops, and opens them all from one place.

Fill in a key, run `./start.sh`, open the page.

## Demos

| Demo | What it shows | Port |
|---|---|---|
| [GPT-Live](gpt-live/) | Full-duplex voice on Azure OpenAI: talk over the model while it speaks, and watch it delegate reasoning and tool calls to a backend model on a live three-lane timeline | 3000 |
| [Decision models](decision/) | The same input and typed questions (yes/no, choice, score) sent to Microsoft-Decision-1.1, the GPT Decisions API, and Jev; answers, probabilities, agreement, and latency side by side | 3001 |
| [Image models](images/) | One prompt to GPT-Image-2.5 Flare and Sunburst, MAI-Image-2.7 and 2.6 and their Flash versions; time to image, an instruction-following checklist (by hand or a blind judge model), quality, and cost | 3002 |
| [Web IQ](webiq/) | One query to Microsoft Web IQ and six other search APIs (Google via SerpApi, Tavily, Exa, Brave, Perplexity, Parallel); latency, blind-judged relevance, freshness, content returned, and cost | 3003 |

Each demo's README has its setup, a "What to show" script, settings, and troubleshooting.

## Quick start

Requires **Python 3.10+** and, ideally, [uv](https://docs.astral.sh/uv/). The servers are FastAPI apps; `uv run` creates `.venv` and installs the dependencies (FastAPI, uvicorn, httpx, websockets) the first time. Without uv, run `python3 -m pip install -e .` once.

```bash
git clone <this repo> demobox && cd demobox

# Give each demo you want to run its own .env, then fill in the keys
cp webiq/.env.example webiq/.env

./start.sh --open          # hub on http://localhost:8000, opened in the browser
```

Other ways to start:

```bash
./start.sh                 # hub only; start demos from the page
./start.sh --all --open    # hub + every demo at once, and open the hub
uv run hub/server.py       # the hub without the launcher's checks
cd webiq && uv run server.py   # any demo on its own
```

The hub shows each demo as **Running**, **Running · needs setup** (started, but keys are missing), or **Stopped**. Stopping takes up to a few seconds while open connections close. A demo with only some providers configured still runs; the rest show as *not configured*. The pages work in English and Chinese.

## Configuration

Every demo reads its own `.env` (see its `.env.example` for every setting). Endpoints can be pasted as the portal shows them: an Azure resource endpoint, a Foundry project URL, or a full path. Azure hosts get `api-key` or `Bearer` auth picked automatically, with an `*_AUTH_HEADER` override.

Keys stay on the server. The browser only talks to `localhost`; each demo's server calls the service and never returns keys to the page. `.env` files are git-ignored. Commit `.env.example`, never `.env`.

The hub and demos bind only to loopback. They reject non-local Host headers and cross-origin HTTP/WebSocket requests; JSON APIs require `Content-Type: application/json`. Hub embedding and local command-line calls still work. Direct LAN access is not supported.

Service requests are sent once, so a lost response cannot silently repeat a billable operation. Only the decision demo's keyless connection warm-up opts into one stale-connection retry. **Stop**, or closing the page, cancels the run on the server too: nothing more is sent, though a request already on its way may still be billed.

The pages load their fonts from this machine, so they open on networks where Google Fonts is slow or blocked.

## Layout

```
demobox/
├── start.sh        launcher with a Python check (--all, --open)
├── pyproject.toml  dependencies for every server
├── demos.json      registry the hub reads
├── src/demokit/    shared server code: .env settings, FastAPI skeleton, timed calls to the services
├── hub/            launcher UI on port 8000
├── gpt-live/       each demo: server.py, public/, .env.example, README.md
├── decision/
├── images/
└── webiq/
```

## Tests

Tests cover local HTTP/WebSocket access controls, stopping a run, transport retry safety, hub status, answer matching, and Web IQ relevance scoring. They use mocks and a loopback server, so they need no keys or external network:

```bash
uv run pytest
```

## Contributing

[AGENTS.md](AGENTS.md) has the conventions (FastAPI servers with a static page and no build step, the shared `demokit`, the required `/api/config` route, the shared look), the steps for adding a demo, and the checks to run before calling a change done.
