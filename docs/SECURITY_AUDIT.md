# Habitat — Security Audit

Checked against the 14-item Application Security Checklist (@NessaSecureDev).
Date: 2026-12-20. Scope: everything built so far.

**Code reviewed**
- `habitat/` — habitat.py, cosmos.py, guests.py, gallery.py, ternary.py, perception_test.py, the HTML viewers (habitat_observe.html, pencil_lab.html, gallery_example.html)
- `habitat-combo/` — hearth_bridge.py, hearth_combined.py (incl. the embedded Habitat 6.2 + viewers), tests
- `habitat-combo/tv_bridge/bridge.py` — the hardened + roam TV bridge
- loose: honeypot_vps.py, wildlife_reader.py

## Bottom line

The codebase is **markedly more security-conscious than this checklist assumes for a hobby project.** It is a local, mostly-loopback, standard-library app with **no user database, no passwords, and no cloud dependency**, so a large share of the checklist is either already satisfied or does not apply. No critical or high-severity issues were found: no injection, no XSS, no secret leakage, no exposed files, no remote code execution.

The findings below are **all low or low-medium severity** and localized. The single most broadly useful improvement is adding HTTP security headers to the local viewers.

Severity key: 🟥 high · 🟧 medium · 🟨 low · ✅ pass · ➖ not applicable

---

## Per-item results

### 1. Rate limiting — ✅ mostly, 🟨 one gap
- `guests.py`: per-action time gates (say ≥2s, call ≥3s, wave ≥1s), `MAX_VISITORS=20`, `MAX_GUESTS=8`, request body capped at 4096 bytes.
- `tv_bridge/bridge.py`: `/ask` throttle + roam step-budget (N steps per time window → HTTP 429).
- `honeypot_vps.py`: per-entity dedup window (`DEDUP_SECONDS`).
- **Finding F7 (🟨):** the Hearth viewer `/api/action` has a size cap but no per-client throttle. Loopback + single-user, so low risk; add a small token-bucket if it is ever exposed beyond localhost.

### 2. Secure your database — ➖ not applicable
No SQL database anywhere; state is in-memory plus JSON world-save files, so there is **no injection surface.** The one encryption-at-rest path (the "seal") is done correctly: `scrypt` KDF (n=2¹⁵) + AES-GCM, random salt/nonce, constant-time checks.

### 3. Protect against XSS — ✅ pass, 🟨 one hardening
- `guests.py` viewer renders agent/human text via `textContent` and text nodes (`createElement('a'); a.textContent = m.name; c.append(a, ': ' + m.say)`), **not** `innerHTML`.
- `hearth_combined.py` viewers: **zero** `innerHTML`/`document.write`; 19 `textContent` uses.
- `gallery_example.html`: zero `innerHTML`.
- **Finding F3 (🟨):** `habitat_observe.html:142` builds a status line with `innerHTML`. Today it interpolates only locally-computed **numbers** (safe), but it is a fragile pattern — if a name or chat string is ever added to that line it becomes a hole. Convert to `textContent` spans.

