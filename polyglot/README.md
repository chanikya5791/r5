# ShopLite Polyglot

This fixture uses the `polyglot/` source paths plus r5's `e2e/tests/polyglot.spec.ts`. The original ShopLite implementation remains available separately at the repository roots.

| Repo | Language | Responsibility |
| --- | --- | --- |
| r1 | JavaScript | Storefront and same-origin proxy |
| r2 | Java 21 + Spring Boot | Orders, PostgreSQL work queue, fulfillment orchestration |
| r3 | Go | Inventory API, persistent catalog state and idempotent reservations |
| r4 | Rust | Polling worker and fulfillment dispatch |
| r5 | TypeScript | Playwright UI workflow and the business requirement source |
| r6 | Python / Flask | Delivery profile API backed by SQLite |
| r7 | Ruby | HTTP integration suite and CanaryQA requirement graph assertions |

## Workflow and external dependencies

- `POST /orders/preview` calls `GET /profiles/{id}` in Python and `POST /availability` in Go, returning array-valued availability and channels. Requests use `Content-Type`, `X-Request-Id`, and `X-Customer-Id`.
- `POST /orders` stores a pending order in PostgreSQL. The Rust worker calls `GET /work/next` and `PUT /work/{id}`. Java calls `PUT /reservations/{orderId}` in Go and persists the final status in PostgreSQL. Go stores reservation IDs and inventory together in an atomically replaced JSON file.
- Catalog `PATCH /inventory/{sku}` changes stock. Profiles `PUT /profiles/{id}` saves preferences and `DELETE /profiles/{id}` clears them. Orders `GET /orders/{id}` reads the order and `DELETE /orders/{id}` cancels a pending order.
- Run only on loopback with synthetic data. Customer IDs are fixture identifiers and the worker routes are local fixture interfaces.

## Local verification

With sibling checkouts r1 through r7, Java 21, Maven, Go 1.22+, Rust, Python 3, Node, Ruby with Minitest, Chromium for r5's pinned Playwright, and a dedicated local PostgreSQL database:

1. Set `SHOPLITE_JDBC_URL` and `SHOPLITE_DB_USER` for that dedicated database. Set `SPRING_DATASOURCE_PASSWORD` through the environment if needed.
2. Run `bash r5/polyglot/verify.sh` from the parent directory or by absolute path. All services listen on loopback. The script uses temporary storage for Go and Python and installs Flask into a temporary virtual environment.
3. For the CanaryQA document ingestion test, set `CANARYQA_TOKEN` for a local account with catalog write access, then run `ruby r7/polyglot/requirements_graph_test.rb`. It creates or reuses the local ShopLite Polyglot product, ingests [requirements.md](requirements.md) twice with the model disabled, and checks requirement identity, source provenance, acceptance criteria, and API trace links.
