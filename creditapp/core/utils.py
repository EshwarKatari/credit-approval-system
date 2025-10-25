from __future__ import annotations
from dataclasses import dataclass
from datetime import date
from typing import Tuple
from .models import Customer, Loan
from dateutil.relativedelta import relativedelta
import math

# ----- Finance helpers -----

def round_to_nearest_lakh(x: float) -> int:
    return int(round(x / 100000.0) * 100000)

def monthly_emi(principal: float, annual_rate_percent: float, months: int) -> float:
    if months <= 0:
        return 0.0
    r = (annual_rate_percent / 100.0) / 12.0
    if r == 0:
        return principal / months
    num = principal * r * ((1 + r) ** months)
    den = ((1 + r) ** months) - 1
    return float(num / den)

# ----- Credit scoring (Option A: weighted model, max 100) -----
# Components (weights sum to 0.9; remaining 0.1 implicit for stability):
# 1) On-time EMI ratio (weight 0.40)
# 2) Number of past loans (weight 0.20) -> fewer loans => better
# 3) Loan activity in current year (weight 0.10) -> slight penalty
# 4) Loan approved volume utilization (weight 0.20) -> lower utilization => better
# 5) Hard rule: if debt>limit => score=0

@dataclass
class CreditScore:
    score: float
    components: dict

def compute_credit_score(customer: Customer) -> CreditScore:
    loans = Loan.objects.filter(customer=customer)
    total_loans = loans.count()
    if customer.current_debt > customer.approved_limit:
        return CreditScore(0.0, {"hard_cap": 0})

    # 1) On-time EMI ratio
    total_emis = sum(l.tenure for l in loans) or 1
    ontime_emis = sum(min(l.emis_paid_on_time, l.tenure) for l in loans)
    ontime_ratio = ontime_emis / total_emis  # 0..1
    comp1 = ontime_ratio * 100

    # 2) Past loans count normalization (0..12)
    max_reasonable = 12
    comp2 = max(0.0, (1 - min(total_loans, max_reasonable)/max_reasonable)) * 100

    # 3) Activity current year
    this_year = date.today().year
    active_this_year = loans.filter(start_date__year=this_year).exists()
    comp3 = 100.0 if not active_this_year else 70.0

    # 4) Volume utilization
    total_volume = sum(l.loan_amount for l in loans) or 0.0
    if customer.approved_limit > 0:
        utilization = min(total_volume / customer.approved_limit, 2.0)  # cap
    else:
        utilization = 2.0
    comp4 = max(0.0, (1 - (utilization/2.0))) * 100

    w1, w2, w3, w4 = 0.40, 0.20, 0.10, 0.20
    score = w1*comp1 + w2*comp2 + w3*comp3 + w4*comp4
    score = max(0.0, min(100.0, score))

    return CreditScore(score=score, components={
        "ontime_ratio": round(comp1,2),
        "past_loans": round(comp2,2),
        "activity": round(comp3,2),
        "utilization": round(comp4,2),
    })

def required_min_rate(credit_rating: float) -> Tuple[bool, float]:
    if credit_rating > 50:
        return True, 0.0
    if 50 >= credit_rating > 30:
        return True, 12.0
    if 30 >= credit_rating > 10:
        return True, 16.0
    return False, math.inf

def corrected_interest(input_rate: float, min_rate: float) -> float:
    if min_rate == 0.0:
        return input_rate
    return max(input_rate, min_rate)

def sum_current_emis(customer: Customer) -> float:
    return float(sum(l.monthly_installment for l in Loan.objects.filter(customer=customer, is_active=True)))

def can_afford(customer: Customer, new_emi: float) -> bool:
    return (sum_current_emis(customer) + new_emi) <= (0.5 * customer.monthly_salary)
