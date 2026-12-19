Welcome to athletics-performance's documentation!
=================================================

Athletics Performance is a Python library for managing athletics results data with scoring, performance analysis, and data ingestion from external sources.

**Table of Contents**

.. toctree::
   :maxdepth: 2
   :caption: Getting Started

   guide_data_ingestion
   guide_storage
   guide_medallion
   guide_event_registry
   guide_transformations
   guide_visualizations
   guide_club_dashboard

.. toctree::
   :maxdepth: 2
   :caption: Architecture & Design

   architecture
   modules

Quick Links
-----------

- **Data Ingestion**: Import performances from athle.fr and other sources — :doc:`guide_data_ingestion`
- **Storage Configuration**: Store data locally or in AWS S3 — :doc:`guide_storage`
- **Medallion Architecture**: Bronze/Silver/Gold data layers — :doc:`guide_medallion`
- **Event Registry**: Normalize event names from multiple sources — :doc:`guide_event_registry`
- **Silver Layer Transformations**: Correct performances with reproducibility and audit trail — :doc:`guide_transformations`
- **Performance Visualizations**: Interactive Plotly charts and HTML dashboards — :doc:`guide_visualizations`
- **Club Dashboard Building Blocks**: SI-FFA exports, club records, relays, GDPR opt-out — :doc:`guide_club_dashboard`
- **System Architecture**: High-level system design — :doc:`architecture`
- **API Reference**: Complete class and function reference — :ref:`modindex`

Key Features
------------

**Core Models**
  - Athlete, Club, Event, Performance — normalized data model
  - PerformanceCatalogue — filter, query, and analyze performances
  - ClubMembership — track athlete affiliations over time

**Scoring & Analytics**
  - World Athletics 2025 scoring tables
  - French youth categories (BE, MI)
  - Custom scoring table support

**Data Ingestion**
  - Import from athle.fr (French athletics federation)
  - Extensible importer framework
  - Smart duplicate handling

**Club Dashboards**
  - Read and validate SI-FFA club exports, attach results to club events
  - Club records workbook, relay record detection, manual entries
  - GDPR opt-out and competition rules (wind, masters)

**Storage & Processing**
  - Flexible storage (local filesystem or AWS S3)
  - Medallion architecture (bronze/silver/gold layers)
  - Reproducible data transformation pipelines

**Data Quality & Validation**
  - Event mapping validation with detailed reporting
  - Declarative YAML-based transformations
  - Full audit trail (who/what/when/why)
  - Reproducibility guarantee (same input + rules = identical output)

**Performance Analysis & Visualization**
  - Filtering, ranking, statistics, grouping with method chaining
  - Interactive Plotly charts (progression, distribution, rankings, heatmaps)
  - HTML dashboards with hover tooltips and zoom/pan
  - Season comparison, category analysis, multi-athlete comparison
