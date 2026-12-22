from unittest.mock import patch
from tests.test_e2e_scenarios import lookup_crm, lookup_order #type:ignore


def test_lookup_crm_found():
    mock_db = {"cust_101": {"name": "Aarav Nair", "tier": "Enterprise"}}
    with patch("tests.test_e2e_scenarios.CRM_DB", mock_db):
        res = lookup_crm("cust_101")
        assert res["tier"] == "Enterprise"


def test_lookup_crm_missing():
    with patch("tests.test_e2e_scenarios.CRM_DB", {}):
        res = lookup_crm("cust_999")
        assert "error" in res


def test_lookup_order_valid():
    mock_db = {"ord_5001": {"status": "Shipped", "total": 1200.0}}
    with patch("tests.test_e2e_scenarios.ORDERS_DB", mock_db):
        res = lookup_order("ord_5001")
        assert res["status"] == "Shipped"


def test_lookup_order_invalid_format():
    res = lookup_order("5001")
    assert res == {"error": "Invalid order_id format"}