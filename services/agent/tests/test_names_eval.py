"""The checks of evals/run_names.py (the script itself calls a real model and is run by hand)."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "evals"))

import run_names  # noqa: E402

from agent.regions import COUNTRIES  # noqa: E402


@pytest.mark.parametrize("text, finish, bad", [
    ("Germany fell 21.8 Mt and Taiwan 18.7 Mt.", "stop", []), ("**Germany** and **Taiwan**: see above (Mt)", "stop", []),
    ("Germany fell, then Taiwain.", "stop", ["Taiwan"]), ("Germany fell, then Taiw an.", "stop", ["Taiwan"]),
    ("Germany fell, followed by Taiw", "stop", ["Taiwan", "(ends early)"]), ("Germany and Taiwan fell", "length", ["(ends early)"]), ("Taiwan fell.", "stop", ["Germany"]),
])
def test_a_wrong_name_or_an_early_end_is_found(text, finish, bad):
    assert run_names.problems(["Germany", "Taiwan"], text, finish) == bad


def test_the_questions_cover_the_sensitive_names_and_with_all_every_country():
    asked = run_names.questions(False)
    assert all((["Germany", "Taiwan", "Colombia", "Japan"], s) in asked for s in (True, False))
    assert set(run_names.IN_DATASET) <= COUNTRIES and not set(run_names.NOT_IN_DATASET) & COUNTRIES
    assert COUNTRIES <= {n for names, _ in run_names.questions(True) for n in names}
    assert '"country": "Taiwan"' in run_names.payload(asked[0][0])  # as the data spells it: the agent's workaround is not applied


@pytest.mark.parametrize("workaround, sent, bad", [(True, "TAIWAN", []), (False, "Taiwan", ["Taiwan"])])
async def test_the_workaround_is_applied_only_when_asked(workaround, sent, bad):
    from langchain_core.messages import AIMessage

    from .fakes import ScriptedChatModel

    llm = ScriptedChatModel([AIMessage("Germany and TAIWAN fell.")])
    got = await run_names.ask(llm, ["Germany", "Taiwan"], False, workaround)
    assert f'"country": "{sent}"' in llm.last_messages[-1].content and got["problems"] == bad
