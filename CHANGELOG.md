# Changelog

This file documents all notable changes to this project.

This project uses the [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) format.
This project follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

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
