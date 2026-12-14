
market-intelligence/
├── README.md
├── pyproject.toml
├── .env.example
├── .gitignore
├── docker-compose.yml
├── Makefile
│
├── configs/
│   ├── app.yaml
│   ├── markets.yaml
│   ├── news_sources.yaml
│   ├── entity_types.yaml
│   ├── event_types.yaml
│   ├── relationship_rules.yaml
│   ├── technical_indicators.yaml
│   ├── signal_scoring.yaml
│   └── logging.yaml
│
├── apps/
│   ├── api/
│   │   ├── main.py
│   │   ├── dependencies.py
│   │   └── routes/
│   │       ├── health.py
│   │       ├── news.py
│   │       ├── entities.py
│   │       ├── graph.py
│   │       ├── market.py
│   │       ├── signals.py
│   │       └── outcomes.py
│   │
│   ├── dashboard/
│   │   ├── app.py
│   │   ├── pages/
│   │   │   ├── live_feed.py
│   │   │   ├── stock_intelligence.py
│   │   │   ├── graph_explorer.py
│   │   │   ├── signal_monitor.py
│   │   │   └── performance.py
│   │   └── components/
│   │       ├── news_card.py
│   │       ├── signal_card.py
│   │       └── market_chart.py
│   │
│   └── workers/
│       ├── news_ingestion.py
│       ├── news_processing.py
│       ├── relationship_writer.py
│       ├── market_data.py
│       ├── signal_engine.py
│       └── outcome_tracker.py
│
├── src/
│   └── market_intel/
│       ├── __init__.py
│       │
│       ├── common/
│       │   ├── config.py
│       │   ├── logging.py
│       │   ├── exceptions.py
│       │   ├── timestamps.py
│       │   ├── ids.py
│       │   └── enums.py
│       │
│       ├── ingestion/
│       │   ├── base.py
│       │   ├── scheduler.py
│       │   ├── rate_limiter.py
│       │   ├── retry.py
│       │   ├── news/
│       │   │   ├── rss.py
│       │   │   ├── news_api.py
│       │   │   ├── exchange_announcements.py
│       │   │   ├── company_filings.py
│       │   │   ├── broker_reports.py
│       │   │   └── social_feeds.py
│       │   └── market/
│       │       ├── base.py
│       │       ├── equities.py
│       │       ├── indices.py
│       │       ├── commodities.py
│       │       ├── forex.py
│       │       └── fundamentals.py
│       │
│       ├── streaming/
│       │   ├── topics.py
│       │   ├── producer.py
│       │   ├── consumer.py
│       │   ├── schemas.py
│       │   └── dead_letter.py
│       │
│       ├── news/
│       │   ├── schema.py
│       │   ├── normalize.py
│       │   ├── deduplicate.py
│       │   ├── language.py
│       │   ├── source_reliability.py
│       │   └── clustering.py
│       │
│       ├── nlp/
│       │   ├── preprocess.py
│       │   ├── entity_extraction.py
│       │   ├── entity_resolution.py
│       │   ├── event_classification.py
│       │   ├── relation_extraction.py
│       │   ├── sentiment.py
│       │   ├── impact_extraction.py
│       │   ├── confidence.py
│       │   └── models/
│       │       ├── ner.py
│       │       ├── event_classifier.py
│       │       ├── relation_classifier.py
│       │       └── sentiment_model.py
│       │
│       ├── relationships/
│       │   ├── detector.py
│       │   ├── rules.py
│       │   ├── templates.py
│       │   ├── temporal.py
│       │   ├── evidence.py
│       │   ├── confidence.py
│       │   ├── propagation.py
│       │   └── schemas.py
│       │
│       ├── graph/
│       │   ├── client.py
│       │   ├── constraints.py
│       │   ├── indexes.py
│       │   ├── node_repository.py
│       │   ├── edge_repository.py
│       │   ├── event_repository.py
│       │   ├── upsert.py
│       │   ├── queries/
│       │   │   ├── entity_context.cypher
│       │   │   ├── related_companies.cypher
│       │   │   ├── broker_history.cypher
│       │   │   ├── supply_chain.cypher
│       │   │   └── event_impact.cypher
│       │   └── algorithms/
│       │       ├── centrality.py
│       │       ├── community.py
│       │       └── path_analysis.py
│       │
│       ├── market/
│       │   ├── instruments.py
│       │   ├── symbol_mapping.py
│       │   ├── calendar.py
│       │   ├── quotes.py
│       │   ├── bars.py
│       │   ├── corporate_actions.py
│       │   └── fundamentals.py
│       │
│       ├── features/
│       │   ├── technical.py
│       │   ├── relative_volume.py
│       │   ├── volatility.py
│       │   ├── vwap.py
│       │   ├── support_resistance.py
│       │   ├── trend.py
│       │   ├── sector_context.py
│       │   ├── market_regime.py
│       │   ├── news_features.py
│       │   └── graph_features.py
│       │
│       ├── signals/
│       │   ├── schemas.py
│       │   ├── candidate_generator.py
│       │   ├── news_impact.py
│       │   ├── scoring.py
│       │   ├── risk_filters.py
│       │   ├── ranking.py
│       │   ├── alerting.py
│       │   └── explanations.py
│       │
│       ├── models/
│       │   ├── training/
│       │   │   ├── build_dataset.py
│       │   │   ├── labels.py
│       │   │   ├── train.py
│       │   │   └── evaluate.py
│       │   ├── inference/
│       │   │   ├── predictor.py
│       │   │   └── registry.py
│       │   └── artifacts/
│       │       └── .gitkeep
│       │
│       ├── outcomes/
│       │   ├── tracker.py
│       │   ├── returns.py
│       │   ├── event_study.py
│       │   ├── broker_accuracy.py
│       │   └── calibration.py
│       │
│       ├── storage/
│       │   ├── postgres.py
│       │   ├── redis.py
│       │   ├── object_store.py
│       │   └── repositories/
│       │       ├── news.py
│       │       ├── market_data.py
│       │       ├── features.py
│       │       ├── signals.py
│       │       └── outcomes.py
│       │
│       └── observability/
│           ├── metrics.py
│           ├── tracing.py
│           ├── health.py
│           └── pipeline_lag.py
│
├── database/
│   ├── postgres/
│   │   ├── migrations/
│   │   └── schema.sql
│   ├── neo4j/
│   │   ├── constraints.cypher
│   │   ├── indexes.cypher
│   │   └── seed.cypher
│   └── redis/
│       └── key_design.md
│
├── pipelines/
│   ├── news_to_graph.py
│   ├── news_to_signal.py
│   ├── market_feature_refresh.py
│   └── outcome_evaluation.py
│
├── tests/
│   ├── unit/
│   │   ├── test_deduplicate.py
│   │   ├── test_entity_resolution.py
│   │   ├── test_event_classification.py
│   │   ├── test_relationship_detector.py
│   │   ├── test_signal_scoring.py
│   │   └── test_technical_features.py
│   ├── integration/
│   │   ├── test_postgres.py
│   │   ├── test_neo4j.py
│   │   └── test_streaming.py
│   ├── replay/
│   │   └── test_historical_news_replay.py
│   └── fixtures/
│       ├── news_samples.jsonl
│       └── expected_relationships.jsonl
│
├── scripts/
│   ├── init_databases.py
│   ├── ingest_historical_news.py
│   ├── backfill_market_data.py
│   ├── replay_news.py
│   └── evaluate_signals.py
│
├── notebooks/
│   ├── 01_news_exploration.ipynb
│   ├── 02_event_labeling.ipynb
│   ├── 03_signal_backtesting.ipynb
│   └── 04_model_evaluation.ipynb
│
└── docs/
    ├── architecture.md
    ├── data_flow.md
    ├── graph_schema.md
    ├── event_taxonomy.md
    ├── signal_design.md
    └── deployment.md
