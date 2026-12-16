import json
import logging
from dataclasses import dataclass
from typing import Any, AsyncIterator, Dict, List, Optional, Tuple

import httpx

from app.config import settings

logger = logging.getLogger("knowly_ai.ai_provider")

SUPPORTED_PROVIDERS = ("openai", "gemini", "ollama")

BUILTIN_PROVIDER_MODELS: Dict[str, List[Dict[str, str]]] = {
    "openai": [
        {
            "model": "gpt-4o-mini",
            "label": "GPT-4o Mini",
            "description": "Fast, cost-efficient model for grounded document Q&A.",
        },
        {
            "model": "gpt-4o",
            "label": "GPT-4o",
            "description": "High-reasoning flagship multimodal model for complex analysis.",
        },
        {
            "model": "gpt-4.1-mini",
            "label": "GPT-4.1 Mini",
            "description": "Balanced speed and precision for structured synthesis.",
        },
    ],
    "gemini": [
        {
            "model": "gemini-2.5-flash",
            "label": "Gemini 2.5 Flash",
            "description": "Low-latency Gemini model suited for large document contexts.",
        },
        {
            "model": "gemini-2.5-pro",
            "label": "Gemini 2.5 Pro",
            "description": "Deep reasoning Gemini model for technical and multi-doc synthesis.",
        },
        {
            "model": "gemini-2.0-flash",
            "label": "Gemini 2.0 Flash",
            "description": "Responsive streaming Gemini model for everyday chat.",
        },
    ],
    "ollama": [
        {
            "model": "llama3.2",
            "label": "Llama 3.2 (Local)",
            "description": "Private self-hosted Ollama model for offline / local inference.",
        },
        {
            "model": "qwen2.5",
            "label": "Qwen 2.5 (Local)",
            "description": "Strong local coding and reasoning model via Ollama.",
        },
        {
            "model": "mistral",
            "label": "Mistral (Local)",
            "description": "Lightweight local model via Ollama.",
        },
    ],
}


@dataclass
class CompletionResult:
    content: str
    model: str
    provider: str
    fallback_used: bool = False
    fallback_reason: Optional[str] = None


class AIProviderError(Exception):
    """Raised when an external LLM or embedding provider call fails."""


class AIProviderNotConfiguredError(AIProviderError):
    """Raised when the configured LLM or embedding provider lacks required credentials."""


class InvalidModelSelectionError(AIProviderError):
    """Raised when a requested runtime provider or model selection is invalid."""


def _normalize_vector_dimension(vector: List[float], target_dim: int) -> List[float]:
    if len(vector) == target_dim:
        return [float(v) for v in vector]
    if len(vector) > target_dim:
        return [float(v) for v in vector[:target_dim]]
    return [float(v) for v in vector] + [0.0] * (target_dim - len(vector))


def _resolve_llm_credentials(provider: str) -> Tuple[str, str]:
    """Return (api_key, base_url) for a target LLM provider."""
    norm = provider.strip().lower()
    primary_provider = settings.llm_provider.strip().lower()

    if norm == "openai":
        api_key = settings.llm_api_key.strip() if primary_provider == "openai" else ""
        base_url = (
            settings.llm_base_url.rstrip("/")
            if primary_provider == "openai" and settings.llm_base_url.strip()
            else "https://api.openai.com/v1"
        )
        return api_key, base_url

    if norm == "gemini":
        api_key = settings.gemini_api_key.strip() or (
            settings.llm_api_key.strip() if primary_provider == "gemini" else ""
        )
        if primary_provider == "gemini" and "generativelanguage.googleapis.com" in settings.llm_base_url:
            base_url = settings.llm_base_url.rstrip("/")
        else:
            base_url = settings.gemini_base_url.rstrip("/")
        return api_key, base_url

    if norm == "ollama":
        if (
            primary_provider == "ollama"
            and settings.llm_base_url.strip()
            and "api.openai.com" not in settings.llm_base_url
        ):
            base_url = settings.llm_base_url.rstrip("/")
        else:
            base_url = settings.ollama_base_url.rstrip("/")
        return "", base_url

    raise InvalidModelSelectionError(
        f"Unsupported LLM provider '{provider}'. Expected one of: {', '.join(SUPPORTED_PROVIDERS)}."
    )


