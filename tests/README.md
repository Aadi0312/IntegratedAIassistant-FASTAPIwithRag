# Integrated AI Assistant

## Purpose
An enterprise assistant built with FastAPI and the Gemini API that answers grounded policy questions, queries CRM and order records via tool calling, refuses unanswerable prompts, and drafts emails for human review.

## Architecture
UI -> FastAPI -> Gemini API (`gemini-3.8-flash`), with retrieval from a Vector Store, CRM Tool, and PostgreSQL for orders/persistence.

## Environment Variables
- `GEMINI_API_KEY`: Gemini Developer API key
- `GEMINI_MODEL`: Default `gemini-3.8-flash`
- `DATABASE_URL`: PostgreSQL connection string
- `VECTOR_STORE_URL`: Vector store endpoint/path

## Setup Steps
1. `python -m venv .venv && source .venv/bin/activate`
2. `pip install -r requirements.txt`
3. Copy `.env.example` to `.env` and populate secrets.

## How to Run
- API: `uvicorn app.main:app --reload`
- Unit tests: `pytest tests/test_tools_mocked.py -v`
- E2E tests: `python tests/test_e2e_scenarios.py`

## Example Questions
- "What is the refund window for unused items?"
- "Get CRM details for customer cust_101."
- "Check status for order ord_5001."
- "Draft an email to aarav@example.com about order ord_5001 shipping."
- "What is our CEO's personal tax bracket?" (expected refusal)