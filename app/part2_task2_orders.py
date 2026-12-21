import os
import psycopg2
from psycopg2.extras import RealDictCursor

PG_READONLY_DSN = os.getenv(
    "PG_READONLY_DSN",
    "postgresql://assistant_ro:MyNewPassword123@127.0.0.1:5432/assistant_orders",
)


def _get_conn():
    return psycopg2.connect(PG_READONLY_DSN)


def get_order_status(order_id: int, logged_in_customer_id: int | None = None) -> dict:
    """Get order status, shipped date, total amount, and line items using parameterised SQL."""
    try:
        with _get_conn() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                SELECT order_id, customer_id, status, shipped_date, total_amount
                FROM orders
                WHERE order_id = %s
                """,
                (order_id,),
            )
            order = cur.fetchone()
            if not order:
                return {"error": f"Order {order_id} was not found."}

            # Bonus Challenge: prevent revealing another customer's order
            if logged_in_customer_id is not None and order["customer_id"] != logged_in_customer_id:
                return {
                    "error": f"Access denied: Order {order_id} does not belong to the logged-in user (customer {logged_in_customer_id})."
                }

            cur.execute(
                """
                SELECT product_name, quantity, unit_price
                FROM order_items
                WHERE order_id = %s
                """,
                (order_id,),
            )
            items = []

            for row in cur.fetchall():
                item = dict(row)
                item["unit_price"] = float(item["unit_price"])
                items.append(item)

          
            result = dict(order)
            result["shipped_date"] = str(result["shipped_date"]) if result["shipped_date"] else None
            result["total_amount"] = float(result["total_amount"])
            result["items"] = items
            return result
    except Exception as exc:
        return {"error": f"Database error while fetching order {order_id}: {exc}"}


def get_customer_orders(customer_id: int, logged_in_customer_id: int | None = None) -> dict:
    """List all orders belonging to a specific customer using parameterised SQL."""
    # Bonus Challenge: prevent viewing another customer's orders
    if logged_in_customer_id is not None and customer_id != logged_in_customer_id:
        return {
            "error": f"Access denied: You are not authorized to view orders for customer {customer_id}."
        }

    try:
        with _get_conn() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                SELECT order_id, status, shipped_date, total_amount
                FROM orders
                WHERE customer_id = %s
                ORDER BY order_id DESC
                """,
                (customer_id,),
            )
            orders = []
            for row in cur.fetchall():
                item = dict(row)
                item["shipped_date"] = str(item["shipped_date"]) if item["shipped_date"] else None
                item["total_amount"] = float(item["total_amount"])
                orders.append(item)
            return {"customer_id": customer_id, "orders": orders}
    except Exception as exc:
        return {"error": f"Database error while fetching orders for customer {customer_id}: {exc}"}