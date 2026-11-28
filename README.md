# ERPNext & Frappe Locust Performance Testing Template

A clean, reproducible, beginner-friendly starter template for automated load testing of ERPNext and Frappe applications using Locust.

## Repository Layout

| Configuration | File to Edit | Description |
|---|---|---|
| **Host, users, duration, thresholds** | `config/suite.json` | Sets base URL, login endpoint, SLA thresholds, and target virtual user parameters. |
| **Test accounts** | `config/credentials.csv` | Created from `config/credentials.example.csv`. Kept local and gitignored. |
| **DocTypes to test** | `doctypes/scenarios.json` | Add captured `View List` and `Open Document` endpoints under `"scenarios": [...]`. |
| **Reports to test** | `reports/scenarios.json` | Add captured query-report endpoints under `"scenarios": [...]`. |

---

## Quickstart Guide

### 1. Configure Target & Accounts
1. Edit `config/suite.json` and set `"host"` to your target ERPNext environment (e.g. `https://erp.example.com`).
2. Copy the template account file:
   ```bash
   cp config/credentials.example.csv config/credentials.csv
   ```
3. Populate `config/credentials.csv` with dedicated non-admin test users (`email,password`).

### 2. Add Captured Endpoints
Open your browser DevTools (Network tab) on your target Frappe instance:
- **For DocTypes:** Capture `POST /api/method/frappe.desk.reportview.get` (List view) or `GET /api/method/frappe.desk.form.load.getdoc` (Document load). Add entries into `doctypes/scenarios.json`.
- **For Reports:** Capture `POST /api/method/frappe.desk.query_report.run`. Add entries into `reports/scenarios.json`.

Each entry automatically creates a runnable Locust user class named `ErpNext_<id>_<name>`.

### 3. Run Verification & Tests
```bash
# Run unit tests
python3 -m unittest discover -s tests -v

# Inspect available Locust user classes
locust -f locustfile.py --list
```

### 4. Execute Tests

**Single-user smoke test:**
```bash
locust -f locustfile.py <UserClass> --headless -u 1 -r 1 -t 30s --csv=results/smoke/<scenario>
```

**Full concurrent load test:**
```bash
locust -f locustfile.py <UserClass> --headless -u <users> -r <spawn-rate> -t <duration> --csv=results/load/<scenario> --html=results/load/<scenario>-report.html
```

**Interactive Web UI (with class picker):**
```bash
locust -f locustfile.py --class-picker
```
Open `http://localhost:8089` in your browser.
