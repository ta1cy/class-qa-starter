# Changelog

All notable changes to this project will be documented in this file.

## [0.4.0] - 2025-11-09
### Added
- Class-scoped API endpoints:
  - `GET /v1/classes` lists classes with teacher and aggregate counts.
  - `GET /v1/classes/{class_id}` returns detailed class info.
  - `GET /v1/classes/{class_id}/students` lists enrolled students.
  - `GET /v1/classes/{class_id}/questions` lists questions for a class chronologically.
- Enhanced console commands:
  - `classes` now outputs a top-down view (class → teacher → students → questions) with sorting.
  - Supporting internal functions for class questions and students retrieval.

### Changed
- Refactored console listing logic for improved readability and deterministic ordering.

### Fixed
- Avoided clutter by not duplicating global question queries when class context is available.

### Notes
- Pydantic v1 validator deprecation warning still present; migration to `@field_validator` planned for a future release.
- Next potential improvements: active-question endpoint, WebSocket connection logging, pagination for large answer sets.

## [0.3.x]
- Previous iterations included: SQLite persistence migration, structured logging, response timing, interactive console basics, student name validation.

---
Format inspired by [Keep a Changelog](https://keepachangelog.com/).