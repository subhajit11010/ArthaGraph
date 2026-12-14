# Market Intelligence

### An Event-Driven Knowledge Graph for Financial Market Intelligence

**Market Intelligence** is a Python-based financial news intelligence system designed to collect, process, understand, and connect financial news from Indian, US, and global markets.

Instead of treating financial news as isolated articles, the system extracts structured entities, events, and relationships to build a continuously evolving knowledge graph of companies, financial institutions, people, stocks, commodities, and other market participants.

The objective is to transform unstructured financial information into structured, contextual market intelligence that can eventually support event-impact analysis, stock research, and trading decisions.

> **Project Status:** Work in Progress — ingestion, scheduling, entity resolution, event processing, and Neo4j graph projection are being developed incrementally.

---

## Table of Contents

- [Overview](#overview)
- [Core Objectives](#core-objectives)
- [System Architecture](#system-architecture)
- [News Ingestion](#1-news-ingestion)
- [News Processing](#2-news-processing)
- [Entity Extraction and Resolution](#3-entity-extraction-and-resolution)
- [Event Extraction and Modeling](#4-event-extraction-and-modeling)
- [Data Storage Architecture](#5-data-storage-architecture)
- [Knowledge Graph Architecture](#6-knowledge-graph-architecture)
- [Graph Relationship Projection](#7-graph-relationship-projection)
- [Technology Stack](#technology-stack)
- [Project Structure](#project-structure)
- [Configuration](#configuration)
- [Running the Project](#running-the-project)
- [Example: News to Knowledge Graph](#example-news-to-knowledge-graph)
- [Current Development Status](#current-development-status)
- [Planned Features](#planned-features)
- [Design Principles](#design-principles)
- [Contributing](#contributing)
- [License](#license)

---

## Overview

Financial markets react to events, not merely headlines.

A single event can involve multiple companies, financial institutions, government agencies, executives, stocks, and market instruments. Its implications can also extend across multiple sectors and markets.

For example:

A financial news article reports that Company A has acquired a significant stake in Company B.

A conventional news application might store the article and display its headline.

Market Intelligence aims to go further:

1. Identify Company A and Company B.
2. Resolve both entities to their canonical identities.
3. Extract the acquisition event.
4. Identify the participants and their respective roles.
5. Associate the article with the extracted event.
6. Project the event-derived relationship into Neo4j.
7. Preserve the event's provenance and contextual information.

As additional articles report related developments, the system can reuse existing entities and update the corresponding event records.

This creates a connected knowledge base rather than a collection of disconnected news articles.

---

## Core Objectives

The system is being designed around the following objectives:

- **Multi-source news ingestion:** Collect financial news from RSS feeds, news websites, APIs, exchange announcements, company filings, and other sources.
- **Structured information extraction:** Convert unstructured news into structured entities, events, attributes, and relationships.
- **Canonical entity resolution:** Identify recurring entities across different articles and sources.
- **Event-centric intelligence:** Represent financial developments as structured events with participants, timestamps, attributes, and evidence.
- **Knowledge graph construction:** Build a graph of canonical market entities and event-derived relationships.
- **Historical traceability:** Preserve associations between news articles and events.
- **Market impact analysis:** Eventually identify potentially affected stocks and financial instruments.
- **Scalability:** Keep ingestion, processing, storage, and graph projection modular.

---

## System Architecture

The overall system follows an event-driven information-processing pipeline.

```text
             FINANCIAL NEWS SOURCES
                       |
          +------------+------------+
          |            |            |
         RSS        Websites       APIs
          |            |            |
          +------------+------------+
                       |
                       v
              NEWS INGESTION
                       |
                       v
             NORMALIZATION
                       |
                       v
              DEDUPLICATION
                       |
                       v
             NLP PROCESSING
                       |
          +------------+------------+
          |            |            |
          v            v            v
       ENTITY        EVENT       RELATIONSHIP
      EXTRACTION   EXTRACTION     EXTRACTION
          |            |            |
          v            v            |
    ENTITY RESOLUTION   |            |
          |             |            |
          +-------------+------------+
                        |
                        v
                 EVENT VALIDATION
                        |
              +---------+---------+
              |                   |
              v                   v
          SQLite DB          ENTITY GRAPH
          (Events and        (Neo4j)
           associations)         |
                                 v
                       EVENT-DERIVED EDGES
                                 |
                                 v
                       MARKET INTELLIGENCE
                                 |
                                 v
                     IMPACT ANALYSIS / SIGNALS
```

The architecture separates news ingestion, NLP processing, canonical entity management, event persistence, and graph construction.

This makes it possible to develop and replace individual components without coupling the entire system to a single processing pipeline.

---

## 1. News Ingestion

The ingestion layer collects financial news from different sources.

The system supports multiple ingestion strategies depending on the characteristics of each source.

### Supported ingestion approaches

| Source | Ingestion method |
|---|---|
| RSS feeds | Feed parsing |
| Financial news websites | HTTPX-based scraping |
| Protected websites | Browser automation |
| Exchange announcements | Dedicated connectors |
| Company filings | Dedicated connectors |
| News APIs | API-based ingestion |
| Broker reports | Source-specific extraction |
| Social feeds | Connector-based ingestion |

### HTTPX-based scraping

For accessible websites, asynchronous HTTP requests are used to retrieve content.

HTTPX provides asynchronous networking capabilities, allowing multiple sources to be processed without blocking the main event loop.

### Browser-based scraping

Some financial news websites require browser sessions, JavaScript execution, or authenticated access.

For these sources, the system uses Playwright with an existing Chromium-based browser session through Chrome DevTools Protocol (CDP).

The browser worker exposes a local HTTP interface that allows the main application to request page content without directly managing browser automation in every connector.

### Browser worker architecture

```text
Main Application
       |
       v
 BrowserClient
       |
       | HTTP
       v
 FastAPI Browser Worker
       |
       v
 Playwright / CDP
       |
       v
 Existing Edge Browser
       |
       v
 Protected News Websites
```

This separates browser lifecycle management from the main ingestion process.

### Scheduler

The ingestion scheduler manages recurring scraping jobs.

Its responsibilities include:

- Job registration.
- Configurable execution intervals.
- Concurrent job execution.
- Retry handling.
- Execution tracking.
- Persistent job execution records.
- Prevention of unnecessary catch-up bursts.

The scheduler is organized into separate modules for configuration, registration, execution, and tracking.

---

## 2. News Processing

Raw news articles from different sources often have inconsistent formats, metadata, and content structures.

Before NLP processing, articles need to be converted into a common representation.

### Normalization

The normalization layer standardizes:

- Article titles.
- Article content.
- Source information.
- Publication timestamps.
- Canonical URLs.
- Language metadata.
- Other source-specific metadata.

The goal is to make articles from different publishers compatible with downstream processing.

### Deduplication

The deduplication layer is responsible for identifying repeated articles and preventing unnecessary duplicate processing.

The intended design uses article identity and normalized content fingerprints.

Potential identifiers include:

- Canonical article URLs.
- Source-specific article IDs.
- Content hashes.

Near-duplicate detection can be added as a subsequent improvement.

---

## 3. Entity Extraction and Resolution

Entity extraction identifies important market-related entities mentioned in financial news.

Examples include:

- Companies.
- Subsidiaries.
- Financial institutions.
- Government agencies.
- Regulatory bodies.
- People.
- Stocks.
- Market indices.
- Commodities.
- Financial instruments.
- Economic indicators.
- Geographical entities.

### Entity extraction

The NLP pipeline uses named entity recognition and structured extraction to identify relevant entities.

GLiNER is used for flexible entity identification, while LLM-assisted extraction is used for structured financial information and event interpretation.

### Canonical entity resolution

The same entity can appear in multiple articles under different names, abbreviations, or aliases.

For example:

- Reliance Industries Limited
- Reliance Industries
- RIL

These references should resolve to the same canonical entity.

The entity resolution system maintains canonical identities independently of individual news articles.

### Entity data model

A canonical entity contains the following fields:

| Field | Description |
|---|---|
| `entity_uid` | Unique canonical entity identifier |
| `entity_name` | Canonical entity name |
| `entity_type` | Entity classification |
| `aliases` | Alternative names |
| `listings` | Exchange and ticker information |
| `country` | Associated country |
| `description` | Entity description |
| `status` | Entity status |

Example:

```json
{
  "entity_uid": "ENTITY_001",
  "entity_name": "Reliance Industries Limited",
  "entity_type": "company",
  "aliases": [
    "Reliance Industries",
    "RIL"
  ],
  "listings": [
    {
      "exchange": "NSE",
      "ticker": "RELIANCE"
    },
    {
      "exchange": "BSE",
      "ticker": "500325"
    }
  ],
  "country": "India",
  "description": "Indian multinational conglomerate",
  "status": "active"
}
```

The canonical entity database is maintained separately from the Neo4j graph.

This ensures that entity resolution remains consistent across articles and events.

---

## 4. Event Extraction and Modeling

An event represents a structured financial or business development described in one or more news articles.

Instead of storing only article-level information, the system extracts the underlying event and its participants.

### Event information

An event contains:

- Unique event identifier.
- Event type.
- Description.
- Participants.
- Participant roles.
- Participant relationships.
- Event attributes.
- Event date.
- Reporting period.
- Status.
- Supporting evidence.
- Number of occurrences.

### Event data model

```json
{
  "event_uid": "EVENT_001",
  "event_type": "acquisition",
  "description": "Company A acquired a stake in Company B.",
  "participants": [
    {
      "entity_id": "ENTITY_001",
      "role": "acquirer",
      "relationship": "acquired_stake_in"
    },
    {
      "entity_id": "ENTITY_002",
      "role": "target",
      "relationship": "acquired_stake_in"
    }
  ],
  "attributes": [
    {
      "attribute_type": "financial_values",
      "name": "stake_percentage",
      "value": 25
    }
  ],
  "event_date": "2026-12-01T00:00:00",
  "reporting_period": null,
  "status": "ongoing",
  "evidence": "Company A acquired a 25% stake in Company B.",
  "num_occurrences": 1
}
```

The example is illustrative.

### Event attributes versus entities

An important design decision is to distinguish linkable entities from contextual information.

For example:

- Company A is an entity.
- Company B is an entity.
- A 25% stake is an event attribute.
- An acquisition date is event context.
- A financial amount is an event attribute.

Monetary values, percentages, financial metrics, and similar contextual values are not independently created as graph entities.

They remain associated with the event.

### Event deduplication and updates

The same real-world event may be reported by multiple news sources.

Rather than creating a completely independent event for every article, the system associates new news with an existing event when the event is matched.

When a new article describes an already-known event:

1. The existing event is identified.
2. A new news-event association is recorded.
3. The event's occurrence count is updated when appropriate.
4. Newly extracted attributes and evidence can update the event record.
5. The graph projection can be regenerated using the latest event information.

This preserves the distinction between a news article and the underlying real-world event.

---

## 5. Data Storage Architecture

The project uses separate storage responsibilities for canonical identities, event records, and graph relationships.

### SQLite

SQLite is used for structured relational persistence.

It stores:

- Canonical entity records.
- Event records.
- Event participants and attributes, according to the relational schema.
- News-event associations.
- Other processing metadata.

The `EventNewsAssociation` mapping connects events to the news articles that reported them.

This allows the system to retain article-level traceability without creating news article nodes in Neo4j.

### Neo4j

Neo4j is used for the entity knowledge graph.

It stores:

- Canonical entity nodes.
- Event-derived relationships between entities.
- Relationship properties containing event context and provenance.

**Important architectural decision:**

News articles and events are not represented as Neo4j nodes.

Events are persisted in SQLite. Their extracted relationships are projected into the entity graph.

### Storage responsibility

| Data | Storage |
|---|---|
| Canonical entity identities | SQLite |
| Event records | SQLite |
| Event participants and attributes | SQLite |
| News-event associations | SQLite |
| Entity nodes | Neo4j |
| Event-derived entity relationships | Neo4j |

This separation prevents the graph from becoming a duplicate storage layer for the entire news and event database.

---

## 6. Knowledge Graph Architecture

The knowledge graph represents relationships between canonical market entities.

Each node represents a real-world entity.

Each relationship represents a structured relationship derived from an event.

### Entity nodes

Every graph entity has a canonical `entity_uid`.

The graph uses a common `Entity` label alongside category-specific labels.

Examples of category labels include:

- `Organization`
- `Person`
- `Stock`
- `MarketIndex`
- `FinancialInstrument`
- `Commodity`
- `Currency`
- `Cryptocurrency`
- `EconomicIndicator`
- `Sector`
- `Geography`

The specific entity subtype is maintained as an entity property.

This provides a consistent way to query entities while preserving their classifications.

### Example graph

```text
        Company A
             |
             | ACQUIRED_STAKE_IN
             |
             v
          Company B
             |
             | SUPPLIES_TO
             |
             v
          Company C
```

The graph can connect companies, financial institutions, government agencies, executives, stocks, and other market entities.

### Entity reuse

Entities are shared across events.

Suppose Company A was already created in Neo4j after an earlier news article.

When a new event involves Company A:

1. The entity resolver returns its existing canonical `entity_uid`.
2. The entity mapper matches the existing Neo4j node using that identifier.
3. The existing node is reused.
4. Only the new event-derived relationship is created or updated.

This prevents duplicate entity nodes across different news articles.

---

## 7. Graph Relationship Projection

The graph projection layer converts structured event participants into relationships between existing Neo4j entity nodes.

The projection process is divided into two major responsibilities.

### Relationship projection registry

The `ProjectionRegistry` loads relationship projection rules from `graph_relationships.yaml`.

It determines which combinations of participant relationship directions are permitted.

The system supports these four projection combinations:

1. `entity_to_entity` → `entity_to_entity`
2. `entity_to_event` → `event_to_entity`
3. `entity_to_entity` → `event_to_entity`
4. `entity_to_event` → `entity_to_entity`

These rules control how event participant relationships are converted into graph relationships.

The registry also derives graph relationship types from the underlying participant relationship definitions.

### Relationship mapper

The `RelationshipMapper` is responsible for writing projections to Neo4j.

Its responsibilities include:

- Projection validation.
- Relationship type validation.
- Event attribute serialization.
- Projection grouping.
- Batch processing.
- Neo4j relationship creation and updates.

It uses Cypher `UNWIND` for batch writes and `MERGE` to avoid duplicate relationships for the same event and relationship identity.

### Relationship properties

Projected relationships preserve event-specific information.

Depending on the projection, properties include:

| Property | Purpose |
|---|---|
| `event_uid` | Identifies the source event |
| `event_type` | Classifies the event |
| `event_date` | Event timestamp |
| `reporting_period` | Associated reporting period |
| `event_status` | Current event status |
| `event_attributes` | Serialized contextual attributes |
| `evidence` | Supporting evidence |
| `source_role` | Source participant's role |
| `target_role` | Target participant's role |
| `source_participant_relationship` | Source participant relationship |
| `target_participant_relationship` | Target participant relationship |

### Event-aware relationship updates

A key requirement is that a relationship should retain the context of the event that generated it.

If an event is updated in SQLite and projected again:

- The same canonical entity nodes are reused.
- The corresponding event-derived relationship is matched.
- Its properties are updated with the latest event information.

Different events can produce separate relationships between the same entities.

The `event_uid` is therefore part of the relationship identity.

---

## Technology Stack

| Component | Technology |
|---|---|
| Programming language | Python |
| Asynchronous networking | HTTPX |
| Browser automation | Playwright |
| Browser communication | Chrome DevTools Protocol |
| Browser worker API | FastAPI |
| HTML parsing | BeautifulSoup |
| Article extraction | Trafilatura |
| Entity recognition | GLiNER |
| LLM-assisted extraction | Mistral / locally hosted LLM experimentation |
| Relational persistence | SQLite |
| Knowledge graph | Neo4j |
| Graph query language | Cypher |
| Configuration | YAML |
| Asynchronous execution | Python asyncio |

The technology stack may evolve as the project develops.

---

## Project Structure

The following is a representative organization of the project modules. Individual modules are being implemented incrementally.

```text
market_intel/
│
├── common/
│   ├── config.py
│   ├── logging.py
│   ├── exceptions.py
│   ├── timestamps.py
│   ├── ids.py
│   └── enums.py
│
├── ingestion/
│   │
│   ├── news/
│   │   ├── adapters.py
│   │   ├── schema.py
│   │   ├── normalize.py
│   │   └── language.py
│   │
│   ├── connectors/
│   │   ├── rss.py
│   │   ├── exchange_announcements.py
│   │   ├── company_filings.py
│   │   ├── broker_reports.py
│   │   └── social_feeds.py
│   │
│   ├── browser_worker/
│   │   ├── main.py
│   │   ├── routes.py
│   │   └── browser_client.py
│   │
│   └── scheduler/
│       ├── job_config.py
│       ├── job_registry.py
│       ├── job_runner.py
│       ├── execution_tracker.py
│       └── scheduler.py
│
├── processing/
│   ├── deduplicate.py
│   └── pipeline.py
│
├── nlp/
│   │
│   ├── entity_extraction/
│   │   ├── extractor.py
│   │   ├── resolver.py
│   │   └── ticker_mapper.py
│   │
│   ├── event_extraction/
│   │   ├── classifier.py
│   │   ├── extractor.py
│   │   └── event_matcher.py
│   │
│   └── config/
│       ├── entity_types.yaml
│       ├── relationship_types.yaml
│       ├── event_types.yaml
│       └── attributes.yaml
│
├── storage/
│   ├── sqlite/
│   │   ├── entities.py
│   │   ├── events.py
│   │   └── associations.py
│   │
│   └── repositories/
│
├── graph/
│   ├── config.py
│   ├── connection.py
│   ├── graph_projector.py
│   │
│   ├── entities/
│   │   ├── entity_mapper.py
│   │   └── label_registry.py
│   │
│   └── relationships/
│       ├── relationship_registry.py
│       ├── projection_registry.py
│       ├── relationship_mapper.py
│       └── graph_relationships.yaml
│
├── tests/
│
├── scripts/
│
├── requirements.txt
├── .env.example
└── README.md
```

This tree is an architectural overview, not a claim that every listed module is already implemented.

---

## Configuration

Configuration is managed through environment variables and YAML configuration files.

Create a local `.env` file based on `.env.example`.

Example configuration:

```env
# Neo4j
NEO4J_URI=bolt://localhost:7687
NEO4J_USERNAME=neo4j
NEO4J_PASSWORD=your_password
NEO4J_DATABASE=neo4j

# Browser worker
BROWSER_WORKER_HOST=127.0.0.1
BROWSER_WORKER_PORT=8765

# Browser CDP
BROWSER_CDP_URL=http://127.0.0.1:9222

# Application
LOG_LEVEL=INFO
```

These are illustrative configuration names. Use the variable names defined by the actual application configuration.

Never commit real credentials, API keys, or authenticated session information.

---

## Running the Project

### Prerequisites

- Python 3.11 or a compatible version supported by the installed dependencies.
- Neo4j.
- Git.
- Microsoft Edge or another Chromium-based browser for CDP-based scraping.
- SQLite (available through Python's standard library).

### 1. Clone the repository

```bash
git clone <YOUR_REPOSITORY_URL>
cd market_intel
```

### 2. Create a virtual environment

Windows:

```bash
python -m venv venv
venv\Scripts\activate
```

Linux/macOS:

```bash
python3 -m venv venv
source venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure environment variables

Create the `.env` file and configure the required database and browser-worker settings.

### 5. Start Neo4j

Start your local Neo4j instance and verify that the configured database is accessible.

Neo4j Browser is generally available at:

```text
http://localhost:7474
```

### 6. Start the browser worker

Launch the browser worker according to the application's entry point.

The worker communicates with the main application through its local HTTP interface.

For CDP-based scraping, start the Chromium-based browser with remote debugging enabled and configure the corresponding CDP endpoint.

### 7. Run ingestion and processing

Start the application using its configured entry point and registered scheduler jobs.

The complete end-to-end application entry point is still being integrated, so the exact startup command should follow the current repository implementation.

---

## Example: News to Knowledge Graph

Consider the following hypothetical news article:

> Company A acquires a 25% stake in Company B.

### Step 1: Ingestion

The article is collected from a configured news source.

### Step 2: Normalization

The article title, content, URL, source, and publication timestamp are standardized.

### Step 3: Entity extraction

The NLP pipeline identifies:

- Company A
- Company B

### Step 4: Entity resolution

Both entities are resolved to canonical identifiers.

```text
Company A → ENTITY_001
Company B → ENTITY_002
```

If either entity already exists, its canonical identity is reused.

### Step 5: Event extraction

An acquisition event is generated with the two participants and a 25% stake attribute.

### Step 6: SQLite persistence

The event is stored in SQLite.

The source article is associated with the event through `EventNewsAssociation`.

### Step 7: Graph projection

The graph projector:

1. Upserts the canonical entities.
2. Generates relationship projections.
3. Validates the projection rules.
4. Writes the event-derived relationship to Neo4j.

### Step 8: Result

The resulting graph contains the two entity nodes connected by an event-derived relationship.

The relationship retains the event identifier and associated context.

If another article reports the same event, the system can associate that article with the existing event instead of treating it as an unrelated event.

---

## Inspecting the Neo4j Graph

Neo4j Browser can be used to inspect the graph during development.

Open:

```text
http://localhost:7474
```

### View connected entities

```cypher
MATCH (a:Entity)-[r]->(b:Entity)
RETURN a, r, b
LIMIT 100;
```

### View all entity nodes

```cypher
MATCH (n:Entity)
RETURN n
LIMIT 100;
```

### Inspect relationship properties

```cypher
MATCH (a:Entity)-[r]->(b:Entity)
RETURN
    a.entity_name AS source,
    type(r) AS relationship,
    b.entity_name AS target,
    r.event_uid AS event_uid,
    r.event_type AS event_type
LIMIT 100;
```

### Inspect the graph schema

```cypher
CALL db.schema.visualization();
```

---

## Current Development Status

The project is being built incrementally, with an emphasis on keeping each subsystem modular.

| Component | Status |
|---|---|
| Common configuration and utilities | In development |
| News schemas and adapters | Implemented |
| News normalization | Implemented |
| RSS ingestion | Implemented |
| HTTPX-based scraping | Implemented |
| Browser worker using Playwright/CDP | Implemented |
| Browser client integration | Implemented |
| Asynchronous scheduler | Implemented |
| Persistent execution tracking | Implemented |
| Entity type configuration | Implemented |
| Entity extraction and resolution | In development |
| Ticker mapping | Implemented |
| Event extraction and modeling | In development |
| Event persistence and association | In development |
| Neo4j connection | Implemented |
| Entity graph mapping | Implemented |
| Relationship registry | Implemented |
| Graph projection rules | In development |
| Relationship mapper | Implemented |
| Graph projector integration | In development |
| End-to-end orchestration | In development |
| Market impact analysis | Planned |
| Trading signal generation | Planned |

*Status describes the development progress of individual components, not necessarily a fully integrated production pipeline.*

---

## Planned Features

The longer-term objective is to develop a comprehensive market intelligence platform.

Potential future development includes:

### 1. Improved event intelligence

- More comprehensive event classification.
- Better event matching across multiple sources.
- Event evolution and historical tracking.
- Confidence scoring for extracted information.

### 2. Market impact analysis

Analyze the potential impact of events on:

- Individual stocks.
- Market indices.
- Industry sectors.
- Commodities.
- Financial instruments.

### 3. Technical market context

Integrate market data to provide context around identified events.

Potential features include:

- Relative volume.
- Average True Range (ATR).
- Support and resistance levels.
- Price movement around event timestamps.
- Historical event-impact comparisons.

### 4. Event prioritization

Rank financial events based on factors such as:

- Event type.
- Entity importance.
- Potential market exposure.
- Event recency.
- Historical impact.
- Evidence and extraction confidence.

### 5. Advanced graph analysis

Use the evolving entity graph to identify relationships and potential indirect market exposure.

### 6. Monitoring and analytics

Develop interfaces for exploring:

- Recent financial events.
- Company-specific news.
- Entity relationship networks.
- Event histories.
- Potentially affected stocks.

These features are planned directions rather than claims about current functionality.

---

## Design Principles

The project follows several important architectural principles.

### 1. Entity identity is independent of news

A company should have one canonical identity regardless of how many articles mention it.

### 2. Events are distinct from articles

A news article reports an event; it is not the event itself.

Multiple articles can describe the same underlying event.

### 3. SQLite and Neo4j have separate responsibilities

SQLite maintains canonical records and event persistence.

Neo4j represents entity relationships derived from those events.

### 4. No unnecessary graph nodes

The graph does not contain separate NewsArticle or Event nodes.

Contextual values such as percentages and monetary amounts remain event attributes rather than independent graph entities.

### 5. No artificial co-occurrence relationships

Entities are not connected simply because they appear in the same article or event.

Graph relationships must be supported by explicit, validated relationship information.

### 6. Event-aware relationships

Relationships preserve their originating event identifiers and contextual information.

This enables relationship updates when the underlying event record changes.

### 7. Modular and asynchronous design

Ingestion, processing, storage, and graph projection are developed as independent components with clearly defined responsibilities.

---

## Contributing

Contributions, suggestions, and discussions are welcome.

If you want to contribute:

1. Fork the repository.
2. Create a feature branch.
3. Make your changes.
4. Add appropriate tests.
5. Submit a pull request describing the changes.

Please preserve the project's architectural separation between canonical entities, event persistence, and graph relationships.

---

## License

The licensing terms for this project should be specified in the repository's `LICENSE` file.

---

## Project Vision

The long-term vision of Market Intelligence is to build a continuously evolving financial knowledge system that understands not only what happened in the markets, but also:

- Which entities were involved?
- What exactly happened?
- What relationships changed?
- Which companies or financial instruments could be affected?
- How does the event relate to previous developments?
- What potential implications could it have for the market?

By combining financial news ingestion, NLP-based information extraction, canonical entity resolution, structured event modeling, and graph-based relationship analysis, the project aims to turn unstructured financial information into actionable market intelligence.

**From financial news to structured knowledge. From structured knowledge to market intelligence.**
