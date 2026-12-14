Milestone 1 — News ingestion. Collect a small number of reliable news feeds and official exchange/company announcements. Store raw records and timestamps.



Milestone 2 — NLP pipeline. Implement normalization, deduplication, entity extraction, entity resolution, and event classification.



Milestone 3 — Relationship detection. Convert extracted entities and classified events into typed, evidence-backed relationship records.



Milestone 4 — Neo4j graph. Create constraints, indexes, repositories, and queries to find companies affected by an event.



Milestone 5 — Market features. Connect a legitimate market-data source and calculate relative volume, VWAP, ATR, RSI, trend, and sector context.



Milestone 6 — Signal scoring. Combine event type, source quality, novelty, graph exposure, and market confirmation. Generate explainable alerts.



Milestone 7 — Historical evaluation. Replay old news with point-in-time market data, account for transaction costs and slippage, and measure performance without look-ahead leakage.



Milestone 8 — Scale and monitoring. Add streaming infrastructure, retries, dead-letter handling, latency metrics, and independent workers.


browser_worker/
│
├── main.py
│
├── browser/
│   └── chromium_cdp_worker.py   # Your existing class
│
├── services/
│   ├── browser_service.py       # Job execution
│   └── extraction_service.py    # Trafilatura extraction
│
├──scheduler/
│   ├── __init__.py
│   ├── scheduler.py
│   ├── job_registry.py
│   ├── job_config.py
│   ├── job_runner.py
│   └── execution_tracker.py
├── connectors/
│   ├── website_a.py
│   ├── website_b.py
│   ├── website_c.py
│   ├── website_d.py
│   ├── website_e.py
│   ├── website_f.py
│   └── website_g.py
│
└── api/
    └── routes.py                # FastAPI endpoints