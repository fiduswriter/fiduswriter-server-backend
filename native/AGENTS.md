# AGENTS.md — fiduswriter-native

Native Rust websockets route for the Fidus Writer collaboration protocol,
served by Aethonan's native routes (Aethonan is the Fidus Writer fork of
Granian). Replaces the Django Channels path
(`/ws/document/<id>/`) on deployments that run Aethonan; a no-op everywhere
else.

## Layout

| Path | What |
|---|---|
| `src/lib.rs` | The `aethonan._aethonan` extension module: `configure(json)`, the runtime, the logger, the route handler |
| `src/config.rs` | The `configure(json)` payload (database, session, tables, intervals, relay, secrets) |
| `src/connection.rs` | The websocket protocol: counters, subscribe, auth/rights wiring, diff/chat/fan-out |
| `src/protocol.rs` | The per-connection `c`/`s` counters and the 10-entry resend ring buffer |
| `src/session.rs` | The live document sessions (editor, version, diff log, comments/bibliography, participants) |
| `src/store.rs` | The typed `sqlx` database enum (SQLite/Postgres/MySQL, MySQL also via Unix socket) and the direct document save |
| `src/auth.rs` | Session cookie → user (Django `signing.dumps` format, HMAC verified) |
| `src/rights.rs` | Rights resolution/enforcement/re-read, comment filtering ports |
| `src/relay.rs` | The `/ws/base/` relay client and the periodic rights re-read |
| `src/bin/wsload.rs` | The load generator |
| `bench/` | run.sh, matrix.sh, final.sh, h2_probe.py, h2_full.py, differential.py, setup_document.py |
| `install.py` | Installs the built `.so` over Aethonan's `_aethonan` (atomic rename) |

## Hard rules (invariants)

- **The native route is optional.** Never import the native module at
  application import time, never require it, never require a setting or a
  database a Channels-only site does not have. The one hook is the guarded
  `configure(json)` call in `fiduswriter-server-backend/fiduswriter/asgi.py`;
  a missing module must be a no-op. The route is registered by `configure()`
  only — never at module import — so unsupported deployments (E2EE enabled,
  non-db session engine, Oracle, missing schema) simply keep the Python
  consumer.
- **Cast integer columns to 64-bit in SQL**: `store.rs` decodes integer
  columns into Rust `i64`; wrap them with `Flavour::int64_cast` so MySQL
  32-bit `INT`/`INT UNSIGNED` and Postgres `INT4` decode cleanly through
  `sqlx`. Only append `AS alias` in the `SELECT` list — never inside `WHERE`
  (`CAST(...) AS alias = ?` in `WHERE` is a syntax error on MySQL/Postgres).
- **Serialize saves per session and persist `iu` updates**: all document DB
  writes go through `connection::write_session_to_db`, which holds
  `session.save_lock` across the write and only advances `last_saved_version`
  to the written snapshot version (not the live `session.version`, which may
  already have newer diffs). Never spawn unsynchronized concurrent saves of
  the same session. Keep `handle_diff` handling all diff sub-updates Python
  handles (`ds`, `cu`, `bu`, `iu`, `ti`), and keep failed-step handling
  (`refetch_doc` to sender via `unfixable` plus notifications to peers)
  aligned with `document/consumers.py`.
- **The wire protocol must stay byte-identical** to
  `base/base_consumer.py` + `document/consumers.py` (counters, ring buffer,
  message types). The frontend must not need changes; the Python consumer
  stays the reference implementation and stays covered by CI.
- **`vendor/sqlx-mysql` is a patched copy of sqlx-mysql 0.8.6** referenced via
  `[patch.crates-io]` in `Cargo.toml`: it adds `MySqlStream::is_unix_socket` and
  sends cleartext `caching_sha2_password`/`sha256_password` passwords over
  Unix sockets (MySQL treats UDS as secure transport; stock sqlx only checks
  `is_tls` and fails RSA auth with 1045). Review when upgrading `sqlx`.
- **Keep the rlib model**: Aethonan is an rlib dependency; a handler change
  relinks the small crate (incremental ~1.65 s). Do not recompile Aethonan
  for handler changes; do not introduce a dlopen plugin.
- The committed dependencies are the git forks on GitHub
  (`fiduswriter/granian` branch `aethonan`,
  `fiduswriter/prosemirror-rs` branch `main`). For development against
  local checkouts, run `dev-scripts/switch-local-deps.sh local` in the
  fiduswriter repo (it rewrites `Cargo.toml` to path dependencies on the
  sibling checkouts); run it with `npm` to switch back before committing.

## Commands

```bash
cargo build --release          # libfiduswriter_native.so + wsload
cargo test --release           # unit tests (protocol, auth, rights)
bash bench/run.sh native 1 10  # one benchmark arm (python|native)
bash bench/final.sh out.txt    # the matrix, 3 repeats (ARMS=native to limit)
python bench/differential.py   # same load through both backends, DB state compared
```

