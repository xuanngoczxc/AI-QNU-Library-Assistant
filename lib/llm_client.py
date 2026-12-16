"""
lib/llm_client.py — OpenRouter LLM client with async support, true SSE streaming, retry, and circuit breaker.
"""

import time
import re
import json
import asyncio
import contextvars
import httpx
from typing import Optional, AsyncGenerator

from fastapi import HTTPException

from .config import (
    OPENROUTER_API_KEY, OPENROUTER_MODEL, OPENROUTER_FALLBACK_MODELS,
    OPENROUTER_BASE_URL, OPENROUTER_APP_TITLE, OPENROUTER_HTTP_REFERER,
    ALLOWED_MODEL_IDS,
)

active_llm_model_var: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar(
    "active_llm_model", default=None
)

# Per-model circuit state so one offline/deleted model (e.g. local qwen) never blocks other models
_model_circuits: dict[str, dict] = {}


def _get_model_cb(model_name: str) -> dict:
    cb = _model_circuits.get(model_name)
    if cb is None:
        cb = {
            "state": "closed",
            "failures": 0,
            "opened_at": 0.0,
            "failure_threshold": llm_circuit.get("failure_threshold", 5),
            "cooldown_seconds": llm_circuit.get("cooldown_seconds", 60),
        }
        _model_circuits[model_name] = cb
    return cb


def _is_model_circuit_open(model_name: str) -> bool:
    cb = _get_model_cb(model_name)
    if cb["state"] == "open":
        elapsed = time.time() - cb["opened_at"]
        if elapsed < cb["cooldown_seconds"]:
            return True
        cb["state"] = "half_open"
    return False


def _record_model_failure(model_name: str, error_msg: str) -> None:
    llm_stats["failures"] += 1
    llm_stats["last_error"] = error_msg
    cb = _get_model_cb(model_name)
    cb["failures"] += 1
    if cb["state"] in ("closed", "half_open") and cb["failures"] >= cb["failure_threshold"]:
        cb["state"] = "open"
        cb["opened_at"] = time.time()
        logger.error("Model circuit [%s] → OPEN (failures=%d, cooldown=%ss)", model_name, cb["failures"], cb["cooldown_seconds"])


def _on_model_success(model_name: str, elapsed: float, tag: str, length: int) -> None:
    cb = _get_model_cb(model_name)
    cb["state"] = "closed"
    cb["failures"] = 0
    _on_llm_success(model_name, elapsed, tag, length)


def _resolve_model_chain(override_model: Optional[str] = None) -> list[str]:
    chosen = (override_model or active_llm_model_var.get() or "").strip()
    primary = chosen if chosen in ALLOWED_MODEL_IDS else OPENROUTER_MODEL
    chain = [primary] + [m for m in OPENROUTER_FALLBACK_MODELS if m != primary]
    return chain
from .state import llm_stats, llm_circuit
from .logging_setup import logger


def record_llm_failure(error_msg: str) -> None:
    """Track LLM failure, open circuit breaker if threshold reached."""
    llm_stats["failures"] += 1
    llm_stats["last_error"] = error_msg
    llm_circuit["failures"] += 1
    if (
        llm_circuit["state"] in ("closed", "half_open")
        and llm_circuit["failures"] >= llm_circuit["failure_threshold"]
    ):
        llm_circuit["state"] = "open"
        llm_circuit["opened_at"] = time.time()
        logger.error(
            "LLM circuit → OPEN (failures=%d >= threshold=%d, cooldown=%ss)",
            llm_circuit["failures"],
            llm_circuit["failure_threshold"],
            llm_circuit["cooldown_seconds"],
        )


def _check_circuit_breaker() -> None:
    """Check if the circuit breaker is open, raise 503 if cooling down."""
    cb = llm_circuit
    if cb["state"] == "open":
        elapsed = time.time() - cb["opened_at"]
        if elapsed < cb["cooldown_seconds"]:
            cooldown_left = int(cb["cooldown_seconds"] - elapsed)
            logger.warning(
                "LLM circuit OPEN, refusing call (cooldown %ss left)",
                cooldown_left,
            )
            raise HTTPException(503, "LLM service tạm thời không khả dụng, vui lòng thử lại sau ít phút.")
        cb["state"] = "half_open"
        logger.info("LLM circuit → half_open (retry attempt)")


def _on_llm_success(model_name: str, elapsed: float, tag: str, length: int) -> None:
    """Reset circuit breaker and log successful call."""
    logger.info("LLM call OK in %.2fs (%s, model=%s, len=%d)", elapsed, tag, model_name, length)
    if llm_circuit["state"] in ("open", "half_open"):
        logger.info("LLM circuit → closed (recovered)")
    llm_circuit["state"] = "closed"
    llm_circuit["failures"] = 0


def check_backend() -> None:
    """Validate OpenRouter API key at startup."""
    if not OPENROUTER_API_KEY:
        from .config import is_vercel_runtime
        if is_vercel_runtime():
            logger.warning("OPENROUTER_API_KEY not set at build time — will check at runtime")
            return
        raise RuntimeError("OPENROUTER_API_KEY is required")
    logger.info("OpenRouter ready | Model: %s", OPENROUTER_MODEL)


