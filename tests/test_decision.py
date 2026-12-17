from types import SimpleNamespace as NS

import anthropic
import httpx
import pytest

from tradingbot.decision import DecisionEngine, extract_json, parse_decision


def text_block(t):
    return NS(type="text", text=t)


def response(stop_reason="end_turn", content=None, **kw):
    return NS(stop_reason=stop_reason, content=content or [], model="claude-opus-5-5",
              usage=NS(input_tokens=10, output_tokens=5), _request_id="req_1", **kw)


class FakeMessages:
    def __init__(self, responses=None, exc=None):
        self.responses = list(responses or [])
        self.exc = exc
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if self.exc:
            raise self.exc
        return self.responses.pop(0)


def engine(fake):
    client = NS(beta=NS(messages=fake))
    return DecisionEngine(client=client)


GOOD = '{"action": "BUY", "instrument": "eur/usd", "taille": 1000, "stop": 1.09, "raison": "tendance"}'


def test_extract_json_variants():
    assert extract_json("Analyse...\n" + GOOD)["action"] == "BUY"
    assert extract_json("```json\n" + GOOD + "\n```")["taille"] == 1000
    nested = 'texte {"a": 1} puis {"action": "HOLD", "x": {"y": 2}, "raison": "r"}'
    assert extract_json(nested)["action"] == "HOLD"
    with pytest.raises(ValueError):
        extract_json("pas de json")


def test_parse_decision_normalises_and_falls_back_to_hold():
    d = parse_decision(GOOD)
    assert d.instrument == "EUR_USD" and d.taille == 1000
    assert parse_decision('{"action": "YOLO"}').action == "HOLD"
    assert parse_decision('{"action": "BUY", "raison": "sans instrument"}').action == "HOLD"


def test_engine_request_shape_and_decision():
    fake = FakeMessages([response(content=[text_block("Je recherche."), text_block(GOOD)])])
    d, meta = engine(fake).decide("REGLES", "LECONS", {"q": 1}, [{"ts": "x"}])
    assert d.action == "BUY"
    call = fake.calls[0]
    assert call["model"] == "claude-opus-5-5"
    assert call["tools"][0]["type"] == "web_search_20260318"
    assert call["thinking"] == {"type": "adaptive"}
    assert call["fallbacks"] == "default"
    assert "REGLES" in call["system"][0]["text"] and "LECONS" in call["system"][0]["text"]
    assert '"q": 1' in call["messages"][0]["content"]
    assert meta["request_id"] == "req_1"


def test_engine_continues_after_pause_turn():
    fake = FakeMessages([response("pause_turn", [text_block("...")]), response(content=[text_block(GOOD)])])
    d, _ = engine(fake).decide("r", "l", {}, [])
    assert d.action == "BUY"
    assert len(fake.calls) == 2
    assert fake.calls[1]["messages"][-1]["role"] == "assistant"


@pytest.mark.parametrize("stop", ["refusal", "max_tokens"])
def test_engine_holds_on_refusal_or_truncation(stop):
    fake = FakeMessages([response(stop, [text_block(GOOD)], stop_details=NS(category="cyber"))])
    assert engine(fake).decide("r", "l", {}, [])[0].action == "HOLD"


def test_engine_holds_on_api_error():
    exc = anthropic.APIConnectionError(request=httpx.Request("POST", "https://api.anthropic.com"))
    d, meta = engine(FakeMessages(exc=exc)).decide("r", "l", {}, [])
    assert d.action == "HOLD" and "error" in meta


def test_engine_includes_method_and_objective():
    good = '{"action": "BUY", "instrument": "EUR_USD", "taille": 1000, "stop": 1.09, "objectif": 1.12, "raison": "x"}'
    fake = FakeMessages([response(content=[text_block(good)])])
    d, _ = engine(fake).decide("R", "L", {}, [], "METHODE ICT")
    assert d.objectif == 1.12
    system = fake.calls[0]["system"][0]["text"]
    assert "METHODE ICT" in system and '"objectif"' in system


def tool_use(inst, id_="tu_1"):
    return NS(type="tool_use", id=id_, name="analyser_instrument", input={"instrument": inst})


def test_engine_runs_analysis_tool_then_decides():
    final = ('{"action": "BUY", "instrument": "XOM", "taille": 16, "stop": 96, "objectif": 115, '
             '"etoiles": 5, "theme": "Petrole-Hausse", "raison": "B: 1-5"}')
    fake = FakeMessages([
        response("tool_use", [text_block("Je vérifie XOM."), tool_use("XOM")]),
        response(content=[text_block(final)]),
    ])
    seen = []
    eng = engine(fake)
    eng.tool_handler = lambda inst: seen.append(inst) or {"instrument": inst, "ask": 100.0}
    d, meta = eng.decide("R", "L", {}, [])
    assert seen == ["XOM"] and meta["analyses"] == ["XOM"]
    assert d.etoiles == 5 and d.theme == "petrole-hausse"
    assert any(t.get("name") == "analyser_instrument" for t in fake.calls[0]["tools"])
    result = fake.calls[1]["messages"][-1]["content"][0]
    assert result["type"] == "tool_result" and result["tool_use_id"] == "tu_1" and '"ask": 100.0' in result["content"]


def test_engine_tool_errors_and_limit():
    from tradingbot.decision import MAX_TOOL_CALLS
    calls = [response("tool_use", [tool_use(f"T{i}", f"id{i}")]) for i in range(MAX_TOOL_CALLS + 1)]
    fake = FakeMessages(calls + [response(content=[text_block('{"action": "HOLD", "raison": "rien"}')])])
    eng = engine(fake)

    def handler(inst):
        if inst == "T0":
            raise RuntimeError("ticker inconnu")
        return {"ok": inst}

    eng.tool_handler = handler
    d, meta = eng.decide("R", "L", {}, [])
    assert d.action == "HOLD" and len(meta["analyses"]) == MAX_TOOL_CALLS
    first = fake.calls[-1]["messages"][2]["content"][0]  # la liste de messages est partagée
    assert first["is_error"] and "ticker inconnu" in first["content"]
    last = fake.calls[-1]["messages"][-1]["content"][0]
    assert last["is_error"] and "limite" in last["content"]


def test_engine_without_handler_has_no_custom_tool():
    fake = FakeMessages([response(content=[text_block('{"action": "HOLD", "raison": "r"}')])])
    engine(fake).decide("R", "L", {}, [])
    assert [t["name"] for t in fake.calls[0]["tools"]] == ["web_search"]


def test_invalid_star_rating_becomes_hold():
    assert parse_decision('{"action": "BUY", "instrument": "XOM", "etoiles": 7, "raison": "x"}').action == "HOLD"
