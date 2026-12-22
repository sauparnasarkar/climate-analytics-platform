import pytest
from mcp.server.mcpserver.exceptions import ToolError

from mcp_server.resolution import (
    MAX_COUNTRIES,
    CountryLists,
    CountryResolutionError,
    resolve_countries,
    resolve_country,
)

LISTS = CountryLists(
    featured=["China", "United States"],
    expanded=["China", "United States", "Germany"],
    sovereign=["China", "United States", "Germany", "Congo", "Democratic Republic of Congo"],
)


def test_exact_match_resolves_unchanged():
    assert resolve_country("China", LISTS) == "China"


def test_close_typo_auto_resolves():
    assert resolve_country("Chinaa", LISTS) == "China"


def test_low_confidence_match_raises_not_in_dataset():
    with pytest.raises(CountryResolutionError, match="not among the countries in this dataset"):
        resolve_country("Freedonia", LISTS)


def test_known_country_outside_requested_scope_raises_case_four():
    # Germany is a real, resolvable country, but not in "featured" scope.
    with pytest.raises(CountryResolutionError, match="outside 'featured' scope"):
        resolve_country("Germany", LISTS, scope="featured")


def test_within_scope_passes():
    assert resolve_country("Germany", LISTS, scope="expanded") == "Germany"


def test_unknown_scope_raises_a_tool_error():
    with pytest.raises(ToolError):
        resolve_country("China", LISTS, scope="bogus")


def test_a_list_over_the_cap_is_refused_before_any_name_is_resolved():
    # The names don't exist: getting the count message proves none of them was looked up.
    with pytest.raises(CountryResolutionError, match="251 entries"):
        resolve_countries(["Nowhere"] * (MAX_COUNTRIES + 1), LISTS)


def test_a_list_at_the_cap_is_accepted():
    assert resolve_countries(["China"] * MAX_COUNTRIES, LISTS) == ["China"]


def test_repeats_collapse_after_resolution_keeping_first_seen_order():
    names = ["Germany", "United State", "China", "United States", "United states", "Germany"]
    assert resolve_countries(names, LISTS) == ["Germany", "United States", "China"]
