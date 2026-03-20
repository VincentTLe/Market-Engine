from app.core.config import Settings


def test_settings_expose_documented_family_defaults() -> None:
    settings = Settings(database_url="sqlite+aiosqlite:///./data/test.db", log_level="DEBUG")

    assert settings.log_level == "DEBUG"
    assert settings.family_config["crypto"].evidence_decay_hours == 12
    assert settings.family_config["us_macro"].flow_large_trade_threshold_usd == 500
    assert settings.pipeline_manifest_directory == "./data/manifests"
    assert settings.demo_max_markets == 4