def _get_headers() -> dict:
    return {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
        "HTTP-Referer": OPENROUTER_HTTP_REFERER,
        "X-Title": OPENROUTER_APP_TITLE,
    }


def _extract_content_from_response(response: httpx.Response) -> str:
    """Parse both standard JSON chat completions (including trailing data: [DONE]) and SSE responses."""
    raw_text = (response.text or "").strip()
    if raw_text.startswith("{"):
        raw_clean = raw_text.split("data: [DONE]")[0].strip()
        payload = json.loads(raw_clean)
        msg = payload["choices"][0]["message"]
        return msg.get("content") or msg.get("reasoning") or ""

    ct = (response.headers.get("content-type") or "").lower()
    if "text/event-stream" in ct or raw_text.startswith("data:"):
        parts: list[str] = []
        for line in raw_text.splitlines():
            s = line.strip()
            if not s.startswith("data:"):
                continue
            data_str = s[5:].strip()
            if not data_str or data_str == "[DONE]":
                continue
            try:
                chunk = json.loads(data_str)
            except Exception:
                continue
            choices = chunk.get("choices") or []
            if not choices:
                continue
            c0 = choices[0]
            delta = c0.get("delta") or {}
            msg = c0.get("message") or {}
            piece = delta.get("content") or msg.get("content") or ""
            if piece:
                parts.append(piece)
        return "".join(parts)

    payload = response.json()
    return payload["choices"][0]["message"].get("content", "") or ""


async def call_llm_async(messages: list, temperature: float = 0.3, model: Optional[str] = None) -> str:
    """
    Non-blocking async call to OpenRouter with retry, fallback models, and circuit breaker.
    Uses httpx.AsyncClient so FastAPI's event loop is never blocked.
    """
    if not OPENROUTER_API_KEY:
        raise HTTPException(503, "OPENROUTER_API_KEY is not configured")

    llm_stats["calls"] += 1
    request_start = time.time()
    last_error: Optional[str] = None

    model_chain = _resolve_model_chain(model)
    max_retries = 2

    timeout_config = httpx.Timeout(60.0, connect=10.0)

    async with httpx.AsyncClient(timeout=timeout_config) as client:
        for model_idx, model_name in enumerate(model_chain):
            if _is_model_circuit_open(model_name):
                logger.warning("Model circuit OPEN for %s, skipping to next model", model_name)
                continue
            has_next_model = model_idx < len(model_chain) - 1
            for attempt in range(max_retries):
                try:
                    req_payload = {
                        "model": model_name,
                        "messages": messages,
                        "temperature": temperature,
                        "max_tokens": 4096,
                        "chat_template_kwargs": {"enable_thinking": False},
                    }
                    response = await client.post(
                        f"{OPENROUTER_BASE_URL}/chat/completions",
                        headers=_get_headers(),
                        json=req_payload,
                    )
                    if response.status_code == 400:
                        # Fallback for models not supporting chat_template_kwargs
                        req_payload.pop("chat_template_kwargs", None)
                        response = await client.post(
                            f"{OPENROUTER_BASE_URL}/chat/completions",
                            headers=_get_headers(),
                            json=req_payload,
                        )

                    if response.status_code == 429 and attempt < max_retries - 1:
                        wait = 2 ** (attempt + 1)
                        llm_stats["retries"] += 1
                        logger.warning("Rate limited on %s (429), retrying in %ss (attempt %d/%d)", model_name, wait, attempt + 1, max_retries)
                        await asyncio.sleep(wait)
                        continue

                    if response.status_code in (400, 404):
                        last_error = f"Model '{model_name}' invalid [{response.status_code}]: {response.text[:200]}"
                        logger.warning("LLM %s → fallback to next model: %s", model_name, last_error)
                        break

                    if response.status_code != 200:
                        last_error = f"OpenRouter error [{response.status_code}]: {response.text[:200]}"
                        _record_model_failure(model_name, last_error)
                        # Fast-fail on upstream gateway errors (502/503/504) if fallback exists or after 1s
                        if response.status_code in (502, 503, 504) and has_next_model:
                            logger.warning("LLM %s upstream [%s] → switching to fallback", model_name, response.status_code)
                            break
                        if attempt < max_retries - 1:
                            wait = 1.0 if response.status_code in (502, 503, 504) else float(2 ** (attempt + 1))
                            llm_stats["retries"] += 1
                            logger.warning("LLM error, retrying in %ss (attempt %d/%d): %s", wait, attempt + 1, max_retries, last_error)
                            await asyncio.sleep(wait)
                            continue
                        break

                    content = _extract_content_from_response(response)
                    if "<think>" in content:
                        content = re.sub(r"<think>.*?</think>", "", content, flags=re.DOTALL).strip()
                    elapsed = time.time() - request_start
                    tag = "primary" if model_idx == 0 else f"fallback#{model_idx}"
                    _on_model_success(model_name, elapsed, tag, len(content))
                    return content

                except HTTPException:
                    raise
                except Exception as e:
                    last_error = str(e)[:200]
                    if attempt < max_retries - 1:
                        wait = 2 ** (attempt + 1)
                        llm_stats["retries"] += 1
                        logger.warning("LLM error on %s, retrying in %ss (attempt %d/%d): %s", model_name, wait, attempt + 1, max_retries, last_error)
                        await asyncio.sleep(wait)
                        continue
                    break

    record_llm_failure(last_error or "All models failed")
    logger.error("LLM call FAILED after %d models in %.2fs: %s", len(model_chain), time.time() - request_start, last_error)
    raise HTTPException(503, f"LLM API error: {last_error}")


