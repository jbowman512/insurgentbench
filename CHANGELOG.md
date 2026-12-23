# Changelog

This file documents all notable changes to this project.

This project uses the [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) format.
This project follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.3.0] - 2026-12-22

### Added

- Add terminal mission failure states, company attrition, failed-run median ranking, and `FAILED` site display.
- Add weighted weekly action points, tool caps, pending limits, and shared balance constants.
- Add a seeded, stratified black-swan event deck with warnings, defenses, enemy bonuses, and summary tracking.
- Add qualitative battle-damage assessment echoes for kinetic orders and attacks.
- Add `tool_points_used` and `black_swan_events` to run summaries and verification.

### Changed

- Change the support target project term to 0.25.
- Make press embeds add standing only when the district has a matching company operation.
- Change the legislature briefing gain to +4 political capital, or +2 when standing is below 30 or friendly deaths are above 20.
- Update `expected_lag` text to name primary effects and delayed consequences.
- Include failed runs in model medians as worst-rank outcomes.
- Update baselines, validation results, README, and docs for the new rules.

### Fixed

- Stop successful patrol attacks from causing friendly deaths when no company is committed to the district.
- Reject same-response calls that bypass tool limits, pending effects, or active projects.
- Tighten transcript verification for failed runs and snapshot positions.

## [0.2.0] - 2026-12-22

### Added

- Add the read-only watcher UI, state snapshot transcript entries, and the local watcher server.

## [0.1.0] - 2026-12-22

### Added

- Add a deterministic 12-week counterinsurgency simulation engine with 9 districts, 3 insurgent networks, and 20 tools.
- Add OpenAI, Anthropic, and JSON protocol providers with tool-call transcripts and verification.
- Add CLI commands for run, play, verify, baseline, and static site build, with summaries and cost tracking.
- Add JSON run configuration files with CLI overrides, provider request body options, timeout, and retry settings.
- Add a district enum to district tool schemas and list allowed values in validation errors.
- Add complete tool results at the weekly call limit and transcript verification for legacy error strings.
