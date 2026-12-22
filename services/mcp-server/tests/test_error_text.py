"""What a failed tool tells the model, through a real MCP client session (SPEC.md §3.1).

The SDK passes on the message of a `ToolError` only; any other exception reaches the model as the bare "Error executing tool <name>". Calling
the tool function directly can't see that, so these go through the protocol.
"""

import json
from pathlib import Path

import httpx
import pytest
from mcp import Client

import mcp_server.client as mcp_client
from mcp_server.client import NO_DETAIL, ApiClient, error_detail
from mcp_server.resolution import ALIASES, CountryLists, CountryResolutionError, resolve_countries, resolve_country
from mcp_server.server import _compact, mcp

# The real country lists (names only), captured from `list_countries` on 2026-12-22: the matching rules are only as good as the names they meet.
LISTS = CountryLists(**json.loads((Path(__file__).parent / "country_lists.json").read_text()))
WHICH = "could mean more than one country in this dataset. Ask for the one intended by its full name:"
NOT_IN = "is not among the countries in this dataset. Call list_countries to see which countries are covered."


async def _error(tool: str, **args) -> str:
    async with Client(mcp) as client:
        result = await client.call_tool(tool, args)
    assert result.is_error
    return result.content[0].text


def _message(name: str) -> str:
    with pytest.raises(CountryResolutionError) as exc:
        resolve_country(name, LISTS)
    return str(exc.value)


@pytest.mark.parametrize("name", ["Kosovo", "Atlantis", "Western Sahara", "Hawaii", "Scotland", "America"])
def test_a_name_not_in_the_dataset_gets_no_misleading_suggestion(name):
    assert _message(name) == f"'{name}' {NOT_IN}"


@pytest.mark.parametrize("name", ["Africa", "Europe", "Middle East", "Asia", "South America", "European Union", "Sub-Saharan Africa", "World"])
def test_a_region_is_not_in_the_dataset_and_suggests_no_country(name):
    assert _message(name) == f"'{name}' {NOT_IN}"


def test_an_ambiguous_name_lists_every_country_it_could_mean():
    assert _message("Korea") == f"'Korea' {WHICH} North Korea, South Korea."


@pytest.mark.parametrize("name", ["Congo", "congo", "the Congo", "Congo.", "The Congo."])
def test_congo_alone_could_mean_either(name):
    assert _message(name) == f"'{name}' {WHICH} Republic of the Congo, Democratic Republic of Congo."


def test_congo_beside_the_other_one_is_the_republic():
    # a list copied from list_countries, or "compare the two Congos"
    assert resolve_countries(["Congo", "Democratic Republic of Congo"], LISTS) == ["Congo", "Democratic Republic of Congo"]
    assert resolve_countries(["DRC", "Congo"], LISTS) == ["Democratic Republic of Congo", "Congo"]
    assert resolve_countries(LISTS.sovereign, LISTS) == LISTS.sovereign
    with pytest.raises(CountryResolutionError):
        resolve_countries(["Congo", "Gabon"], LISTS)


@pytest.mark.parametrize("name, expected", [("Chnia", "China"), ("Indai", "India"), ("Veitnam", "Vietnam"), ("Frnace", "France"), ("Columbia", "Colombia")])
def test_a_plausible_misspelling_is_suggested(name, expected):
    assert _message(name) == f"'{name}' {NOT_IN} Closest name in the dataset: {expected}."


@pytest.mark.parametrize("name, expected", [("Germny", "Germany"), ("Untied States", "United States"), ("germany", "Germany"), ("INDIA", "India"), ("USA", "United States"), ("UK", "United Kingdom"), ("Micronesia", "Micronesia (country)"), ("Republic of the Congo", "Congo"), ("Republic of Korea", "South Korea"), ("DPRK", "North Korea"), ("The Republic of Korea", "South Korea"), ("The Democratic People's Republic of Korea", "North Korea"), ("D.P.R.K.", "North Korea"), ("The Bahamas", "Bahamas"), ("Democratic Republic of the Congo", "Democratic Republic of Congo")])
def test_a_confident_match_resolves(name, expected):
    assert resolve_country(name, LISTS) == expected


