# GPT-Live demo

A browser demo for **GPT-Live (`gpt-live-1.1`)**, OpenAI's full-duplex voice model, running on Azure OpenAI / Microsoft Foundry.
GPT-Live listens and speaks at the same time and hands reasoning and tool calls to a backend model (Responses delegation).
The page makes both visible on a live three-lane timeline: **You**, **GPT-Live**, and **Backend**.

## Run it

1. Open `.env` and fill in the two required values:
   ```
   BASE_URL=https://<your-resource>.openai.azure.com
   API_KEY=<key from Azure portal → Keys and Endpoint>
   ```
2. Start the server (Python 3.10+; `uv run` installs the dependencies the first time):
   ```
   uv run server.py
   ```
3. Open **http://localhost:3000** in Chrome or Edge, allow the microphone, and press **Start conversation**.

The key stays in the server process. The browser only talks to `localhost`.

### Azure prerequisites

- A deployment of **`gpt-live-1.1`** in the resource. If you named it something else, set `GPT_LIVE_MODEL`.
  An existing `gpt-live-1` deployment works too, but OpenAI shuts that model down on June 1, 2027. Compared with it, 1.1 transcribes more accurately and keeps a steadier accent and voice across languages; the API and the price are the same.
- A backend model deployment in the **same resource** for delegation. The default is `DELEGATION_MODEL=gpt-5.5`; change it to your deployment name.
  Leave it empty to run GPT-Live alone, without tools.
- The server normalizes `BASE_URL` to `https://<resource>.openai.azure.com/openai/v1`, so you can paste the endpoint from the portal as-is.

## What to show

- **Switch languages mid-call.** Ask in English, then carry on in Chinese. 1.1 is meant to hold the same voice and accent across languages; check the transcript too.
- **Talk over it.** Interrupt mid-sentence, or think out loud with long pauses. Both lanes light up at once, and GPT-Live doesn't jump into your pauses.
- **Delegation and tools.** Ask "What's the weather in Shanghai right now?" or "上海现在几点？". A green block appears in the Backend lane while the backend model calls `get_weather` / `get_current_time`. The calls run in the browser (live data from Open-Meteo) and their results flow back to the voice.
- **Context mid-call.** Under *Add context mid-call*, send something like "The caller is a Gold member" as *Know it quietly*, then ask about upgrades.
  - *Say it aloud* uses `session.commentary.append`.
  - *Follow it as an instruction* uses `session.instructions.append`.
- **Event log.** Open it to show the raw protocol (audio chunks are counted, not printed).

## Connections

| | WebRTC (default) | WebSocket relay |
|---|---|---|
| Path | Browser ⇄ Azure media directly. The server only relays the SDP offer to `POST {BASE_URL}/live/sessions` | Browser ⇄ this server ⇄ `wss://…/openai/v1/live/sessions` |
| Audio | Opus over media tracks, browser echo cancellation | PCM16 24 kHz, base64 `session.input_audio.append` / `session.output_audio.delta` |
| Events | `oai-events` data channel | Same socket |
| Use when | Normal demos, laptop speakers | WebRTC is blocked on the network, or you want to show the raw audio protocol |

With the WebSocket relay, use headphones so GPT-Live doesn't hear itself.

## Settings (`.env`)

| Variable | Default | Notes |
|---|---|---|
| `BASE_URL` | — | Required. Azure resource endpoint, or `https://api.openai.com/v1` for OpenAI. |
| `API_KEY` | — | Required. |
| `GPT_LIVE_MODEL` | `gpt-live-1.1` | Deployment name. |
| `GPT_LIVE_VOICE` | `marin` | Default voice: an API name from `public/voices.js`, or a custom voice. You can also pick one in the UI, where they are grouped by language. A voice's language is its native accent, not a limit. |
| `DELEGATION_MODEL` | `gpt-5.5` | Backend deployment. Leave empty to disable delegation. |
| `DELEGATION_REASONING_EFFORT` | `low` | Leave empty for models without reasoning. |
| `ENABLE_WEB_SEARCH` | `false` | Adds the hosted `web_search` tool to the backend, if your resource supports it. |
| `AUTH_HEADER` | `auto` | `api-key` for `*.azure.com`, `Bearer` otherwise. Override with `api-key` or `bearer`. |
| `PORT` | `3000` | |
| `DEBUG` | `false` | Prints every non-audio event in the server console. |

## Troubleshooting

- **401 / 403**: wrong key, or the wrong header for your gateway. Try `AUTH_HEADER=bearer` (or `api-key`).
- **404**: `BASE_URL` is wrong, or `gpt-live-1.1` isn't deployed in that resource or region.
- **Error mentioning a model or deployment at start**: `DELEGATION_MODEL` must match a deployment in the same resource.
- **Voice rejected**: pick `marin`, the default. The picker lists the voices in OpenAI's guide; all 29 worked with `gpt-live-1.1` on Azure in December 2026, but another resource or model may offer fewer. Edit the list in `public/voices.js`.
- **Mic blocked**: open the page on `localhost` and allow microphone access. The demo accepts local connections only; direct LAN access is not supported.
- **WebRTC fails on corporate Wi-Fi**: switch *Connection* to *WebSocket relay*.

## Files

```
server.py            config, POST /api/session (WebRTC), WS /live (relay)
public/index.html    page
public/app.js        session client, timeline, transcripts, delegation + tools
public/voices.js     voices in the picker, with language, accent, and tone
public/pcm-capture.js  AudioWorklet: mic → PCM16 24 kHz
public/styles.css
```

Protocol references: [Use GPT-Live (Microsoft Foundry)](https://learn.microsoft.com/en-us/azure/foundry/openai/how-to/gpt-live) · [GPT-Live event reference](https://learn.microsoft.com/en-us/azure/foundry/openai/gpt-live-reference) · [Delegation and tools](https://developers.openai.com/api/docs/guides/live-delegation)
