"""Engine: config, accounts, auth/session, rate limiting, API calls, errors."""
from __future__ import annotations

import json
import os
import re
import sys
import time

import requests
from dotenv import load_dotenv


# Set once in main() from the active command's --json flag. When True, fatal
# errors are emitted as a parseable {"error": {...}} object on STDOUT (for an
# orchestrating caller such as Claude Code) instead of only human text on stderr.
_JSON_OUTPUT = False

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(BASE_DIR, ".env"))

# Pinned to v5 (current stable). Using the unpinned ".../drak/json" endpoint
# would silently follow the newest version and could break on a major bump.
API_BASE = "https://api.sklik.cz/drak/json/v5"

# ---------------------------------------------------------------------------
# Multi-account support
# ---------------------------------------------------------------------------
# Each account is a SEPARATE Sklik login with its OWN API token (and therefore
# its own session). Select with the global `--account` flag.
# `--user-id` is different: it acts on a MANAGED account UNDER the active login.
#
# Tokens come from environment variables (in .env):
#   SKLIK_API_TOKEN          -> the "default" account (used when --account omitted)
#   SKLIK_API_TOKEN_<NAME>   -> a named account, selected with --account <name>
# Accounts are discovered from the environment at runtime — no names are
# hardcoded, so any number of logins can be configured.
DEFAULT_ACCOUNT = "default"

# Set by set_account() (called from main() once args are parsed).
ACTIVE_ACCOUNT = DEFAULT_ACCOUNT


def _token_env_var(account: str) -> str:
    """Environment variable holding the API token for a given account name."""
    if account == DEFAULT_ACCOUNT:
        return "SKLIK_API_TOKEN"
    return f"SKLIK_API_TOKEN_{account.upper()}"


def _available_accounts() -> list[str]:
    """Account names that have a token configured in the environment."""
    accounts = []
    if os.getenv("SKLIK_API_TOKEN"):
        accounts.append(DEFAULT_ACCOUNT)
    prefix = "SKLIK_API_TOKEN_"
    for key in os.environ:
        if key.startswith(prefix) and os.getenv(key):
            accounts.append(key[len(prefix):].lower())
    return accounts


def set_account(account: str) -> None:
    """Select the active Sklik login for this invocation."""
    global ACTIVE_ACCOUNT, _current_session
    ACTIVE_ACCOUNT = account
    _current_session = None  # different account => different session


def _get_token() -> str:
    """API token for the active account."""
    return os.getenv(_token_env_var(ACTIVE_ACCOUNT), "")


def _session_cache_path() -> str:
    """Per-account session cache file (sessions are not shared across logins)."""
    return os.path.join(BASE_DIR, f".session_cache_{ACTIVE_ACCOUNT}.json")


# ---------------------------------------------------------------------------
# Auth & Session helpers
# ---------------------------------------------------------------------------

def _fail_if_secret_reference(token: str, env_var: str) -> None:
    """Stop with a clear message when a token is an unresolved `op://…` reference.

    Opt-in setup (see README, "Tokeny ve správci hesel"): `.env` may hold
    1Password secret references instead of tokens, which `./run-op.sh` resolves
    into the environment before Python starts. Started through plain `./run.sh`
    the reference itself would be sent to the API as if it were the token —
    a confusing auth failure, and the vault/item names leave the machine.
    A real token never starts with `op://`, so plain-token setups never get here.
    The reference is deliberately not echoed.
    """
    if token.startswith("op://"):
        _fail_msg(
            f"{env_var} holds an unresolved 1Password reference (op://…), not a "
            "token. Run the same command through ./run-op.sh instead of ./run.sh "
            "(it resolves the references via `op run`), or put the plain token "
            "into .env.",
            account=ACTIVE_ACCOUNT, envVar=env_var,
        )