def test_every_country_resolves_to_itself_and_every_alias_to_a_real_one():
    for name in LISTS.sovereign:
        if name == "Congo":
            continue  # ambiguous on its own, below
        assert resolve_country(name, LISTS) == name
    for alias, target in ALIASES.items():
        assert target in LISTS.sovereign and resolve_country(alias, LISTS) == target


async def test_a_not_in_dataset_error_reaches_the_client(api_client):
    text = await _error("get_historical_emissions", countries=["Kosovo"], scope="sovereign")
    assert text == f"Error executing tool get_historical_emissions: 'Kosovo' {NOT_IN}"


async def test_out_of_scope_and_wrong_scope_errors_reach_the_client(api_client):
    assert "outside 'featured' scope" in await _error("get_historical_emissions", countries=["Canada"], scope="featured")
    assert "scope must be" in await _error("get_emissions_change_summary", scope="bogus")
    assert "Unknown scope 'bogus'" in await _error("get_historical_emissions", scope="bogus")


async def test_another_endpoints_rejection_reaches_the_client(api_client):
    text = await _error("get_historical_emissions", countries=["China"], gas="total_ghg")
    assert "rejected this request (422): gas:" in text and "methane" in text


async def _with_response(status: int, body: str, tool: str, **args) -> str:
    client = ApiClient(base_url="http://testserver/api", transport=httpx.MockTransport(lambda _: httpx.Response(status, text=body)))
    mcp_client.set_client(client)
    try:
        return await _error(tool, **args)
    finally:
        mcp_client.set_client(None)
        await client.aclose()


async def test_a_non_json_body_is_never_quoted():
    for tool in ("get_historical_emissions", "get_co2_concentration"):
        text = await _with_response(400, "<html>secret detail</html>", tool)
        assert NO_DETAIL in text and "secret" not in text


async def test_a_server_error_stays_withheld():
    text = await _with_response(500, "secret detail", "get_historical_emissions")
    assert text == "Error executing tool get_historical_emissions"


async def test_a_crash_stays_withheld(monkeypatch):
    def crash():
        raise RuntimeError("secret detail")

    monkeypatch.setattr("mcp_server.tools.historical.get_client", crash)
    monkeypatch.setattr("mcp_server.tools.historical.fetch_country_lists", crash)
    assert await _error("get_historical_emissions") == "Error executing tool get_historical_emissions"


@pytest.mark.parametrize("body", ["[]", "{}", '{"detail": null}', '{"detail": []}', '{"detail": [1]}', '{"detail": [{"loc": [], "msg": ""}]}', "oops"])
def test_error_detail_falls_back_on_any_unexpected_shape(body):
    assert error_detail(httpx.Response(422, text=body)) == NO_DETAIL


async def test_the_share_ranking_summary_carries_each_countrys_share_of_that_year(climate_client):
    from mcp_server.tools.climate import get_country_cumulative_share

    body = await get_country_cumulative_share()
    for top, row in zip(body["summary"]["top"], body["rows"]):
        assert top["annual_share_pct"] == round(row["annual_share_pct"], 2)


async def test_every_result_is_compact_json_and_nothing_else_changes(api_client):
    async with Client(mcp) as client:
        for name, args in (("list_countries", {}), ("get_historical_emissions", {"countries": ["China"]}), ("get_top_emitters", {})):
            result = await client.call_tool(name, args)
            text = result.content[0].text
            assert text == json.dumps(json.loads(text), ensure_ascii=False, separators=(",", ":")), name
            assert result.structured_content in (None, json.loads(text)), name


@pytest.mark.parametrize("text", ["plain text", "{not json", "", "[broken"])
def test_text_that_is_not_json_is_left_alone(text):
    assert _compact(text) == text


def test_compacting_keeps_every_value():
    value = {"a": [1.0, 2.5, None, True, 12417.493, 1e-07], "b": "CO₂\n line", "c": {}}
    assert json.loads(_compact(json.dumps(value, indent=2))) == value
