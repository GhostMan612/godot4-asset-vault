# Docker / DevOps Complete 10-Pack Masterbook (Dec 2026)

Reference set handed over by Glenn, 5 Dec 2026. Keep in repo so any agent working the vault can read the same source.

- `docker_devops_complete_masterbook_0_7kkb.pdf` — Docker / DevOps Complete 10-Pack Masterbook, all 10 packs, 21 pp (Core, Images & Dockerfiles; Compose, Network & GPU; Proxies, Hardening & Logs; BuildKit, Cache & Multi-Arch; Profiles, Watch & Secrets; WSL2, Disk Isolation & GPU; Local TLS, Tunnels & Ports; Backups, Migrations & Logs; Scanning, Pinning & CI; Gallery, Decoder & Index). This is the 10-pack EXPANSION of the original 4-pack (Packs 1–3 reproduced verbatim — footers still read "Pack n of 4"; Packs 4–9 new; Pack 10 revised — 23-row strict-superset decoder, all 13 original rows preserved + 10 new).

Fit here, medium: Pack 1 multi-stage for headless godot --headless export runs (spec-only today — zero Docker files in the vault), Pack 3 caps/log rotation in CI, Pack 9 CI shape (generate-assets.yml has zero Docker hits — a forge-image job would be new). Decisions D10 (spec a vault forge image — headless godot --headless multi-stage) is the live one here.

Corrections, verified: Pack 9's three SHAs are all REAL (checkout v4.2.2; setup-buildx-action v3.10.0; build-push-action v6.18.0). Pack 8's sqlite3 backup row is the shape for the vault's SQLite stores — never raw-tar a live SQLite WAL (use .backup / VACUUM INTO). The 4-pack's zero-GHA-content note still holds (Git/CI-CD book owns that).

Working notes (tuned to this repo): `~/workspace/research_notes/docker-devops-master-handbook-notes.md` (469 → 1,215 lines) on Phoenix's side.
