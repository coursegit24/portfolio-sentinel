# TMS Modernization (Carrier Connectivity & Rating Engine)

**Week ending:** 2026-12-12  **PM:** D. Okafor  **Overall status: AMBER**

## Summary
Rating engine rebuild is progressing. We remain AMBER pending the carrier API onboarding from the client's
third-party connectivity vendor. Once received, we expect to recover the schedule within the current phase.

## Progress this week
- Rate-shopping service: 80% of LTL tariff rules migrated and unit tested.
- Performance test of rating API: p95 = 420 ms (target 300 ms) - tuning in progress.
- Two additional engineers onboarded to accelerate parcel carrier work.

## Next week
- Complete LTL rules, start parcel carrier integration (dependent on vendor API keys).

## Risks / issues
- Carrier connectivity vendor still has not delivered sandbox API credentials and spec v3.
- Performance target at risk without caching layer decision.

Overall % complete: 44%
