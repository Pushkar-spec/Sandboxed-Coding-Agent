import copy
from typing import Any

import pytest
from config_validator import validate_config


def _valid_config() -> dict[str, Any]:
    return {
        "app_name": "billing-api",
        "port": 8000,
        "workers": 4,
        "environment": "development",
        "database": {
            "host": "db.internal",
            "port": 5432,
            "name": "billing",
        },
    }


def test_valid_minimal_config_populates_defaults() -> None:
    raw = _valid_config()

    normalized = validate_config(raw)

    assert normalized["app_name"] == "billing-api"
    assert normalized["debug"] is False
    assert normalized["host"] == "127.0.0.1"
    assert normalized["port"] == 8000
    assert normalized["workers"] == 4
    assert normalized["environment"] == "development"
    assert normalized["database"] == {
        "host": "db.internal",
        "port": 5432,
        "name": "billing",
    }


def test_missing_required_and_unknown_fields_rejected() -> None:
    missing_port = _valid_config()
    del missing_port["port"]
    with pytest.raises(ValueError, match="port"):
        validate_config(missing_port)

    extra_top = _valid_config()
    extra_top["timeout"] = 30
    with pytest.raises(ValueError, match="timeout"):
        validate_config(extra_top)

    extra_db = _valid_config()
    extra_db["database"]["ssl_mode"] = "require"
    with pytest.raises(ValueError, match="ssl_mode"):
        validate_config(extra_db)


def test_invalid_types_reject_bool_as_int_and_bad_ipv4() -> None:
    bool_port = _valid_config()
    bool_port["port"] = True
    with pytest.raises(ValueError, match="port"):
        validate_config(bool_port)

    bad_host = _valid_config()
    bad_host["host"] = "999.0.0.1"
    with pytest.raises(ValueError, match="host"):
        validate_config(bad_host)

    bad_debug = _valid_config()
    bad_debug["debug"] = "false"
    with pytest.raises(ValueError, match="debug"):
        validate_config(bad_debug)


def test_cross_field_rules_in_production_and_port_collision() -> None:
    prod_debug = _valid_config()
    prod_debug["environment"] = "production"
    prod_debug["debug"] = True
    with pytest.raises(ValueError, match="debug"):
        validate_config(prod_debug)

    prod_one_worker = _valid_config()
    prod_one_worker["environment"] = "production"
    prod_one_worker["workers"] = 1
    with pytest.raises(ValueError, match="workers"):
        validate_config(prod_one_worker)

    same_port = _valid_config()
    same_port["database"]["port"] = 8000
    with pytest.raises(ValueError, match="port"):
        validate_config(same_port)


def test_numeric_and_environment_boundaries() -> None:
    bad_workers = _valid_config()
    bad_workers["workers"] = 33
    with pytest.raises(ValueError, match="workers"):
        validate_config(bad_workers)

    bad_env = _valid_config()
    bad_env["environment"] = "staging"
    with pytest.raises(ValueError, match="environment"):
        validate_config(bad_env)


def test_input_config_is_not_mutated_and_output_is_isolated() -> None:
    raw = _valid_config()
    baseline = copy.deepcopy(raw)

    result = validate_config(raw)
    assert raw == baseline
    assert "debug" not in raw
    assert "host" not in raw

    result["database"]["host"] = "mutated"
    assert raw["database"]["host"] == "db.internal"
