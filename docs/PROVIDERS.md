# AI providers

ATHENA talks to models through adapters, never directly from feature code. This
document records what each provider needs, how routing works, and what was
verified on this deployment.

## Configuration summary

| Provider | Key variable | Base URL | State here |
| --- | --- | --- | --- |
| OpenCode Go | `OPENCODE_API_KEY` | `https://opencode.ai/inference/go/v1` | **configured**, primary |
| OpenAI | `OPENAI_API_KEY` | `https://api.openai.com/v1` | not configured |
| Anthropic | `ANTHROPIC_API_KEY` | `https://api.anthropic.com/v1` | not configured |
| Google Gemini | `GOOGLE_API_KEY` | Google endpoint | not configured |
| DeepSeek (direct) | `DEEPSEEK_API_KEY` | `https://api.deepseek.com/v1` | not configured |
| Ollama (self-hosted) | `OLLAMA_BASE_URL` | your host | not configured |
| Offline engine | none | in-process | always available |

`AI_PROVIDER_ORDER` decides the fallback order. The offline engine is the last
resort and marks every job it serves as `degraded`.

## OpenCode Go specifics

Three things are non-negotiable on this gateway, and each produced a real failure
during setup before it was handled:

1. **A client-specific `User-Agent`.** The gateway sits behind Cloudflare, which
   rejects generic HTTP-library agents with `403` and error code `1010`. ATHENA
   sends `athena/1.0` (`OPENCODE_USER_AGENT`).
2. **A stable `x-opencode-session` per conversation.** Without it the gateway
   answers `400 MissingSessionID`. ATHENA generates one UUID per AI job, which is
   one conversation.
3. **A token budget large enough for reasoning.** `deepseek-v4.1-flash` is a
   reasoning model: hidden deliberation is billed from the same `max_tokens`
   allowance. A 2400-token budget returned `finish_reason: length` with truncated
   JSON. ATHENA now requests 9000 tokens for lesson generation, asks for
   `reasoning_effort: "low"` where supported, and **escalates the budget and
   retries** when a provider reports `truncated` or `empty_content`.

Embeddings use a different path on the same key:
`https://opencode.ai/inference/go/openai/v1/embeddings` with
`text-embedding-3-small` (1536 dimensions). Embedding endpoints do not require the
session header.

### Switching to embeddings changes the vector space

Chunk rows record the provider that produced them (`lesson_chunks.embedding_model`)
and retrieval only compares vectors from the same provider. After changing
embedding provider, re-index:

```bash
.venv/Scripts/python scripts/reindex_embeddings.py
```

### Usage and entitlement

`GET https://opencode.ai/inference/go/v1/usage` returns the rolling (5-hour),
weekly and monthly meters. Use it to watch headroom rather than discovering a
limit from a failed job.

Response codes worth knowing:

| Code | Meaning | What ATHENA does |
| --- | --- | --- |
| 402 | No pay-as-you-go balance for this model tier | Not retryable; falls through the chain, then degrades |
| 429 | Free-model or allowance limit reached | Retried, then falls through |
| 403 `1010` | Blocked by edge rules (user agent) | Not retryable — a configuration bug |
| 400 `MissingSessionID` | Session header absent | Not retryable — a configuration bug |

## ⚠ Intended use

OpenCode Go is sold for **coding agents** and its documentation says traffic is
monitored for abuse. Wiring it in here is appropriate for development and
demonstration. For production learner traffic, use a provider whose terms cover
education workloads — a direct OpenAI/Anthropic/Gemini/DeepSeek key, or
self-hosted Ollama if school policy requires processing to stay on-site. The
adapter boundary means this is an environment change, not a code change.

## Privacy notes per provider

| Provider | Privacy tier | Data handling |
| --- | --- | --- |
| OpenCode Go → DeepSeek V4.1 Flash | external | 0-day retention under the current ZDR agreement (documented by OpenCode, renewable monthly) |
| OpenAI / Anthropic / Google | external | provider retention terms apply |
| Ollama | local | never leaves the host |
| Offline engine | local | in-process, no network |

Regardless of provider, ATHENA redacts direct identifiers (`email`, `full_name`,
`guardian_email`, `hashed_password`) from every AI job payload before it is sent
or persisted. Requests marked `privacy_local_only` are restricted to local
providers.

## Adding a provider

1. Add the settings fields in `app/core/config.py`.
2. Add a branch in `build_provider_chain()` returning an adapter instance
   (`OpenAIChatProvider` covers anything OpenAI-compatible).
3. Add it to `provider_inventory()` so the admin UI reports it honestly.
4. Add a contract test in `tests/test_providers.py` for any header or payload
   requirement — that is where the OpenCode rules are pinned.
