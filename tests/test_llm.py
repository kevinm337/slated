from types import SimpleNamespace as NS

import pytest

from slated import config
from slated.errors import LLMError
from slated.extraction.extractor import TOOL
from slated.llm import LLM, price
from slated.quality import cost_speed


def client(stop="tool_use", tokens=(1000, 100), content=None):
    sent = []
    block = NS(type="tool_use", name="record_events", input={"events": []})

    def create(**request):
        sent.append(request)
        return NS(stop_reason=stop, content=[block] if content is None else content,
                  usage=NS(input_tokens=tokens[0], output_tokens=tokens[1]))
    return NS(messages=NS(create=create)), sent


def test_call_is_forced_strict_and_measured(conn):
    fake, sent = client()
    with cost_speed.measured_run(conn, "run") as (run_id, record):
        assert LLM(fake, record, config.DEFAULT_MODEL).structured("extractor", "s", "c", TOOL) == {"events": []}
    assert sent[0]["tool_choice"] == {"type": "tool", "name": "record_events"}
    assert sent[0]["tools"][0]["strict"] is True
    call = conn.execute("SELECT * FROM llm_calls").fetchone()
    assert (call["tokens_in"], call["tokens_out"]) == (1000, 100)
    assert call["cost_usd"] == pytest.approx(0.00015)
    assert "1000 tokens in, 100 out, $0.0001" in cost_speed.report(conn, run_id)


@pytest.mark.parametrize("model", config.NO_FORCED_TOOL)
def test_models_that_refuse_forced_calls_get_auto(model):
    fake, sent = client()
    LLM(fake, lambda c: None, model).structured("extractor", "s", "c", TOOL)
    assert sent[0]["tool_choice"] == {"type": "auto"}


@pytest.mark.parametrize("stop, content", [("max_tokens", None), ("refusal", None), ("end_turn", [])])
def test_unusable_answer_is_a_failure_not_an_empty_page(stop, content):
    fake, _ = client(stop, content=content)
    with pytest.raises(LLMError):
        LLM(fake, lambda c: None, "m").structured("extractor", "s", "c", TOOL)


def test_budget_stops_further_calls():
    fake, sent = client(tokens=(1000, 100))
    llm = LLM(fake, lambda c: None, config.DEFAULT_MODEL, budget=0.0001)
    llm.structured("extractor", "s", "c", TOOL)
    with pytest.raises(LLMError, match="budget"):
        llm.structured("extractor", "s", "c", TOOL)
    assert len(sent) == 1


def test_large_prompts_use_the_higher_price_and_unknown_models_have_none():
    assert price("claude-haiku-5-5", 200_000, 0) == pytest.approx(0.10)
    assert price("other", 1, 1) is None


def test_every_tool_schema_is_strict_enough():
    from slated.extraction import commitment_scorer, date_normalizer, extractor
    from slated.ingestion import document_reader, injection_guard, page_classifier, source_finder
    from slated.knowledge import conflict_resolver, entity_linker
    from slated.product import ask, digest
    from slated.verification import corroborator, judge

    def walk(node):
        if isinstance(node, dict):
            if node.get("type") == "object":
                assert node["additionalProperties"] is False
                assert node["required"] == list(node["properties"])
            assert not {"minimum", "maximum", "minLength", "maxLength"} & set(node)
            [walk(v) for v in node.values()]
    modules = [commitment_scorer, date_normalizer, extractor, document_reader, injection_guard,
               page_classifier, source_finder, conflict_resolver, entity_linker, ask, digest,
               corroborator, judge]
    assert len(modules) == 13
    for module in modules:
        tools = [v for k, v in vars(module).items() if k.endswith("TOOL")]
        assert tools
        for definition in tools:
            assert definition["strict"] is True
            walk(definition["input_schema"])
