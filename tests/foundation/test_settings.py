import pytest


def test_parse_dotenv_reads_lines_without_a_file():
    from fact_extractor.settings import parse_dotenv

    assert parse_dotenv("# c\nexport A='x y'\nB=2\nbad\n") == {"A": "x y", "B": "2"}


def test_the_provider_defaults_to_openai_with_its_model_and_key():
    from fact_extractor.settings import Settings

    s = Settings.from_mapping({"OPENAI_API_KEY": "k"})
    assert (s.provider, s.model, s.has_api_key, s.has_openai_key, s.api_key_name) == ("openai", "gpt-6-luna", True, True, "OPENAI_API_KEY")


def test_an_unknown_provider_is_refused_naming_the_allowed_ones():
    from fact_extractor.settings import Settings

    with pytest.raises(ValueError, match="openai, anthropic"):
        Settings.from_mapping({"FACT_EXTRACTOR_PROVIDER": "gemini"})


def test_the_anthropic_provider_has_its_own_default_model_and_key():
    from fact_extractor.settings import Settings

    only_openai = Settings.from_mapping({"FACT_EXTRACTOR_PROVIDER": "anthropic", "OPENAI_API_KEY": "k"})
    assert (only_openai.model, only_openai.has_api_key, only_openai.has_openai_key, only_openai.api_key_name) == (
        "claude-haiku-5-5", False, True, "ANTHROPIC_API_KEY")
    both = Settings.from_mapping({"FACT_EXTRACTOR_PROVIDER": "anthropic", "ANTHROPIC_API_KEY": "a"})
    assert (both.has_api_key, both.has_openai_key) == (True, False)


def test_the_model_setting_wins_but_must_belong_to_the_provider():
    from fact_extractor.settings import Settings

    assert Settings.from_mapping({"FACT_EXTRACTOR_MODEL": "gpt-6.2-sol"}).model == "gpt-6.2-sol"
    with pytest.raises(ValueError, match="anthropic model"):
        Settings.from_mapping({"FACT_EXTRACTOR_MODEL": "claude-haiku-5-5"})
    with pytest.raises(ValueError, match="openai model"):
        Settings.from_mapping({"FACT_EXTRACTOR_PROVIDER": "anthropic", "FACT_EXTRACTOR_MODEL": "gpt-6-luna"})


def test_with_provider_redoes_the_model_and_the_key():
    from fact_extractor.settings import Settings

    s = Settings.from_mapping({"ANTHROPIC_API_KEY": "a"})
    assert not s.has_api_key
    t = s.with_provider("anthropic")
    assert (t.provider, t.model, t.has_api_key) == ("anthropic", "claude-haiku-5-5", True)
    assert t.with_provider("openai").model == "gpt-6-luna"
    with pytest.raises(ValueError, match="openai model"):
        Settings.from_mapping({"FACT_EXTRACTOR_MODEL": "gpt-6-luna"}).with_provider("anthropic")
