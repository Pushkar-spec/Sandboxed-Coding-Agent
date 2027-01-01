import copy
from typing import Any

import pytest
from config_validator import validate_config


def _base_config() -> dict[str, Any]:
    return {
        "app_name": "orders-service",
        "port": 8080,
        "workers": 2,
        "environment": "testing",
        "database": {
            "host": "localhost",
            "port": 5432,
            "name": "orders_test",
        },
    }


def test_port_and_worker_exact_inclusive_boundaries() -> None:
    low = _base_config()
    low["port"] = 1
    low["workers"] = 1
    low["database"]["port"] = 65535
    res_low = validate_config(low)
    assert res_low["port"] == 1
    assert res_low["workers"] == 1
    assert res_low["database"]["port"] == 65535

    high = _base_config()
    high["port"] = 65535
    high["workers"] = 32
    high["environment"] = "production"
    high["debug"] = False
    high["host"] = "0.0.0.0"
    high["database"]["port"] = 1
    res_high = validate_config(high)
    assert res_high["port"] == 65535
    assert res_high["workers"] == 32
    assert res_high["host"] == "0.0.0.0"


def test_port_and_worker_outside_boundaries_rejected() -> None:
    for bad_port in (0, -1, 65536, False, "8080"):
        cfg = _base_config()
        cfg["port"] = bad_port
        with pytest.raises(ValueError, match="(?i)port"):
            validate_config(cfg)

        db_cfg = _base_config()
        db_cfg["database"]["port"] = bad_port
        with pytest.raises(ValueError, match="(?i)port"):
            validate_config(db_cfg)

    for bad_workers in (0, -2, 33, True, 4.0):
        cfg = _base_config()
        cfg["workers"] = bad_workers
        with pytest.raises(ValueError, match="(?i)workers"):
            validate_config(cfg)


def test_strict_ipv4_host_validation_cases() -> None:
    for bad_host in (
        "",
        " 127.0.0.1 ",
        "::1",
        "127.0.0.1/24",
        "192.168.1",
        "192.168.001.1",
        "localhost",
        127001,
    ):
        cfg = _base_config()
        cfg["host"] = bad_host
        with pytest.raises(ValueError, match="(?i)host"):
            validate_config(cfg)


def test_missing_each_required_top_level_and_database_field() -> None:
    for field in ("app_name", "workers", "environment", "database"):
        cfg = _base_config()
        del cfg[field]
        with pytest.raises(ValueError, match=f"(?i){field}"):
            validate_config(cfg)

    for db_field, pattern in (("host", r"(?i)host"), ("port", r"(?i)port")):
        cfg = _base_config()
        del cfg["database"][db_field]
        with pytest.raises(ValueError, match=pattern):
            validate_config(cfg)


def test_empty_strings_and_missing_nested_database_fields_rejected() -> None:
    blank_app = _base_config()
    blank_app["app_name"] = "   "
    with pytest.raises(ValueError, match="(?i)app_name"):
        validate_config(blank_app)

    missing_db_name = _base_config()
    del missing_db_name["database"]["name"]
    with pytest.raises(ValueError, match="(?i)name"):
        validate_config(missing_db_name)

    blank_db_host = _base_config()
    blank_db_host["database"]["host"] = ""
    with pytest.raises(ValueError, match="(?i)host"):
        validate_config(blank_db_host)

    bad_db_type = _base_config()
    bad_db_type["database"] = "postgres://localhost/db"
    with pytest.raises(ValueError, match="(?i)database"):
        validate_config(bad_db_type)


def test_non_dict_root_and_optional_explicit_none_rejected() -> None:
    bad_root: Any = ["not", "a", "dict"]
    with pytest.raises(ValueError):
        validate_config(bad_root)

    none_host = _base_config()
    none_host["host"] = None
    with pytest.raises(ValueError, match="(?i)host"):
        validate_config(none_host)

    none_debug = _base_config()
    none_debug["debug"] = None
    with pytest.raises(ValueError, match="(?i)debug"):
        validate_config(none_debug)


def test_production_accepts_valid_config_when_debug_omitted_or_false() -> None:
    cfg = _base_config()
    cfg["environment"] = "production"
    cfg["workers"] = 2

    normalized = validate_config(cfg)
    assert normalized["environment"] == "production"
    assert normalized["debug"] is False
    assert normalized["workers"] == 2


def test_debug_true_allowed_in_development_and_testing() -> None:
    for env in ("development", "testing"):
        cfg = _base_config()
        cfg["environment"] = env
        cfg["debug"] = True
        cfg["workers"] = 1
        normalized = validate_config(cfg)
        assert normalized["debug"] is True
        assert normalized["workers"] == 1


def test_deep_immutability_against_caller_and_return_mutations() -> None:
    raw = _base_config()
    snapshot = copy.deepcopy(raw)

    normalized = validate_config(raw)
    assert raw == snapshot

    raw["database"]["name"] = "changed_after"
    assert normalized["database"]["name"] == "orders_test"
