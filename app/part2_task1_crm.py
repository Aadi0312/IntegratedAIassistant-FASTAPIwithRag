import os
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

CRM_BASE_URL = os.getenv("CRM_BASE_URL", "http://127.0.0.1:8001")


def _build_retry_session() -> requests.Session:
    session = requests.Session()
    retry = Retry(
        total=3,
        backoff_factor=0.5,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET"],
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("http://", adapter)
    session.mount("https://", adapter)
    return session


crm_session = _build_retry_session()


def get_customer_details(customer_id: int) -> dict:
    """Fetch customer name, plan, email, and city from the mock CRM API."""
    url = f"{CRM_BASE_URL}/customers/{customer_id}"
    try:
        resp = crm_session.get(url, timeout=5)
        if resp.status_code == 404:
            return {"error": f"Customer {customer_id} was not found in the CRM."}
        resp.raise_for_status()
        return resp.json()
    except requests.exceptions.Timeout:
        return {"error": f"CRM API timed out while looking up customer {customer_id}. Please try again later."}
    except requests.exceptions.RequestException as exc:
        return {"error": f"Unable to reach the CRM API for customer {customer_id}: {exc}"}