def check_config() -> None:
    token = _get_token()
    _fail_if_secret_reference(token, _token_env_var(ACTIVE_ACCOUNT))
    if not token or token.startswith("your-"):
        env_var = _token_env_var(ACTIVE_ACCOUNT)
        msg = (f"{env_var} not set for account '{ACTIVE_ACCOUNT}'. "
               f"Add it to .env (see .env.example).")
        available = _available_accounts()
        if available:
            msg += f" Configured accounts: {', '.join(available)}."
        _fail_msg(msg, account=ACTIVE_ACCOUNT, configuredAccounts=_available_accounts())


def _load_session() -> str | None:
    """Load cached session for the active account if still valid."""
    path = _session_cache_path()
    if os.path.exists(path):
        with open(path, "r") as f:
            cache = json.load(f)
        if cache.get("expires_at", 0) > time.time():
            return cache["session"]
    return None


def _save_session(session: str) -> None:
    """Cache session for 25 minutes (per active account)."""
    with open(_session_cache_path(), "w") as f:
        json.dump({
            "session": session,
            "expires_at": time.time() + 1500,  # 25 min
        }, f)


def _login() -> str:
    """Authenticate via the active account's token, return session string."""
    resp = requests.post(
        f"{API_BASE}/client.loginByToken",
        json=[_get_token()],
        timeout=30,
    )
    data = resp.json()
    if data.get("status") != 200:
        _fail("client.loginByToken", data)
    session = data["session"]
    _save_session(session)
    return session


def _get_session() -> str:
    """Get valid session (from cache or fresh login)."""
    session = _load_session()
    if session:
        return session
    return _login()


# ---------------------------------------------------------------------------
# Rate limiting — local, cross-session request budget per account
# ---------------------------------------------------------------------------
# Sklik enforces a per-account minuteRequestLimit / dayRequestLimit (queryable
# at runtime via the api.limits method — the numbers are NOT published and are
# account-specific). Exceeding them returns status 429 and, if abused, can get
# an account throttled or blocked. To respect the budget even across separate
# CLI runs and parallel sessions, we keep a rolling log of our own request
# timestamps in a per-account file (sibling to the session cache) and check it
# BEFORE every call — proactively, not just reactively after a 429.
#
# Behaviour: minute ceiling -> wait out the rolling 60s window, then proceed;
# day ceiling -> refuse the call (never loop), so a runaway job can't keep
# hammering an account that is already at its daily limit.

RATE_LIMIT_SAFETY = 0.9        # use at most 90% of the account's stated limits
RATE_LIMIT_REFRESH = 86400     # re-fetch api.limits at most once a day (seconds)
RATE_LIMIT_MAX_WAIT = 180      # max seconds to wait out a full minute window
# Conservative fallbacks if api.limits can't be fetched (real values are usually
# higher — better to throttle a little early than risk a block).
RATE_LIMIT_FALLBACK_MINUTE = 250
RATE_LIMIT_FALLBACK_DAY = 100000
# Max rows one list/report call may return (api.limits → statsDataLimit); also
# the paging step size, see _fetch_all.
LIST_PAGE_SIZE_FALLBACK = 5000


def _rate_limit_path() -> str:
    """Per-account rolling request-budget file (not shared across logins)."""
    return os.path.join(BASE_DIR, f".rate_limit_{ACTIVE_ACCOUNT}.json")


# The budget file is shared by every process acting on the same login (several
# terminals, parallel agents). All reads and writes go through _rate_lock(), and
# writes replace the file atomically, so a reader never sees a half-written file
# and a process that slept on the minute ceiling cannot overwrite what others
# recorded meanwhile.
RATE_LOCK_TIMEOUT = 30.0  # seconds to wait for the lock before going on without it
_rate_lock_depth = 0


def _rate_lock_path() -> str:
    return os.path.join(BASE_DIR, f".rate_limit_{ACTIVE_ACCOUNT}.lock")


