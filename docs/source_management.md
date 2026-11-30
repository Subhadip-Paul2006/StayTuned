# Source Management Guide — Opportunity Scout

## 1. Static Public Sources Catalog

In accordance with the stateless architecture, Opportunity Scout does not store website sources in a database. All default monitored websites are configured in a static YAML catalog:

**Location:** `app/sources/default_sources.yaml`

### Catalog Schema
```yaml
sources:
  - id: devpost
    name: Devpost Hackathons
    category: hackathons
    url: https://devpost.com/hackathons
    enabled: true
    parser_type: generic_html
    rate_limit_delay_seconds: 2
```

### Supported Categories
- `hackathons`: Competitive coding and engineering hackathons.
- `startup_pitching`: Pitch events, venture challenges, and seed competitions.
- `innovation_challenges`: Corporate and open ideathons and innovation tournaments.
- `startup_opportunities`: Incubator, accelerator, grant, and fellowship openings.

---

## 2. Ephemeral User-Submitted Custom Sources

Users may supply custom website URLs directly through the Telegram interface for targeted research.

### Ephemeral Lifecycle Rules
1. **Single-Request Scope:** A custom URL is injected into the in-memory `RequestContext` of the originating user's request.
2. **Zero Storage:** The URL is never written to disk, databases, or configuration files.
3. **Immediate Discard:** As soon as the research request completes, fails, or times out, the custom URL is discarded from memory.
4. **No Cross-User Leakage:** A custom URL submitted by User A is never exposed to or scraped on behalf of User B.
