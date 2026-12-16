# ShopLite fulfillment lineage

| Repo | Role |
| --- | --- |
| r1 | Storefront. The cart's **Check fulfillment** action sends the product IDs and quantities. |
| r2 | Orders API. Fetches live stock and user preferences, persists placed orders in PostgreSQL, and publishes order events to Kafka. |
| r3 | Catalog API. Serves batch availability, product CRUD, order activity, and daily reports from MongoDB. |
| r4 | Jobs worker. Consumes Kafka events, reserves or releases MongoDB stock, updates PostgreSQL order state, and writes activity and daily summaries to MongoDB. |
| r5 | Compose stack and Playwright UI tests. |
| r6 | Users API. Stores users and delivery preferences in PostgreSQL. |
| r7 | Full-stack API tests. |

## Expected relationships

- `POST /orders/fulfillment-preview` calls `GET /users/me`, `GET /users/me/delivery-preferences`, and `POST /products/availability`.
- `GET /orders/{id}/context` reads the PostgreSQL order and calls `GET /users/{id}`, `GET /products/{id}/stock`, and `GET /activity`.
- `POST /orders` reads product details, writes the PostgreSQL order, and publishes `order.created`. The worker reserves stock and records item-level activity. `POST /orders/{id}/cancel` publishes `order.cancelled`, which can release stock.
- `PATCH /products/{id}` changes MongoDB inventory. `PUT /users/me/delivery-preferences` replaces the caller's preferences and `DELETE /users/me/delivery-preferences` clears them.
- `GET /reports/daily` reads a MongoDB summary that the worker builds from a UTC day of PostgreSQL orders.

The fulfillment request contains an `items` array. Its response contains `items` and `notificationChannels` arrays. Each line is `ready`, `shortfall`, or `missing`. The preview uses `Authorization`, `Content-Type`, `Accept`, `X-Request-Id`, and `X-ShopLite-Channel`. It neither places an order nor reserves stock. Notification channels describe preferences only.

For verification, run `tests/fulfillment.test.ts` in r7 and `e2e/tests/lineage.spec.ts` in r5 after starting the stack. Keep the configured worker delay when running r7's stock-race flows.