def is_provider_configured(provider: str) -> bool:
    norm = provider.strip().lower()
    if norm not in SUPPORTED_PROVIDERS:
        return False
    if norm == "ollama":
        _, base_url = _resolve_llm_credentials("ollama")
        return bool(base_url)
    api_key, _ = _resolve_llm_credentials(norm)
    return bool(api_key)


def validate_model_selection(
    provider: Optional[str] = None,
    model: Optional[str] = None,
) -> Tuple[str, str]:
    """Validate and resolve the target (provider, model) pair."""
    default_provider = settings.llm_provider.strip().lower()
    default_model = settings.llm_model.strip()

    chosen_provider = provider.strip().lower() if provider and provider.strip() else default_provider
    if chosen_provider not in SUPPORTED_PROVIDERS:
        raise InvalidModelSelectionError(
            f"Unsupported provider '{chosen_provider}'. Expected openai, gemini, or ollama."
        )

    if model and ":" in model and not provider:
        prefix, remainder = model.split(":", 1)
        if prefix.strip().lower() in SUPPORTED_PROVIDERS and remainder.strip():
            chosen_provider = prefix.strip().lower()
            model = remainder.strip()

    chosen_model = (
        model.strip()
        if model and model.strip()
        else (
            default_model
            if chosen_provider == default_provider
            else BUILTIN_PROVIDER_MODELS[chosen_provider][0]["model"]
        )
    )

    is_override = chosen_provider != default_provider or chosen_model != default_model
    if is_override and not settings.allow_runtime_model_selection:
        raise InvalidModelSelectionError(
            "Runtime model selection is disabled by server configuration."
        )

    return chosen_provider, chosen_model


def get_model_catalog() -> Dict[str, Any]:
    """Build the full catalog of supported AI providers and selectable models."""
    default_provider = settings.llm_provider.strip().lower()
    default_model = settings.llm_model.strip()

    entries: List[Dict[str, Any]] = []
    seen_ids = set()

    def _add_entry(provider: str, model: str, label: str, description: str) -> None:
        entry_id = f"{provider}:{model}"
        if entry_id in seen_ids:
            return
        seen_ids.add(entry_id)
        entries.append(
            {
                "id": entry_id,
                "provider": provider,
                "model": model,
                "label": label,
                "description": description,
                "configured": is_provider_configured(provider),
                "is_default": provider == default_provider and model == default_model,
                "supports_streaming": True,
            }
        )

    if default_provider in SUPPORTED_PROVIDERS and default_model:
        _add_entry(
            default_provider,
            default_model,
            f"{default_model} (Default)",
            f"Primary configured {default_provider.upper()} model.",
        )

    for custom_spec in settings.available_llm_model_list:
        if ":" in custom_spec:
            p_raw, m_raw = custom_spec.split(":", 1)
            p_clean, m_clean = p_raw.strip().lower(), m_raw.strip()
            if p_clean in SUPPORTED_PROVIDERS and m_clean:
                _add_entry(
                    p_clean,
                    m_clean,
                    f"{m_clean}",
                    f"Custom configured {p_clean.upper()} model.",
                )
        elif default_provider in SUPPORTED_PROVIDERS:
            _add_entry(
                default_provider,
                custom_spec,
                custom_spec,
                f"Configured {default_provider.upper()} model.",
            )

    for provider_name, models in BUILTIN_PROVIDER_MODELS.items():
        for spec in models:
            _add_entry(
                provider_name,
                spec["model"],
                spec["label"],
                spec["description"],
            )

    fallback_provider = settings.ai_fallback_provider.strip().lower() or None
    fallback_model = settings.ai_fallback_model.strip() or None
    if fallback_provider and not fallback_model and fallback_provider in BUILTIN_PROVIDER_MODELS:
        fallback_model = BUILTIN_PROVIDER_MODELS[fallback_provider][0]["model"]

    return {
        "allow_runtime_selection": settings.allow_runtime_model_selection,
        "default_provider": default_provider,
        "default_model": default_model,
        "fallback_enabled": settings.ai_fallback_enabled,
        "fallback_provider": fallback_provider,
        "fallback_model": fallback_model,
        "models": entries,
    }