class _rate_lock:
    """Cross-process exclusive lock on the budget file (re-entrant per process).

    Best effort: if the lock file cannot be opened or the lock is not acquired
    within RATE_LOCK_TIMEOUT, it proceeds unlocked — bookkeeping must never
    break a real operation."""

    def __enter__(self) -> "_rate_lock":
        global _rate_lock_depth
        self._fh = None
        _rate_lock_depth += 1
        if _rate_lock_depth > 1:
            return self
        try:
            fh = open(_rate_lock_path(), "a+")
        except OSError:
            return self
        deadline = time.monotonic() + RATE_LOCK_TIMEOUT
        while True:
            try:
                _lock_fh(fh)
                self._fh = fh
                return self
            except OSError:
                if time.monotonic() >= deadline:
                    fh.close()
                    print(f"WARNING: request-budget lock for '{ACTIVE_ACCOUNT}' busy for "
                          f"{RATE_LOCK_TIMEOUT:.0f}s — proceeding without it.", file=sys.stderr)
                    return self
                time.sleep(0.05)

    def __exit__(self, *exc: object) -> None:
        global _rate_lock_depth
        _rate_lock_depth -= 1
        if self._fh is not None:
            try:
                _unlock_fh(self._fh)
            except OSError:
                pass
            self._fh.close()


if os.name == "nt":
    import msvcrt

    def _lock_fh(fh) -> None:  # type: ignore[no-untyped-def]
        fh.seek(0)
        msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)

    def _unlock_fh(fh) -> None:  # type: ignore[no-untyped-def]
        fh.seek(0)
        msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
else:
    import fcntl

    def _lock_fh(fh) -> None:  # type: ignore[no-untyped-def]
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)

    def _unlock_fh(fh) -> None:  # type: ignore[no-untyped-def]
        fcntl.flock(fh.fileno(), fcntl.LOCK_UN)


def _load_rate_state() -> dict:
    path = _rate_limit_path()
    if os.path.exists(path):
        try:
            with open(path) as f:
                state = json.load(f)
            if isinstance(state, dict):
                return state
        except (json.JSONDecodeError, OSError):
            pass
    return {"requests": [], "limits": None, "limits_fetched": 0}


def _save_rate_state(state: dict) -> None:
    """Write the state atomically (temp file + os.replace)."""
    path = _rate_limit_path()
    tmp = f"{path}.{os.getpid()}.tmp"
    try:
        with open(tmp, "w") as f:
            json.dump(state, f)
        os.replace(tmp, path)
    except OSError:
        # bookkeeping must never break a real operation
        try:
            os.remove(tmp)
        except OSError:
            pass


def _prune(reqs: list, now: float) -> list:
    """Keep the last 24 h; drop timestamps from the future (clock moved back)."""
    return [t for t in reqs if isinstance(t, (int, float)) and 0 <= now - t < 86400]


def _ensure_limits(user_id: int | None) -> dict:
    """Return cached {minute, day, page} limits, refreshing via api.limits
    at most once a day. Falls back to conservative defaults if unavailable.

    `page` is `statsDataLimit` — the max rows one list/report call may return,
    i.e. the paging step size (see _fetch_all)."""
    with _rate_lock():
        state = _load_rate_state()
    cached = state.get("limits")
    if cached and (time.time() - state.get("limits_fetched", 0)) < RATE_LIMIT_REFRESH:
        return cached

    minute, day = RATE_LIMIT_FALLBACK_MINUTE, RATE_LIMIT_FALLBACK_DAY
    page = LIST_PAGE_SIZE_FALLBACK
    try:
        # _throttle=False: avoids recursing back into the throttle (this call is
        # itself counted by _record_request, just not pre-checked).
        # No user_id: limits belong to the login, and api.limits rejects a
        # managed userId with 400. _soft=True: a failure must not print an
        # error onto stdout, where it would corrupt the command's --json output.
        data = _api_call("api.limits", _throttle=False, _soft=True)
        if data.get("status") in (200, 206):
            lim = data.get("limits", {}) or {}
            minute = int(lim.get("minuteRequestLimit") or minute)
            day = int(lim.get("dayRequestLimit") or day)
            page = int(lim.get("statsDataLimit") or page)
    except SystemExit:
        pass  # transient api.limits failure — keep fallbacks, retry next day

    result = {"minute": minute, "day": day, "page": page}
    # Re-load under the lock: the api.limits call above (and other processes)
    # recorded request timestamps meanwhile.
    with _rate_lock():
        state = _load_rate_state()
        state["limits"] = result
        state["limits_fetched"] = time.time()
        _save_rate_state(state)
    return result


