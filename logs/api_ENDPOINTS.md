# MCC API – Endpunkte (Stand 11.12.2026, Runde 2 beendet)

Basis: `https://mcc.quant-finance-club.ch`. Alle Aufrufe sind **GET** mit der eingeloggten Browser-Sitzung (Cookie, wird hier nicht dokumentiert). Antworten sind JSON.
Rate-Limit: ab ca. 3 Anfragen/s kommt `429`. Fehlerformat: `{"error":{"code","message","fields"?}}` (z. B. `422 invalid_request` bei unbekanntem Query-Parameter, `404 log_expired`).

| Zweck | Methode + URL-Muster | Parameter | Oberste Felder der Antwort |
|---|---|---|---|
| Eigene Sitzung/Team | `GET /api/me` | – | `server_time, user{}, event_open, team{id,name,live_version_id,live_version_number,live_rank,…}, members[], round{}, promotion{}, test_deals` |
| Runden + Regeln | `GET /api/rounds` | – | `server_time, current_round, warmup, board_frozen, base_rules_title, base_rules_markdown, rounds[]` · Runde: `number, variant, variant_title, state (pending/building/settling/settled), weight, minutes, starts_at, ends_at, paused, paused_left_s, warmup, seed_sha256, seed, rules_markdown` |
| Unsere Bot-Versionen | `GET /api/versions` | – | `live_version_id, versions[]` · Version: `id, number, status, is_live, author, note, created_at, smoke_report{}` |
| Leaderboard | `GET /api/leaderboard` | – | `server_time, mode, frozen, round{}, chips_hands, table{kind, round, lap, warmup, rows[]}` · Zeile: `team_id, name, is_house, score, ci95, score_chips, ci95_chips, rank, change, change_chips, sparkline[], round_wins[]` |
| Dashboard / „Against each opponent“ | `GET /api/stats` | `version=<version_id>` (nur diese Version), `round=<n>`; ohne Parameter = aktuelle Runde, alle Versionen. (`version_id=` → 422) | `round, version_id, opponents[], counters{}, style{}, pnl[], markers[], highlights{}, fault_banner` · Gegner: `opponent_id, name, bb100, chips, ci95, hands, clipped` (clipped = über ±150 begrenzt) · `pnl[]`: `lap, chips, cumulative_chips, bb100, version_ids[]` (**Version pro Lap**) · `markers[]`: `version_id, number, kind (promote/rollback), at` · `counters`: hands, vpip, pfr, …, illegal, timeout, out_of_time, crashed, failed_start |
| Liste unserer Matches | `GET /api/matches` | `opponent=<team_id>`, `round=<n>`, `kind=lap\|settlement`, `limit` (Standard 50, 200 geht), `offset` | `total, offset, limit, matches[]` · Match: `match_id, kind (lap/settlement), state (queued/done/revoked), variant, round, lap (null bei settlement), warmup, side, opponent{team_id,name}, label, bb100, created_at` |
| Match-Ergebnis | `GET /api/matches/{match_id}` | – | `match_id, kind, state, variant, n_deals, side, opponent{}, label, error, created_at, warmup, result{n_deals, d[] (Chips je Deal-Paar, beide Halbzeiten), bb100, ci95, halves[]{illegal,timeout,out_of_time,crashed,failed_start,raw,adj,time_ms,peak_mb}, stats{…}}` |
| Hand-Replays (beide Halbzeiten) | `GET /api/matches/{match_id}/hands` | `offset`, `limit` (Frontend: 200) | `match_id, side, total, offset, limit, hands[]` · Hand: `half, deal, button, hole{a,b} (Gegnerkarten nur bei Showdown), board[], actions[[street, side, action, amount, _]], showdown, pot, raw{a,b}, adj{a,b} (adj = All-in mit Equity gewertet), notes[]{side,street,label,text,cards,emphasis}, index` |
| Bot-Log (unsere Ausgabe) | `GET /api/matches/{match_id}/log` | – | `match_id, side, text` (Halbzeiten getrennt durch `===== half N =====`) |
| Live-Ereignisse | `GET /api/events/public`, `GET /api/events/team` | – | Server-Sent Events (vom Frontend genutzt, nicht ausgewertet) |

## Wichtige Beobachtungen
- **Aufbewahrung:** Bot-Logs **und** Hand-Replays von Lap-Matches gibt es nur für die letzten ~10 Laps (danach `404 log_expired` bzw. 404). Ergebnisse (`/api/matches/{id}`) bleiben. Settlement-Matches behalten Hand-Replays und Log.
- **Settlement:** Pro Runde und Gegner gibt es Matches mit `kind=settlement` (Runde 2: 142 Matches = 2 pro Gegner, je 50 Deals = 100 Hände).
- **Duplicate:** Deal *k* in Halbzeit 2 hat die Karten aus Halbzeit 1 mit getauschten Sitzen. Unsere Karten in Halbzeit 2 = Gegnerkarten in Halbzeit 1 (und umgekehrt). Damit sind Gegnerkarten auch bei gefoldeten Händen bekannt.
- **Beträge in `actions`:** Betrag = Gesamteinsatz des Spielers in dieser Straße („raise to“). Stack 100, Blinds 1/2. Kein eigener All-in-Typ, All-in heißt Gesamteinsatz 100.
- **Version pro Match:** Matches tragen keine Version. Zuordnung über `stats.pnl[].version_ids` (Lap → Version-ID) bzw. `stats.markers` (Aktivierungen inkl. Rollbacks).
- `side`: unsere Seite im Match (bisher immer `a`).
