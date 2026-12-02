import json

import httpx
import pytest

from app.services import metrics
from app.services.providers import ElevenLabsSpeech, OpenAIChat
from app.services.resilience import CircuitBreaker, CircuitOpenError, ProviderError, call_provider, reset_breakers


@pytest.fixture(autouse=True)
def _reset():
    reset_breakers()


async def no_sleep(_):
    return None


async def test_retries_then_succeeds():
    attempts = []

    async def flaky():
        attempts.append(1)
        if len(attempts) < 3:
            raise ProviderError("boom", retryable=True, status=503)
        return "ok"

    assert await call_provider("p1", "op", flaky, sleep=no_sleep) == "ok"
    assert len(attempts) == 3


async def test_client_errors_are_not_retried():
    attempts = []

    async def bad():
        attempts.append(1)
        raise ProviderError("401", retryable=False, status=401)

    with pytest.raises(ProviderError):
        await call_provider("p2", "op", bad, sleep=no_sleep)
    assert len(attempts) == 1


async def test_backoff_grows_and_is_capped():
    delays = []

    async def record(d):
        delays.append(d)

    async def always_fail():
        raise httpx.ConnectError("down")

    with pytest.raises(ProviderError):
        await call_provider("p3", "op", always_fail, retries=4, base_delay=1, max_delay=4, sleep=record)
    assert len(delays) == 4
    assert all(0.5 * b <= d <= b for d, b in zip(delays, [1, 2, 4, 4]))  # equal jitter, capped at 4s


async def test_breaker_opens_and_fails_fast():
    calls = []

    async def down():
        calls.append(1)
        raise ProviderError("503", retryable=True, status=503)

    for _ in range(5):  # default threshold = 5 exhausted calls
        with pytest.raises(ProviderError):
            await call_provider("p4", "op", down, retries=0, sleep=no_sleep)
    n = len(calls)
    with pytest.raises(CircuitOpenError):
        await call_provider("p4", "op", down, retries=0, sleep=no_sleep)
    assert len(calls) == n  # no request was made while open


def test_breaker_half_open_probe_and_recovery():
    now = [0.0]
    b = CircuitBreaker("x", threshold=2, reset_seconds=10, clock=lambda: now[0])
    b.failure(); b.failure()
    assert b.state == "open" and not b.allow()
    now[0] = 11
    assert b.state == "half_open"
    assert b.allow() and not b.allow()  # exactly one probe
    b.failure()
    assert b.state == "open"  # failed probe re-opens
    now[0] = 25
    assert b.allow()
    b.success()
    assert b.state == "closed" and b.allow()


async def test_elevenlabs_requests_and_retry_on_5xx():
    seen = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        if len(seen) == 1:
            return httpx.Response(503, text="busy")
        if req.url.path.startswith("/v1/text-to-speech/"):
            return httpx.Response(200, content=b"\x00" * 16000)
        return httpx.Response(200, json={"text": " hello world "})

    client = httpx.AsyncClient(base_url="https://api.elevenlabs.io", transport=httpx.MockTransport(handler))
    el = ElevenLabsSpeech("xi-key", client=client)
    import app.services.resilience as r
    orig = r.asyncio.sleep
    r.asyncio.sleep = no_sleep
    try:
        audio = await el.tts("Hi there", "voice123", "eleven_turbo_v2_5")
        text = await el.stt(b"audio-bytes", "audio/webm", "scribe_v1", "en")
    finally:
        r.asyncio.sleep = orig
    assert audio.mime == "audio/mpeg" and audio.duration_s == pytest.approx(1.0)
    assert text == "hello world"
    tts_req = seen[1]
    assert tts_req.url.path == "/v1/text-to-speech/voice123" and tts_req.headers["xi-api-key"] == "xi-key"
    assert json.loads(tts_req.content)["model_id"] == "eleven_turbo_v2_5"
    assert b"scribe_v1" in seen[2].content and seen[2].url.path == "/v1/speech-to-text"
    assert metrics.registry.get_sample_value("vf_provider_retries_total", {"provider": "elevenlabs", "operation": "tts"}) >= 1


async def test_openai_chat_parses_usage():
    def handler(req):
        assert req.headers["authorization"] == "Bearer sk-test"
        body = json.loads(req.content)
        assert body["messages"][0]["role"] == "system"
        return httpx.Response(200, json={"choices": [{"message": {"content": " Sure! "}}], "usage": {"prompt_tokens": 12, "completion_tokens": 3}})

    oa = OpenAIChat("sk-test", client=httpx.AsyncClient(base_url="https://api.openai.com", transport=httpx.MockTransport(handler)))
    res = await oa.chat([{"role": "system", "content": "s"}, {"role": "user", "content": "hi"}], "gpt-4o-mini", 0.5)
    assert (res.text, res.tokens_in, res.tokens_out) == ("Sure!", 12, 3)