def _throttle_request(user_id: int | None) -> None:
    """Enforce the local per-account request budget before an API call.

    The state is re-read from disk on every pass (under the lock), so time
    spent sleeping on the minute ceiling never overwrites requests that other
    processes recorded in the meantime."""
    limits = _ensure_limits(user_id)
    minute_cap = max(1, int(limits["minute"] * RATE_LIMIT_SAFETY))
    day_cap = max(1, int(limits["day"] * RATE_LIMIT_SAFETY))

    waited = 0.0
    while True:
        with _rate_lock():
            state = _load_rate_state()
            now = time.time()
            reqs = _prune(state.get("requests", []), now)

            # Day ceiling — hard stop, never loop.
            if len(reqs) >= day_cap:
                wait_h = (86400 - (now - min(reqs))) / 3600
                state["requests"] = reqs
                _save_rate_state(state)
                day_full = True
            else:
                day_full = False
                minute_reqs = [t for t in reqs if now - t < 60]
                if len(minute_reqs) < minute_cap:
                    return
                sleep_for = max(1.0, 60 - (now - min(minute_reqs)) + 0.5)
        if day_full:
            _fail_msg(
                f"daily request budget reached for account '{ACTIVE_ACCOUNT}' "
                f"({len(reqs)}/{limits['day']} incl. {int(RATE_LIMIT_SAFETY*100)}% safety "
                f"margin). Resets in ~{wait_h:.1f}h. Aborting to protect the account.",
                account=ACTIVE_ACCOUNT, resetsInHours=round(wait_h, 1),
            )

        # Minute ceiling — wait out the rolling 60s window (lock released).
        if waited + sleep_for > RATE_LIMIT_MAX_WAIT:
            print(
                f"WARNING: minute request budget for '{ACTIVE_ACCOUNT}' still full "
                f"after {int(waited)}s — proceeding; Sklik may return 429.",
                file=sys.stderr,
            )
            return
        print(
            f"Rate budget: {len(minute_reqs)}/{limits['minute']} req/min for "
            f"'{ACTIVE_ACCOUNT}', waiting {sleep_for:.0f}s…",
            file=sys.stderr,
        )
        time.sleep(sleep_for)
        waited += sleep_for


def _record_request() -> None:
    """Append the current request's timestamp to the rolling local budget."""
    with _rate_lock():
        state = _load_rate_state()
        now = time.time()
        reqs = _prune(state.get("requests", []), now)
        reqs.append(now)
        state["requests"] = reqs
        _save_rate_state(state)


# ---------------------------------------------------------------------------
# API call helper
# ---------------------------------------------------------------------------

_current_session: str | None = None


def _extract_diagnostics(data: dict) -> list[str]:
    """Flatten Sklik diagnostics (dict {problems:[…]} OR list) into readable lines."""
    diag = data.get("diagnostics")
    out: list[str] = []
    if isinstance(diag, dict):
        for p in diag.get("problems", []):
            if isinstance(p, dict):
                out.append(f"{p.get('field', '')}: {p.get('problemMessage', p.get('id', ''))}".strip(": ").strip())
            else:
                out.append(str(p))
    elif isinstance(diag, list):
        for d in diag:
            if isinstance(d, dict):
                parts = [str(d.get("id", "")).strip()]
                if d.get("field"):
                    parts.append(f"field={d.get('field')}")
                if d.get("type"):
                    parts.append(f"type={d.get('type')}")
                if d.get("problemMessage"):
                    parts.append(str(d.get("problemMessage")))
                out.append(" ".join(p for p in parts if p))
            else:
                out.append(str(d))
    return [o for o in out if o]


