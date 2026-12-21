from fastapi import FastAPI, HTTPException

app = FastAPI(title="Mock CRM API", version="1.0.0")

CUSTOMERS = {
    1: {"id": 1, "name": "Aarav Sharma", "plan": "Pro", "email": "aarav@example.com", "city": "Chennai"},
    2: {"id": 2, "name": "Priya Nair", "plan": "Enterprise", "email": "priya@example.com", "city": "Bengaluru"},
    3: {"id": 3, "name": "Rahul", "plan": "Standard", "email": "rahul@example.com", "city": "Mumbai"},
    4: {"id": 4, "name": "Divya Menon", "plan": "Free", "email": "divya@example.com", "city": "Kochi"},
    5: {"id": 5, "name": "Karthik Raj", "plan": "Pro", "email": "karthik@example.com", "city": "Hyderabad"},
}


@app.get("/customers/{customer_id}")
def get_customer(customer_id: int):
    customer = CUSTOMERS.get(customer_id)
    if not customer:
        raise HTTPException(status_code=404, detail=f"Customer {customer_id} not found")
    return customer