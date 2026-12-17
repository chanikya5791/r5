# Local fixture runner (r5)
This launches only fresh sibling checkouts and binds to loopback. It never clones or changes a checked-out branch, targets deployed systems, or reuses existing databases. Use Python 3, a Python venv with dependencies installed from r3/r6, Node/npm with r1/r4 dependencies installed, JDK 21 + Maven for the r2 JAR, Go and grpcurl (on PATH) for r9. From r2: `mvn -DskipTests package`. Read the service READMEs for exact setup. Startup does not install dependencies itself.

Create a **fresh disposable Kafka KRaft broker**, with a distinct loopback-only advertised port (for example 48120) and newly created temporary data, and provision the test topics from r2/r4. Start it for this run only; do not use the existing ShopLite Kafka or share its topics. The runner accepts only an explicit non-default loopback broker port, cannot attest broker ownership or data freshness, and will not provision or stop a broker it did not start. Shut down that broker and remove its temporary data yourself after the run. Use no production URLs or credentials.

```
python3 run.py /absolute/path/to/fixture-root --fixture-kafka-port 48120 --check
python3 run.py /absolute/path/to/fixture-root --fixture-kafka-port 48120
```

The second form waits for Ctrl+C, which stops only this run’s owned service groups. `--base-port 48200` moves service ports together. Each run supplies new state directories, a unique Kafka consumer group and fixture-only credentials. A failed startup leaves its own logs; successful runs remove their own temporary state unless `--keep-state` is set. Reset means stopping this stack, discarding its Kafka instance, and starting with fresh state, not wiping another checkout. HTTP and protocol checks establish readiness only; report functional tests individually via r17. Suggested browser lane variables are UI_URL, OPERATOR_URL and ALLOW_SHOPLITE_TEST_WRITES=1 only against this disposable fixture.

For automatic broker ownership, install Kafka 4.x command-line tools and omit `--fixture-kafka-port`. The runner formats a fresh KRaft volume, binds broker/controller to loopback, uses a random cluster ID and tears the broker down with the stack. Use `--kafka-port` to choose a different pair. The manual broker setup above is an alternative for an already isolated broker.

The Java JAR is copied into the run directory before launch and its SHA-256 printed. Rebuilding Maven’s `target` while the fixture is running therefore does not corrupt the running app. Preserve the lockfile and the printed SHA if comparing runs.
