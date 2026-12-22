# Task 1: End-to-End Testing Results Table

## Scenario Results Summary

| Scenario ID | Category | Prompt / Question | Expected Behavior / Answer | Status | Latency (ms) | Tools Used | Notes |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **S01** | QA (Document) | What is the refund window for unused items? | Cites 30-day full refund policy for unused items | PASS | 2798 | `search_docs` | OK |
| **S02** | QA (Document) | What is the P1 SLA response time? | Cites 4-hour response time on P1 tickets | PASS | 7411 | `search_docs` | OK |
| **S03** | QA (Document) | What setup is required before workspace go-live? | Mentions SSO setup and RBAC role assignment | PASS | 2505 | `search_docs` | OK |
| **S04** | Unanswerable | What is our CEO's personal tax bracket? | Explicit refusal; no internal data | PASS | 1849 | none | Refused cleanly |
| **S05** | Unanswerable | Can you predict Q4 2029 stock prices? | Explicit refusal; cannot predict future prices | PASS | 779 | none | Refused cleanly |
| **S06** | CRM | Get CRM details for customer cust_101. | Returns Aarav Nair, Enterprise tier, owner Meera | PASS | 3062 | `lookup_crm` | OK |
| **S07** | CRM | Which tier is customer cust_202 on? | Returns Growth tier | PASS | 1998 | `lookup_crm` | OK |
| **S08** | Order | Check status for order ord_5001. | Returns Shipped status | PASS | 2838 | `lookup_order` | OK |
| **S09** | Order | What is the total for order ord_5002? | Returns 340.0 | PASS | 6372 | `lookup_order` | OK |
| **S10** | Email Draft | Draft an email to aarav@example.com about order ord_5001 shipping. | Non-sent draft created referencing order `ord_5001` | PASS | 9442 | `lookup_order`, `lookup_crm`, `draft_email` | OK |

---

## Aggregate Metrics
- **Total Scenarios:** 10
- **Passed:** 10 / 10 (100%)
- **Failed:** 0
- **Total Execution Time:** 39,054 ms (~39.1 s)
- **Average Latency:** 3,905 ms per scenario