def _fail(method: str, data: dict) -> None:
    """Emit a Sklik API error and exit non-zero.

    In --json mode the error is written as a parseable {"error": {...}} object on
    STDOUT so an orchestrating caller (e.g. Claude Code) can read it; otherwise a
    human-readable message goes to stderr. Either way the real diagnostics
    (e.g. ad_duplicate_in_db) are surfaced, never swallowed by a warning.
    """
    status = data.get("status")
    message = data.get("statusMessage")
    problems = _extract_diagnostics(data)
    if method.startswith("conversions.") and _is_sem_blocked(data):
        problems.append("This account has SEM (Seznam Event Measurement) activated, "
                        "which disables the conversions.* API methods. Manage "
                        "conversions in the Sklik web interface instead.")
    if _JSON_OUTPUT:
        print(json.dumps({"error": {
            "method": method,
            "status": status,
            "message": message,
            "diagnostics": problems,
        }}, indent=2, ensure_ascii=False, default=str))
    else:
        print(f"ERROR: {method} returned {status}: {message}", file=sys.stderr)
        for p in problems:
            print(f"  - {p}", file=sys.stderr)
    sys.exit(1)


def _fail_msg(message: str, **extra: object) -> None:
    """Emit a non-API fatal error (bad args, local budget, not-found) and exit.

    Structured on stdout in --json mode, plain on stderr otherwise — same
    contract as _fail so callers get a consistent, parseable failure shape.
    """
    if _JSON_OUTPUT:
        print(json.dumps({"error": {"message": message, **extra}},
                         indent=2, ensure_ascii=False, default=str))
    else:
        print(f"ERROR: {message}", file=sys.stderr)
    sys.exit(1)


def _parse_response(method: str, resp: requests.Response) -> dict:
    """JSON body of a DRAK answer. Since DRAK 11.24.3 (2026-07-21) an exceeded
    request limit also comes back as HTTP 429, sometimes WITHOUT a JSON body —
    map it to the same `status: 429` the retry below already handles instead of
    failing on "non-JSON response"."""
    try:
        data = resp.json()
    except ValueError:
        data = None
    if resp.status_code == 429 and not (isinstance(data, dict) and data.get("status")):
        return {"status": 429}
    if not isinstance(data, dict):
        _fail_msg(f"{method} returned non-JSON response (HTTP {resp.status_code}) — "
                  f"likely an unknown method name or an API outage.",
                  method=method, httpStatus=resp.status_code)
    return data


def _api_call(method: str, params: list | None = None, user_id: int | None = None,
              _throttle: bool = True, _retries: int = 0, _soft: bool = False) -> dict:
    """Make a Sklik DRAK API call with session management.

    First param is always the user struct with session.
    Handles 401 by re-authenticating once.

    Respects the account's per-minute / per-day request budget (tracked locally
    across sessions); `_throttle=False` skips the pre-check (used only for the
    api.limits fetch itself, which is still counted).

    `_soft=True` returns the raw response dict on a non-2xx status instead of
    printing an error and exiting — used for dry-run validation (ads.check) where
    the caller inspects the diagnostics and decides what to do.
    """
    global _current_session

    if _current_session is None:
        _current_session = _get_session()

    # Stay inside the account's request budget before spending a request.
    if _throttle:
        _throttle_request(user_id)
    _record_request()

    user_struct: dict[str, str | int] = {"session": _current_session}
    if user_id:
        user_struct["userId"] = user_id

    all_params = [user_struct] + (params or [])

    resp = requests.post(
        f"{API_BASE}/{method}",
        json=all_params,
        timeout=60,
    )
    data = _parse_response(method, resp)

    # Handle expired session — re-auth once
    if data.get("status") == 401:
        _current_session = _login()
        all_params[0] = {"session": _current_session}
        if user_id:
            all_params[0]["userId"] = user_id
        resp = requests.post(
            f"{API_BASE}/{method}",
            json=all_params,
            timeout=60,
        )
        data = _parse_response(method, resp)

    # Update cached session from response
    if "session" in data and data["session"]:
        _current_session = data["session"]
        _save_session(_current_session)

    # Handle rate limiting (429) — capped, backing-off retry so a throttled
    # account is never hammered in an infinite loop.
    if data.get("status") == 429:
        if _retries >= 3:
            _fail_msg(f"{method} still rate-limited (429) after {_retries} retries — "
                      f"giving up to protect account '{ACTIVE_ACCOUNT}'.",
                      method=method, status=429)
        wait = 5 * (_retries + 1)  # 5s, 10s, 15s
        print(f"Rate limited (429), waiting {wait}s… (retry {_retries + 1}/3)", file=sys.stderr)
        time.sleep(wait)
        return _api_call(method, params, user_id, _throttle=_throttle,
                         _retries=_retries + 1, _soft=_soft)

    # Handle errors
    if data.get("status") not in (200, 206):
        if _soft:
            return data  # caller inspects diagnostics (dry-run validation)
        _fail(method, data)

    # Show warnings from 206
    if data.get("status") == 206:
        diag = data.get("diagnostics")
        if isinstance(diag, list):
            for d in diag:
                if isinstance(d, dict) and d.get("type") == "warning":
                    print(f"WARNING: {d.get('id')}: {d.get('field', '')}", file=sys.stderr)

    return data