def _build_fallback_candidates(
    primary_provider: str, primary_model: str, allow_fallback: bool
) -> List[Tuple[str, str]]:
    """Build ordered deduplicated list of (provider, model) attempts."""
    candidates: List[Tuple[str, str]] = [(primary_provider, primary_model)]
    if not allow_fallback or not settings.ai_fallback_enabled:
        return candidates

    def _append_candidate(prov: Optional[str], mod: Optional[str]) -> None:
        if not prov:
            return
        p_norm = prov.strip().lower()
        if p_norm not in SUPPORTED_PROVIDERS:
            return
        m_norm = (
            mod.strip()
            if mod and mod.strip()
            else BUILTIN_PROVIDER_MODELS[p_norm][0]["model"]
        )
        pair = (p_norm, m_norm)
        if pair not in candidates:
            candidates.append(pair)

    if settings.ai_fallback_provider.strip() or settings.ai_fallback_model.strip():
        _append_candidate(
            settings.ai_fallback_provider.strip() or primary_provider,
            settings.ai_fallback_model.strip() or None,
        )

    # Also add configured secondary model or primary default as fallback when overriding
    if (
        primary_provider != settings.llm_provider.strip().lower()
        or primary_model != settings.llm_model.strip()
    ) and is_provider_configured(settings.llm_provider):
        _append_candidate(settings.llm_provider, settings.llm_model)

    # Finally add any other configured provider with an explicit API key (skip unconfigured)
    for alt_provider in ("openai", "gemini"):
        if alt_provider != primary_provider and is_provider_configured(alt_provider):
            _append_candidate(
                alt_provider, BUILTIN_PROVIDER_MODELS[alt_provider][0]["model"]
            )

    return candidates


def _build_gemini_request(
    model: str,
    api_key: str,
    base_url: str,
    messages: List[Dict[str, str]],
    temperature: float,
    json_mode: bool = False,
    stream: bool = False,
) -> Tuple[str, Dict[str, str], Dict[str, Any]]:
    system_parts = [m["content"] for m in messages if m["role"] == "system"]
    contents = [
        {
            "role": "model" if m["role"] == "assistant" else "user",
            "parts": [{"text": m["content"]}],
        }
        for m in messages
        if m["role"] != "system"
    ]
    payload: Dict[str, Any] = {
        "contents": contents,
        "generationConfig": {
            "temperature": temperature,
            **({"responseMimeType": "application/json"} if json_mode else {}),
        },
    }
    if system_parts:
        payload["systemInstruction"] = {"parts": [{"text": "\n\n".join(system_parts)}]}

    action = "streamGenerateContent" if stream else "generateContent"
    params: Dict[str, str] = {"key": api_key}
    if stream:
        params["alt"] = "sse"
    return f"{base_url}/models/{model}:{action}", params, payload


