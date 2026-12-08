# Security & Resource Hardening Policy (`v1.0.0`)

VOLT is designed as a local/self-hosted quantitative research terminal. No fake live market feeds or privileged remote integrations are enabled by default.

## Implemented Controls (Backend & API)

1. **Upload Size Enforcement (`413 Request Entity Too Large`)**:
   - All CSV endpoints (`/api/v1/datasets/upload` and `/api/v1/datasets/option-chain/upload`) read uploaded bytes safely and reject payloads exceeding `Settings.max_upload_bytes` (default: `10 MB`) with HTTP `413`.
2. **Path-Traversal Sanitization (`sanitize_filename`)**:
   - Uploaded filenames are stripped of forward/backward directory components and OS-unsafe control characters (`<>:"|?*\x00-\x1f`) via `app.services.data.datasets.sanitize_filename` before persisting dataset metadata.
3. **Strict Input Bounds & NaN/Inf Rejection**:
   - Pydantic schema validation and `validate_finite` / `validate_contract_inputs` reject non-finite numbers (`NaN`, `Inf`), negative/zero spots or strikes, out-of-range steps, and excessive simulation counts:
     - Monte Carlo paths capped at `200,000`; steps capped at `500`.
     - Heston MC paths capped at `100,000`; steps capped at `400`.
     - Crank-Nicolson PDE grid capped at `400 x 400`.
     - Rolling VaR backtest lookback window bounded to `[20, 1000]`.
     - CRR Binomial tree steps bounded cleanly; overflows safeguarded.
4. **CSV Schema, Arbitrage & Data Integrity Checks**:
   - Option-chain uploads reject malformed UTF-8, missing columns, invalid dates, crossed bid/ask quotes (`bid > ask`), duplicate `(observation_date, underlying, expiry, strike, option_type)` rows, and corrupted floats before SQLite persistence, recording SHA-256 checksums for every dataset.
   - Dataset-type separation ensures `option_chain` records cannot be misrouted into historical return volatility endpoints (returning HTTP `422` cleanly).
5. **CORS & HTTP Security Headers**:
   - FastAPI `CORSMiddleware` restricts methods to `["GET", "POST", "OPTIONS"]` across configured local origins (`http://localhost:5173`, `http://127.0.0.1:5173`, `http://localhost:3000`, `http://127.0.0.1:3000`).
   - All responses attach `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and `Referrer-Policy: no-referrer`.

## Reporting Issues

For bug or security reports, open an issue in `SarvagyaX/volt-derivatives-research-engine` with exact reproduction steps and input payloads.