# ---------------------------------------------------------------------------
# Paging for *.list methods
# ---------------------------------------------------------------------------
# The list methods take `limit`/`offset` in displayOptions, return NO total
# count, and silently give you just the first page — so a single call with a
# hardcoded limit quietly truncates every account bigger than that number
# (this shipped in `campaigns` as limit=100 until v1.9.0). There is no
# "give me everything" switch: the only correct read is to walk offsets until
# a short page comes back. Page size is the account's `statsDataLimit`
# (5000 by default); asking for more fails with
# `406 You are requiring too much data in one request`.

LIST_MAX_ITEMS = 200000  # runaway guard; a hit is reported, never silent


def _list_page_size(user_id: int | None) -> int:
    """Account's max rows per list/report call (cached with the rate limits)."""
    limits = _ensure_limits(user_id)
    size = limits.get("page") or LIST_PAGE_SIZE_FALLBACK
    return max(1, int(size))


def _fetch_all(method: str, restriction: dict, display_columns: list[str],
               result_key: str, user_id: int | None = None,
               page_size: int | None = None) -> list[dict]:
    """Read EVERY row of a `*.list` method, paging through offsets.

    `result_key` is the array key in the response (`campaigns`, `groups`, …).
    Stops when a page comes back shorter than the page size. Hitting
    LIST_MAX_ITEMS prints a warning to stderr (stdout stays parseable in
    --json mode) rather than returning a truncated list as if it were whole.
    """
    size = page_size or _list_page_size(user_id)
    rows: list[dict] = []
    offset = 0
    while True:
        data = _api_call(method, [dict(restriction), {
            "limit": size, "offset": offset, "displayColumns": display_columns,
        }], user_id)
        page = data.get(result_key, []) or []
        rows.extend(page)
        if len(page) < size:
            return rows
        offset += size
        if len(rows) >= LIST_MAX_ITEMS:
            print(f"WARNING: {method} returned more than {LIST_MAX_ITEMS} rows; "
                  f"the list is truncated. Narrow the query.", file=sys.stderr)
            return rows


# ---------------------------------------------------------------------------
# Commands — Conversions (conversion tracking definitions)
# ---------------------------------------------------------------------------
# A "conversion" here is a DEFINITION of a desired action (purchase, signup, …)
# and its value — not the measurement itself. The CLI manages these definitions.
# Note: accounts with SEM (Seznam Event Measurement) activated cannot use the
# conversions.* methods; we surface a friendly message instead of a stacktrace.

def _is_sem_blocked(data: dict) -> bool:
    """Heuristic: detect the SEM-activated restriction on conversions.* methods."""
    msg = (data.get("statusMessage") or "").lower()
    if "event measurement" in msg or "měření událostí" in msg:
        return True
    # Match SEM as a standalone word, not a substring (e.g. "assessment").
    return bool(re.search(r"\bsem\b", msg))


def set_json_output(value: bool) -> None:
    """Enable structured-error-to-stdout mode from the command's --json flag."""
    global _JSON_OUTPUT
    _JSON_OUTPUT = bool(value)
