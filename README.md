# ERPNext & Frappe Locust Performance Testing Template

A clean, reproducible, beginner-friendly starter template for automated load testing of ERPNext and Frappe applications using Locust.
Right now, `scenarios` are intentionally empty so running Locust sends **zero requests** until you add real captured endpoints and test accounts.

## Repository Layout

| Configuration | File to Edit | Description |
|---|---|---|
| **Reports to test** | `reports/scenarios.json` | Add each captured read-only report under `"scenarios": [...]`. |
| **DocTypes to test** | `doctypes/scenarios.json` | Add each captured `View List` / `Open Document` request under `"scenarios": [...]`. |
| **Test accounts (session auth)** | `config/credentials.csv` | Created from `config/credentials.example.csv`. Kept local and gitignored. |
| **API key auth (optional)** | `.env` | Created from `.env.example`. Uses `FRAPPE_API_KEY` + `FRAPPE_API_SECRET` (or `FRAPPE_API_TOKEN`) instead of login CSV. |
| **Host, users, duration, thresholds** | `config/suite.json` | Sets base URL, login endpoint, SLA thresholds, and `load_profile`. |

> **Do not edit** `locustfile.py`, `scenario_requests.py`, `credentials.py`, or `run_suite.py` for normal usage—they read the files above automatically.

---

## Quickstart Guide

### 1. Configure Target & Authentication
1. Edit `config/suite.json` and set `"host"` and `"login_page_url"` to your target ERPNext environment (e.g. `https://erp.example.com`).
   - `locustfile.py` reads `host`, `login_path`, `credentials_file`, and `load_profile.wait_time_min_s` / `wait_time_max_s`.
   - `run_suite.py` reads `load_profile.users`, `spawn_rate`, and `duration` (defaulting `duration` to `10m`) when running every scenario sequentially.
2. Choose **one** authentication method:
   - **Option A — Session login (`config/credentials.csv`, recommended for realistic multi-user testing):**
     ```bash
     cp config/credentials.example.csv config/credentials.csv
     ```
     Populate `config/credentials.csv` with dedicated non-admin test users (`email,password`), ideally at least as many rows as max concurrent users (`-u`).
   - **Option B — Frappe API token (`.env` or environment variables):**
     ```bash
     cp .env.example .env
     ```
     Set `FRAPPE_API_KEY` and `FRAPPE_API_SECRET` (or `FRAPPE_API_TOKEN=key:secret`). When present, virtual users attach `Authorization: token <key>:<secret>` and skip `/api/method/login`.

### 2. Add Captured Endpoints
Open your browser DevTools (Network tab) on your target Frappe instance after applying all required filters:
- **For DocTypes:** Capture `POST /api/method/frappe.desk.reportview.get` (List view) or `GET /api/method/frappe.desk.form.load.getdoc` (Document load). Add entries into `doctypes/scenarios.json`.
- **For Reports:** Capture `POST /api/method/frappe.desk.query_report.run`. Add entries into `reports/scenarios.json`.

Each entry automatically creates a runnable Locust user class named `ErpNext_<id>_<name>`.

### 3. Run Verification & Tests
```bash
# Run unit tests
python3 -m unittest discover -s tests -v

# Inspect available Locust user classes (before adding scenarios, only ErpNextDryRunUser appears)
locust -f locustfile.py --list
```

### 4. Execute Tests

**Single-user smoke test:**
```bash
locust -f locustfile.py <UserClass> --headless -u 1 -r 1 -t 30s --csv=results/smoke/<scenario> --csv-full-history
```
Check `results/smoke/<scenario>_stats.csv` and confirm `Failure Count` is `0`.

**Sequential full suite (`run_suite.py`):**
```bash
python3 run_suite.py
```
Optional flags (`--dry-run` to preview commands, `-u`/`-r`/`-t` overrides, `--only` to filter IDs or class names):
```bash
python3 run_suite.py --dry-run
python3 run_suite.py -u 20 -r 1 -t 10m
python3 run_suite.py --only R01 --only D01
```

**Single scenario headless load test:**
```bash
locust -f locustfile.py <UserClass> --headless -u <users> -r <spawn-rate> -t <duration> --csv=results/load/<run>/<scenario> --csv-full-history --html=results/load/<run>/<scenario>-report.html
```

**Interactive Web UI (with class picker):**
```bash
locust -f locustfile.py --class-picker
```
Open `http://localhost:8089` in your browser.

### 5. Read Results
Outputs are saved locally inside `results/` (gitignored):
- `*_stats.csv`: Check `95%` (P95 latency), `Max` (slowest outlier), and `Failure Count` (`failures / requests`). Evaluate `D00 Login` separately from your target endpoint.
- `*-report.html`: Visual summary charts and percentile breakdown.
