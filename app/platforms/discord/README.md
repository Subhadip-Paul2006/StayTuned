# Discord Platform Integration (Future Implementation)

## Overview

This module provides the structural preparation for extending Opportunity Scout to Discord in a future development phase.

## Design Principles

- **Shared Research Engine:** Discord commands interact with the same platform-independent research core (`app/services/research_service.py`) as Telegram.
- **Stateless Execution:** Research commands execute in ephemeral, in-memory request contexts with no persistent message or session history.
- **Future Scope:** Full Discord slash commands, interaction components (buttons, select menus), and embed formatters will be implemented in a subsequent phase without duplicating any backend research logic.
