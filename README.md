# Credit Approval System (Django + DRF + PostgreSQL + Celery + Redis)

## Quick Start
1. **Copy environment file**
   ```bash
   cp .env.example .env
   ```
2. **Place your Excel data** in `./data/` with names in `.env` (defaults are `customer_data.xlsx` and `loan_data.xlsx`).
3. **Launch stack**
   ```bash
   docker compose up --build
   ```
4. **Trigger ingestion (one-time)**
   ```bash
   docker compose exec web python manage.py shell -c "from creditapp.core.tasks import ingest_initial_data; ingest_initial_data.delay()"
   ```

## API Endpoints
- `POST /register`
- `POST /check-eligibility`
- `POST /create-loan`
- `GET  /view-loan/<loan_id>`
- `GET  /view-loans/<customer_id>`

### Example Payloads
**/register (POST)**
```json
{
  "first_name":"John",
  "last_name":"Doe",
  "age":30,
  "monthly_income":80000,
  "phone_number":"9876543210"
}
```

**/check-eligibility (POST)**
```json
{
  "customer_id":1,
  "loan_amount":500000,
  "interest_rate":14.0,
  "tenure":24
}
```

**/create-loan (POST)**
```json
{
  "customer_id":1,
  "loan_amount":500000,
  "interest_rate":10.0,
  "tenure":24
}
```

## Scoring Model (Weighted, Max 100)
- On-time EMI ratio **40%**
- Past loans count (fewer better) **20%**
- Activity in current year (no new loans preferred) **10%**
- Approved volume utilization **20%**
- **Hard rule**: if `current_debt > approved_limit` then score = 0

Approval slabs:
- `score > 50` → approve
- `30 < score ≤ 50` → approve if interest ≥ **12%**
- `10 < score ≤ 30` → approve if interest ≥ **16%**
- `score ≤ 10` → **reject**
- **Affordability**: total EMIs (current + proposed) ≤ **50%** of monthly salary

## Dev Notes
- Compound EMI formula with monthly rate.
- `approved_limit = round(36 * monthly_income)` to nearest lakh.
- Celery task `ingest_initial_data` expects Excel headers as in assignment.

## License
MIT