### 4. Hash your passwords properly — ➖ not applicable
No user accounts or passwords. (The optional seal passphrase uses `scrypt`, and `__repr__` is overridden so the passphrase can't leak into logs/tracebacks.)

### 5. Hide your API keys — ✅ pass
No keys in code or client. `ANTHROPIC_API_KEY` is read from the environment only; `hearth_bridge.py` ignores it entirely (local-only by design). No secret-looking literals anywhere in the tree.

### 6. Update your dependencies — ✅ pass (by design), 🟨 recommendation
Standard-library-only by default. Optional deps (`anthropic`, `cryptography`, `pywebostv`, `opencv-python`, `pytesseract`) are **imported lazily** and degrade gracefully when absent — a very small attack surface.
- **Finding F6 (🟨):** pin the optional deps in a `requirements.txt` with versions so a supply-chain bump is deliberate, and keep `cryptography` current (it's the one optional dep with real CVE history).

### 7. Sanitize your forms — ✅ pass (strong)
Server-side validation throughout `guests.py`: `safe_name` (letters only, ≤14), visitor id regex (`[^A-Za-z0-9]`, ≤24), visitor name regex (≤12), `clean()` strips control chars + length cap, `moderate()` rejects links/emails/phone numbers + optional word list, numeric fields clamped, `place` checked against a whitelist. The Hearth viewer validates action/target **types**, length (≤120), and **rejects unknown JSON keys**. The bidi/zero-width (`DANGEROUS_FORMAT`) rejection added earlier lives in `hearth_bridge.py`.

### 8. Add security headers — 🟧 finding (the main one)
**Finding F1 (🟧, broadest):** none of the HTTP servers set `Content-Security-Policy`, `X-Frame-Options`, `X-Content-Type-Options`, or `HSTS`.
- Risk is limited because the viewers are loopback and single-user — but they do serve HTML and fetch JSON, so this is cheap defense-in-depth.
- **HTML viewers** (`guests.py`, `hearth_combined.py`): add `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and a `Content-Security-Policy`. Note the viewers use **inline** `<script>`, so a strict CSP needs either a per-response nonce or `'unsafe-inline'` for `script-src` (nonce is the better fix).
- **JSON APIs** (`tv_bridge`, Hearth `/api/*`): at minimum `X-Content-Type-Options: nosniff`.

### 9. Protect your admin routes — ✅ / ➖ mostly not applicable
No admin dashboard exists. The nearest-to-privileged endpoints are token-gated: Hearth `/api/action` (`X-Hearth-Token`) and the TV bridge (`X-Bridge-Token`). See F2 for the one untokened door.

### 10. Add proper authentication — 🟨 split
- Hearth viewer: per-session token (`secrets.token_urlsafe`, constant-time compare). ✅
- TV bridge: per-install token. ✅
- **Finding F2 (🟨):** the **core `guests.py` door has no token** — it trusts anything on localhost. On a single-user home machine that's fine, but on a shared/multi-user box any local process or other user could join as a guest, speak, or drive visitors. Either add the same `X-Hearth-Token`-style gate to `serve()`, or document explicitly that the door is single-user-localhost-only by design. (No MFA is warranted — this isn't an account system.)

### 11. Check for exposed files — ✅ pass, 🟨 one gap
- Neither repo tracks `.env`, `config.json`, tokens, `visits.jsonl`, keys, or world-saves. Both have `.gitignore`; `tv_bridge/.gitignore` covers `config.json` + `*.jsonl`.
- The Hearth viewer token is in-memory only (never written to disk).
- The servers don't serve arbitrary files: `guests.py` serves fixed paths (`/`, `/pencil`) and reads `pencil_lab.html` by an absolute path — **no path traversal from user input**, no directory listing.
- **Finding F4 (🟨):** add `config.json` to the `habitat-combo` **root** `.gitignore` too (today only `tv_bridge/.gitignore` covers it; `*.jsonl` and `bridge_state.json` are already covered at root). Defense in depth so a future bridge at the root can't leak its token.

### 12. Check your environment variables — ✅ pass
All secrets come from the environment or are generated at runtime: `ANTHROPIC_API_KEY` (env), the viewer token (generated), `HONEYPOT_SALT` (env — the honeypot **refuses to start without it**). Nothing hardcoded.

### 13. Users can only access their own data (IDOR / privilege) — ✅ pass, minor note
Authorization is checked per request: `/call` verifies `c["vid"] == vid` before returning a call's state; `/answer` verifies the responding mind is the right guest; `adult_ok` gates visitor actions.
- **Minor note:** visitor ids (`vid`) are **client-chosen identifiers, not unguessable server tokens**, so a local attacker who knew another visitor's vid could read that visitor's call status. Loopback + ephemeral + low value, so acceptable for the threat model — just worth knowing. If you ever expose it, issue server-side random vids.

### 14. Turn off debug mode — ✅ pass, 🟨 one
No `debug=True`, no framework debug console (there's no framework). Error paths return controlled messages (`'Invalid request.'`, `'Could not save the world.'`), not tracebacks; default request logging is silenced.
- **Finding F5 (🟨):** the TV bridge's `500` handler returns `str(e)`, which could echo an internal exception message to the caller. Return a generic `"internal error"` and log the detail server-side. (Token-gated + loopback, so low risk.)

---

## Findings summary (all low / low-medium)

| ID | Sev | Where | Fix |
|----|-----|-------|-----|
| F1 | 🟧 | all HTTP servers | Add security headers (nosniff / X-Frame-Options / CSP on HTML; nosniff on JSON) |
| F2 | 🟨 | guests.py `serve()` | Token-gate the door, or document single-user-localhost-only |
| F3 | 🟨 | habitat_observe.html:142 | Swap the one `innerHTML` for `textContent` |
| F4 | 🟨 | habitat-combo/.gitignore | Add `config.json` at the repo root |
| F5 | 🟨 | tv_bridge/bridge.py 500 path | Generic error to client, log detail server-side |
| F6 | 🟨 | optional deps | Pin versions; keep `cryptography` current |
| F7 | 🟨 | Hearth `/api/action` | Optional per-client throttle if ever exposed |

**Not findings — things already done right:** loopback binds everywhere, stdlib-only core, server-side input sanitization + moderation + an 18+ gate, rate-limit time-gates, `textContent` rendering, constant-time token compares, scrypt+AES-GCM for the seal, salted non-reversible IP hashing in the honeypot, the re-sanitize-on-ingestion wildlife reader that drops `raw_agent` (words-as-data wall), and no secrets in git.

---

## Remediation status (applied 2026-12-20)

| ID | Status | What changed |
|----|--------|--------------|
| F1 | ✅ fixed (partial) | Security headers added: `guests.py` HTML + JSON responses now send `nosniff` / `X-Frame-Options: DENY` / `Referrer-Policy` / a `Content-Security-Policy`; `tv_bridge` JSON sends `nosniff`. **Deferred:** `hearth_combined.py` headers — that file is sha256-pinned by the Hearth bridge and holds the frozen 6.2 core; editing it would break the tamper-pin, so it needs a deliberate re-pin. |
| F2 | ✅ documented | Chose the "document single-user-localhost-only" option over re-architecting auth, because adding a token to `guests.py serve()` would force every guest connector (guest_example.py, HTTPMind) to carry one and collides with the 6.2 freeze. An explicit security note now sits on `serve()`. Full token-gating remains available on request. |
| F3 | ✅ fixed | `habitat_observe.html` status line rebuilt with `textContent`/DOM nodes; the one `innerHTML` is gone. |
| F4 | ✅ fixed | `config.json` + `last_capture.png` added to the `habitat-combo` root `.gitignore`. |
| F5 | ✅ fixed | `tv_bridge` 500 handler now returns a generic `"internal error"`; the exception detail is logged to stderr only. |
| F6 | ⏳ open | Pin optional dependency versions (recommendation, not yet done). |
| F7 | ⏳ open | Optional throttle on Hearth `/api/action` (only matters if ever exposed beyond loopback). |

All applied changes were compile-checked and the TV-bridge gate/roam tests re-run clean.

---

**One clarification on the `exec()` in hearth_combined.py:4329** — it compiles and runs `HABITAT62_SOURCES`, which is an **embedded constant dict of the author's own source** defined in the same file (line 1181), not external or network input. It is equivalent to an `import` and is not an injection vector.