async def stream_llm_async(messages: list, temperature: float = 0.3, model: Optional[str] = None) -> AsyncGenerator[str, None]:
    """
    True SSE streaming generator from OpenRouter.
    Yields text delta chunks in real-time as the LLM produces them.
    Falls back to next model if initial stream connection fails.
    """
    if not OPENROUTER_API_KEY:
        raise HTTPException(503, "OPENROUTER_API_KEY is not configured")

    llm_stats["calls"] += 1
    request_start = time.time()
    last_error: Optional[str] = None

    model_chain = _resolve_model_chain(model)
    timeout_config = httpx.Timeout(120.0, connect=15.0)

    for model_idx, model_name in enumerate(model_chain):
        if _is_model_circuit_open(model_name):
            logger.warning("Stream model circuit OPEN for %s, skipping", model_name)
            continue
        try:
            async with httpx.AsyncClient(timeout=timeout_config) as client:
                stream_payload = {
                    "model": model_name,
                    "messages": messages,
                    "temperature": temperature,
                    "max_tokens": 4096,
                    "stream": True,
                    "chat_template_kwargs": {"enable_thinking": False},
                }
                async with client.stream(
                    "POST",
                    f"{OPENROUTER_BASE_URL}/chat/completions",
                    headers=_get_headers(),
                    json=stream_payload,
                ) as response:
                    if response.status_code != 200:
                        err_body = await response.aread()
                        last_error = f"Model {model_name} HTTP {response.status_code}: {err_body.decode(errors='replace')[:200]}"
                        logger.warning("Stream failed on %s: %s -> trying fallback", model_name, last_error)
                        _record_model_failure(model_name, last_error)
                        continue

                    # Stream succeeded, yield chunks with real-time <think> filtering
                    streamed_total = 0
                    inside_think = False
                    think_buf = ""
                    async for line in response.aiter_lines():
                        line = line.strip()
                        if not line:
                            continue
                        if line == "data: [DONE]":
                            break
                        if line.startswith("data: "):
                            data_str = line[6:].strip()
                            if not data_str or data_str == "[DONE]":
                                break
                            try:
                                chunk_json = json.loads(data_str)
                                choices = chunk_json.get("choices", [])
                                if choices:
                                    delta = choices[0].get("delta", {})
                                    text_chunk = delta.get("content", "")
                                    if text_chunk:
                                        if inside_think:
                                            think_buf += text_chunk
                                            if "</think>" in think_buf:
                                                inside_think = False
                                                after = think_buf.split("</think>", 1)[1]
                                                think_buf = ""
                                                if after:
                                                    streamed_total += len(after)
                                                    yield after
                                            continue
                                        elif "<think>" in text_chunk:
                                            inside_think = True
                                            before, after = text_chunk.split("<think>", 1)
                                            if before:
                                                streamed_total += len(before)
                                                yield before
                                            think_buf = after
                                            if "</think>" in think_buf:
                                                inside_think = False
                                                post = think_buf.split("</think>", 1)[1]
                                                think_buf = ""
                                                if post:
                                                    streamed_total += len(post)
                                                    yield post
                                            continue
                                        else:
                                            streamed_total += len(text_chunk)
                                            yield text_chunk
                            except Exception:
                                continue

                    elapsed = time.time() - request_start
                    tag = "primary" if model_idx == 0 else f"fallback#{model_idx}"
                    _on_model_success(model_name, elapsed, tag, streamed_total)
                    return

        except Exception as e:
            last_error = f"Stream exception on {model_name}: {str(e)[:200]}"
            logger.warning("%s -> trying fallback", last_error)
            _record_model_failure(model_name, last_error)
            continue

    record_llm_failure(last_error or "All stream models failed")
    logger.error("LLM stream FAILED after %d models in %.2fs: %s", len(model_chain), time.time() - request_start, last_error)
    raise HTTPException(503, f"LLM Stream API error: {last_error}")


def call_llm(messages: list, temperature: float = 0.3, model: Optional[str] = None) -> str:
    """
    Synchronous fallback wrapper for call_llm (keeps backwards compatibility for sync code).
    """
    chosen = (model or active_llm_model_var.get() or "").strip() or None
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None

    if loop and loop.is_running():
        # If already in an event loop, run in a separate thread to prevent event loop lock
        import concurrent.futures
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            return pool.submit(asyncio.run, call_llm_async(messages, temperature, chosen)).result()
    else:
        return asyncio.run(call_llm_async(messages, temperature, chosen))
