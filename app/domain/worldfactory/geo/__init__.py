"""M6 — address to world: authorised geographic sources, geocoding, AOI, ingestion.

Only the sources listed in `sources.SOURCES` are ever contacted, through
`fetch.get_json` (HTTPS, allowlisted host, no redirect, bounded size and time).
"""
