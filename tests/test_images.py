"""Image models: each request carries only what its model supports, and upscaled images say so. No keys or network."""

import base64
import json

import pytest
from fastapi.testclient import TestClient
from test_answers import load

from demokit import Reply

PNG = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"\0" * 24).decode()


@pytest.fixture
def server():
    return load("images")


def body(**extra):
    return {"prompt": "p", "aspect": "16:9", "size": "large", "quality": "high", "webGrounding": True, **extra}


def test_web_grounding_goes_only_to_the_models_that_support_it(server):
    sent = {p.model for p in server.PROVIDERS if "web_grounding" in server.build_request(p, body())}
    assert sent == {"MAI-Image-2.6", "MAI-Image-2.6-Flash"}
    assert not any("web_grounding" in server.build_request(p, body(webGrounding=False)) for p in server.PROVIDERS)


def test_every_size_fits_every_model(server):
    for sizes in server.SIZES.values():
        for w, h in sizes.values():
            assert w % 16 == h % 16 == 0 and min(w, h) >= 768 and w * h <= 2_359_296


@pytest.mark.parametrize("upsampler, expected", [
    ({"input_size": "1536x864", "target_size": "2048x1152"}, {"width": 1536, "height": 864}),
    ({"input_size": "unknown"}, None),
    (None, None),
])
def test_an_upscaled_image_reports_the_size_it_was_drawn_at(server, upsampler, expected):
    async def send(*args):
        data = {"data": [{"b64_json": PNG}], "usage": {"num_input_text_tokens": 100, "num_output_tokens": 2000}}
        return Reply(200, json.dumps({**data, **({"upsampler": upsampler} if upsampler else {})}), {"totalMs": 1})

    server.upstream.send = send
    p = next(x for x in server.PROVIDERS if x.id == "mai27")
    p.raw_base_url, p.endpoint, p.api_key = "https://mock.invalid", "https://mock.invalid/mai/v1/images/generations", "test-key"
    with TestClient(server.app, base_url="http://localhost") as client:
        data = client.post("/api/generate", json=body(provider="mai27")).json()
    assert data["ok"] and data["upscaledFrom"] == expected
    assert data["cost"] == pytest.approx((100 * 5 + 2000 * 34) / 1e6)