Installing the module into the benchmark venv:
`python install.py target/release/libfiduswriter_native.so`.

## Environment and traps

- The bench environments live in `/tmp/kilo` (gone after a reboot; recreate
  with `bench/install-pypy.sh` for PyPy and by installing
  `fiduswriter-server-backend/fiduswriter/requirements.txt` plus
  `pip install --no-build-isolation /path/to/aethonan` (the local checkout,
  still named `granian`) for CPython).
- Aethonan sets `SO_REUSEPORT`: stale benchmark servers keep load-balancing
  the port. `bench/run.sh` kills them before/after a run; never mix a
  `pkill -f <pattern>` with a server start in one shell command (the pattern
  matches the shell's own command line).
- Never overwrite a loaded `_aethonan.so` in place (SIGBUS); `install.py`
  renames atomically.
- `bench/run.sh` resets the benchmark document to version 0 before each run:
  the sessions load the document from the database, and a stale version
  breaks the load generator's catch-up.
- The load generator and the h2 probes must wait for the `connections`
  bootstrap frame and echo the server counter from *every* received frame;
  an h2 handshake read must keep `DataReceived` events (the first websocket
  frames arrive with the response headers).
- Django session rows are `signing.dumps` payloads (HMAC, optional zlib), not
  base64 pickles.
- Stock Aethonan modules for the "python" arm: `/tmp/kilo/aethonan-{cpython,pypy}.so`
  (rebuild after pulling the fork).
- Unthrottled `wsload` with several clients is a worst-case robustness test,
  not a throughput test: sibling diffs collide by design, both arms livelock,
  and clients recover only via `refetch_doc` (wsload reconnects). Use
  `RATE=10` (human-shaped) for any multi-client numbers.
- **Saves are coalesced on purpose** (one pending per session): at high
  throughput the fsync-bound SQLite queue grew without bound, throttled the
  collaboration, and could leave an older snapshot as the last writer. Do
  not remove the `save_pending` flag.
- The shutdown flush (`aethonan._aethonan.flush()`, called from the lifespan
  handler in `base/routing.py`) waits for in-flight saves before writing, so
  it must be the last writer.
- Worker RSS of ~1 GB after short bursts on a 24-core box is glibc malloc
  arenas across the tokio threads, most likely; revisit with an allocator or
  `MALLOC_ARENA_MAX` before shipping.
- PyPy is 2.4–2.6× slower than CPython for this workload (no orjson, no Rust
  ProseMirror engine); the native route removes the question entirely.

## Benchmarks (24-core shared box, load avg 2–8, medians)

| arm | clients | frames/s | p50 | p99 |
|---|---|---|---|---|
| native | 1 | 27 000–52 000 | 15–28 µs | 66–500 µs |
| python (Channels) | 1 | 1 200–2 200 | ~180 µs | 10–19 ms |
| native vs python | 5, 10 diffs/s/client | 105 vs 3 confirmed under load | | |

Single client is ~15–25× native. At 500 idle connections the python arm
spends ~100 ms CPU per accepted connection (~20 cores just to accept), the
native one ~7 ms. The periodic save dominates the Python consumer (5.4×
throughput when disabled); the coalesced Rust save is free on the hot path.
Python's p99 is the save: it runs before `confirm_diff`, so every 30th
keystroke waits for it.

## Known gaps

- E2EE documents stay on the Python consumer (`E2EE_MODE != "disabled"`
  disables the whole route).
- Image updates (`iu`) are not persisted (usermedia stays with Django).
- Participant avatars are sent as empty strings (usermedia lookup).
- Port pinning / `redirect` (multi-entry `PORTS`) is not implemented.
- MySQL store arm (over Unix socket via Django's `HOST` path or
  `OPTIONS.unix_socket`, `mysql_native_password` and `caching_sha2_password`)
  is covered locally against MySQL 8 with the native collaboration suites;
  CI's native job runs against SQLite.
- The Python consumer's teardown can deadlock under many simultaneous
  websocket disconnects (pre-existing); bounded by
  `--workers-kill-timeout` (wired into the `runserver` command, default 30s).

## CI

The `test-native-ws` job in `fiduswriter/.github/workflows/main.yml` builds
this crate, installs the module over the aethonan fork, and runs the
collaboration-critical Django suites through the native route (the live test
server runs aethonan, so the browser websockets hit the Rust path). It sets
`FIDUSWRITER_REQUIRE_NATIVE_WS=1`, which makes
`base.tests.test_views_unit.NativeWebsocketsActivationTest` hard-fail the job
if the route does not configure — a silent fallback to the Python consumer
would otherwise pass unnoticed. E2EE suites then run with stock aethonan
restored (the native route refuses encrypted documents). The regular test
matrix keeps covering the Python consumer unchanged.
