import httpx
import pytest

from mcp_server.client import ApiRejectedError


async def test_get_hits_the_in_process_api_app(api_client):
    body = await api_client.get("/countries")
    assert set(body.keys()) == {"featured", "expanded", "sovereign"}


async def test_get_drops_none_valued_params(api_client):
    # scope omitted entirely (None) must not be sent as the literal string "None" -- the
    # API's own scope default ("expanded") should kick in instead.
    body = await api_client.get("/historical/timeseries", params={"gas": "co2", "scope": None})
    assert body["gas"] == "co2"


async def test_get_raises_on_4xx(api_client):
    with pytest.raises(ApiRejectedError, match="404.*Unknown country: Nowhereland"):
        await api_client.get("/countries/Nowhereland/profile")
    # the raw error stays available to a caller with its own wording
    with pytest.raises(httpx.HTTPStatusError):
        await api_client.get("/countries/Nowhereland/profile", explain_rejections=False)