async def _single_provider_completion(
    provider: str,
    model: str,
    messages: List[Dict[str, str]],
    temperature: float,
    json_mode: bool,
) -> Tuple[str, str]:
    timeout = float(settings.llm_timeout_seconds)
    api_key, base_url = _resolve_llm_credentials(provider)

    if provider == "openai":
        if not api_key:
            raise AIProviderNotConfiguredError(
                "LLM provider 'openai' requires LLM_API_KEY to be configured."
            )
        payload: Dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(
                f"{base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
        if resp.status_code >= 400:
            raise AIProviderError(
                f"LLM API returned HTTP {resp.status_code}: {resp.text[:300]}"
            )
        data = resp.json()
        choices = data.get("choices", [])
        if not choices:
            raise AIProviderError("LLM API returned no completion choices.")
        content = choices[0].get("message", {}).get("content", "").strip()
        if not content:
            raise AIProviderError("LLM API returned an empty response.")
        return content, data.get("model", model)

    if provider == "gemini":
        if not api_key:
            raise AIProviderNotConfiguredError(
                "LLM provider 'gemini' requires GEMINI_API_KEY or LLM_API_KEY to be configured."
            )
        url, params, payload = _build_gemini_request(
            model=model,
            api_key=api_key,
            base_url=base_url,
            messages=messages,
            temperature=temperature,
            json_mode=json_mode,
            stream=False,
        )
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                resp = await client.post(url, params=params, json=payload)
        except httpx.TimeoutException as exc:
            raise AIProviderError(
                f"Gemini API request timed out after {timeout} seconds."
            ) from exc
        except httpx.HTTPError as exc:
            raise AIProviderError(
                f"Gemini network request failed: {type(exc).__name__}: {exc}"
            ) from exc
        if resp.status_code >= 400:
            raise AIProviderError(
                f"Gemini API returned HTTP {resp.status_code}: {resp.text[:300]}"
            )
        data = resp.json()
        candidates = data.get("candidates", [])
        if not candidates:
            raise AIProviderError("Gemini API returned no candidates.")
        parts = candidates[0].get("content", {}).get("parts", [])
        text = "".join(part.get("text", "") for part in parts).strip()
        if not text:
            raise AIProviderError("Gemini API returned an empty response.")
        return text, model

    if provider == "ollama":
        payload = {
            "model": model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": temperature},
        }
        if json_mode:
            payload["format"] = "json"

        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                resp = await client.post(f"{base_url}/api/chat", json=payload)
        except httpx.HTTPError as exc:
            raise AIProviderError(
                f"Ollama request failed ({exc.__class__.__name__}): {exc}"
            ) from exc
        if resp.status_code >= 400:
            raise AIProviderError(
                f"Ollama API returned HTTP {resp.status_code}: {resp.text[:300]}"
            )
        data = resp.json()
        content = data.get("message", {}).get("content", "").strip()
        if not content:
            raise AIProviderError("Ollama returned an empty response.")
        return content, data.get("model", model)

    raise AIProviderNotConfiguredError(
        f"Unsupported LLM_PROVIDER '{provider}'. Expected openai, gemini, or ollama."
    )


async def generate_embeddings(texts: List[str]) -> List[List[float]]:
    """Generate vector embeddings using the configured provider (openai | gemini | ollama)."""
    if not texts:
        return []

    provider = settings.embedding_provider.strip().lower()
    model = settings.embedding_model.strip()
    timeout = float(settings.llm_timeout_seconds)

    if provider == "openai":
        api_key = settings.embedding_api_key.strip() or settings.llm_api_key.strip()
        if not api_key:
            raise AIProviderNotConfiguredError(
                "Embedding provider 'openai' requires EMBEDDING_API_KEY (or LLM_API_KEY) to be configured."
            )
        base_url = settings.embedding_base_url.rstrip("/")
        payload: Dict[str, Any] = {
            "model": model,
            "input": texts,
        }
        if "text-embedding-3" in model:
            payload["dimensions"] = settings.embedding_dimensions

        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(
                f"{base_url}/embeddings",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
        if resp.status_code >= 400:
            raise AIProviderError(
                f"Embedding API returned HTTP {resp.status_code}: {resp.text[:300]}"
            )
        data = resp.json()
        items = sorted(data.get("data", []), key=lambda item: item.get("index", 0))
        if len(items) != len(texts):
            raise AIProviderError("Embedding API returned an unexpected vector count.")
        return [
            _normalize_vector_dimension(item["embedding"], settings.embedding_dimensions)
            for item in items
        ]

    if provider == "gemini":
        api_key = (
            settings.embedding_api_key.strip()
            or settings.gemini_api_key.strip()
            or settings.llm_api_key.strip()
        )
        if not api_key:
            raise AIProviderNotConfiguredError(
                "Embedding provider 'gemini' requires EMBEDDING_API_KEY (or LLM_API_KEY) to be configured."
            )
        base_url = (
            settings.embedding_base_url.rstrip("/")
            if "generativelanguage.googleapis.com" in settings.embedding_base_url
            else settings.gemini_base_url.rstrip("/")
        )
        model_path = model if model.startswith("models/") else f"models/{model}"
        vectors: List[List[float]] = []

        async with httpx.AsyncClient(timeout=timeout) as client:
            for text in texts:
                resp = await client.post(
                    f"{base_url}/{model_path}:embedContent",
                    params={"key": api_key},
                    json={
                        "model": model_path,
                        "content": {"parts": [{"text": text}]},
                        "outputDimensionality": settings.embedding_dimensions,
                    },
                )
                if resp.status_code >= 400:
                    raise AIProviderError(
                        f"Gemini embedding API returned HTTP {resp.status_code}: {resp.text[:300]}"
                    )
                values = resp.json().get("embedding", {}).get("values")
                if not values:
                    raise AIProviderError("Gemini embedding API returned empty values.")
                vectors.append(
                    _normalize_vector_dimension(values, settings.embedding_dimensions)
                )
        return vectors

    if provider == "ollama":
        base_url = (
            settings.embedding_base_url.rstrip("/")
            if settings.embedding_base_url
            and "api.openai.com" not in settings.embedding_base_url
            else settings.ollama_base_url.rstrip("/")
        )
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(
                f"{base_url}/api/embed",
                json={"model": model, "input": texts},
            )
        if resp.status_code >= 400:
            raise AIProviderError(
                f"Ollama embedding API returned HTTP {resp.status_code}: {resp.text[:300]}"
            )
        embeddings = resp.json().get("embeddings", [])
        if len(embeddings) != len(texts):
            raise AIProviderError("Ollama returned an unexpected embedding count.")
        return [
            _normalize_vector_dimension(vec, settings.embedding_dimensions)
            for vec in embeddings
        ]

    raise AIProviderNotConfiguredError(
        f"Unsupported EMBEDDING_PROVIDER '{settings.embedding_provider}'. Expected openai, gemini, or ollama."
    )


async def generate_chat_completion_with_metadata(
    messages: List[Dict[str, str]],
    temperature: float = 0.2,
    json_mode: bool = False,
    provider: Optional[str] = None,
    model: Optional[str] = None,
    fallback: bool = True,
) -> CompletionResult:
    """Execute chat completion with runtime model selection and automatic fallback chain."""
    primary_provider, primary_model = validate_model_selection(provider, model)
    attempts = _build_fallback_candidates(primary_provider, primary_model, fallback)

    last_error: Optional[Exception] = None
    first_failure_reason: Optional[str] = None

    for idx, (cand_provider, cand_model) in enumerate(attempts):
        try:
            content, model_used = await _single_provider_completion(
                provider=cand_provider,
                model=cand_model,
                messages=messages,
                temperature=temperature,
                json_mode=json_mode,
            )
            return CompletionResult(
                content=content,
                model=model_used,
                provider=cand_provider,
                fallback_used=idx > 0,
                fallback_reason=first_failure_reason if idx > 0 else None,
            )
        except Exception as exc:
            last_error = exc
            if idx == 0:
                first_failure_reason = str(exc)
            logger.warning(
                "AI completion attempt failed (%s/%s): %s",
                cand_provider,
                cand_model,
                exc,
            )

    if isinstance(last_error, AIProviderError):
        raise last_error
    raise AIProviderError(str(last_error) if last_error else "All AI providers failed.")


async def generate_chat_completion(
    messages: List[Dict[str, str]],
    temperature: float = 0.2,
    json_mode: bool = False,
) -> Tuple[str, str]:
    """Backwards-compatible completion helper returning (content, model_used)."""
    result = await generate_chat_completion_with_metadata(
        messages=messages,
        temperature=temperature,
        json_mode=json_mode,
    )
    return result.content, result.model


async def _stream_single_provider(
    provider: str,
    model: str,
    messages: List[Dict[str, str]],
    temperature: float,
) -> AsyncIterator[str]:
    timeout = float(settings.llm_timeout_seconds)
    api_key, base_url = _resolve_llm_credentials(provider)

    if provider == "openai":
        if not api_key:
            raise AIProviderNotConfiguredError(
                "LLM provider 'openai' requires LLM_API_KEY to be configured."
            )
        payload = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "stream": True,
        }
        async with httpx.AsyncClient(timeout=timeout) as client:
            async with client.stream(
                "POST",
                f"{base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
            ) as resp:
                if resp.status_code >= 400:
                    body = (await resp.aread()).decode("utf-8", errors="ignore")
                    raise AIProviderError(
                        f"LLM stream returned HTTP {resp.status_code}: {body[:300]}"
                    )
                async for line in resp.aiter_lines():
                    clean = line.strip()
                    if not clean or not clean.startswith("data:"):
                        continue
                    data_str = clean[5:].strip()
                    if data_str == "[DONE]":
                        break
                    try:
                        chunk = json.loads(data_str)
                    except json.JSONDecodeError:
                        continue
                    choices = chunk.get("choices", [])
                    if not choices:
                        continue
                    delta_text = choices[0].get("delta", {}).get("content")
                    if delta_text:
                        yield delta_text
        return

    if provider == "gemini":
        if not api_key:
            raise AIProviderNotConfiguredError(
                "LLM provider 'gemini' requires GEMINI_API_KEY or LLM_API_KEY to be configured."
            )
        url, params, payload = _build_gemini_request(
            model=model,
            api_key=api_key,
            base_url=base_url,
            messages=messages,
            temperature=temperature,
            json_mode=False,
            stream=True,
        )
        async with httpx.AsyncClient(timeout=timeout) as client:
            async with client.stream("POST", url, params=params, json=payload) as resp:
                if resp.status_code >= 400:
                    body = (await resp.aread()).decode("utf-8", errors="ignore")
                    raise AIProviderError(
                        f"Gemini stream returned HTTP {resp.status_code}: {body[:300]}"
                    )
                async for line in resp.aiter_lines():
                    clean = line.strip()
                    if not clean or not clean.startswith("data:"):
                        continue
                    data_str = clean[5:].strip()
                    try:
                        chunk = json.loads(data_str)
                    except json.JSONDecodeError:
                        continue
                    candidates = chunk.get("candidates", [])
                    if not candidates:
                        continue
                    parts = candidates[0].get("content", {}).get("parts", [])
                    piece = "".join(part.get("text", "") for part in parts)
                    if piece:
                        yield piece
        return

    if provider == "ollama":
        payload = {
            "model": model,
            "messages": messages,
            "stream": True,
            "options": {"temperature": temperature},
        }
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                async with client.stream("POST", f"{base_url}/api/chat", json=payload) as resp:
                    if resp.status_code >= 400:
                        body = (await resp.aread()).decode("utf-8", errors="ignore")
                        raise AIProviderError(
                            f"Ollama stream returned HTTP {resp.status_code}: {body[:300]}"
                        )
                    async for line in resp.aiter_lines():
                        clean = line.strip()
                        if not clean:
                            continue
                        try:
                            chunk = json.loads(clean)
                        except json.JSONDecodeError:
                            continue
                        piece = chunk.get("message", {}).get("content")
                        if piece:
                            yield piece
                        if chunk.get("done"):
                            break
        except httpx.HTTPError as exc:
            raise AIProviderError(
                f"Ollama stream failed ({exc.__class__.__name__}): {exc}"
            ) from exc
        return

    raise AIProviderNotConfiguredError(
        f"Unsupported LLM_PROVIDER '{provider}'. Expected openai, gemini, or ollama."
    )


async def stream_chat_completion(
    messages: List[Dict[str, str]],
    temperature: float = 0.2,
    provider: Optional[str] = None,
    model: Optional[str] = None,
    fallback: bool = True,
) -> AsyncIterator[Dict[str, Any]]:
    """Stream completion deltas with automatic fallback if a provider fails before output."""
    primary_provider, primary_model = validate_model_selection(provider, model)
    attempts = _build_fallback_candidates(primary_provider, primary_model, fallback)

    last_error: Optional[Exception] = None
    first_failure_reason: Optional[str] = None

    for idx, (cand_provider, cand_model) in enumerate(attempts):
        emitted_parts: List[str] = []
        try:
            async for delta in _stream_single_provider(
                provider=cand_provider,
                model=cand_model,
                messages=messages,
                temperature=temperature,
            ):
                emitted_parts.append(delta)
                yield {
                    "type": "delta",
                    "delta": delta,
                    "provider": cand_provider,
                    "model": cand_model,
                    "fallback_used": idx > 0,
                }
            full_text = "".join(emitted_parts).strip()
            if not full_text:
                raise AIProviderError("AI stream finished without returning content.")
            yield {
                "type": "done",
                "content": full_text,
                "provider": cand_provider,
                "model": cand_model,
                "fallback_used": idx > 0,
                "fallback_reason": first_failure_reason if idx > 0 else None,
            }
            return
        except Exception as exc:
            last_error = exc
            if idx == 0:
                first_failure_reason = str(exc)
            logger.warning(
                "AI stream attempt failed (%s/%s): %s",
                cand_provider,
                cand_model,
                exc,
            )
            if emitted_parts:
                # Mid-stream failure: cannot replay already emitted tokens cleanly
                break

    if isinstance(last_error, AIProviderError):
        raise last_error
    raise AIProviderError(str(last_error) if last_error else "All AI stream providers failed.")
