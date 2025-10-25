import os
import pandas as pd
from celery import shared_task
from django.db import transaction
from django.utils.dateparse import parse_date
from creditapp.settings import DATA_DIR, CUSTOMER_XLSX, LOAN_XLSX
from .models import Customer, Loan
from .utils import monthly_emi, round_to_nearest_lakh

@shared_task
def ingest_initial_data():
    customers_path = os.path.join(DATA_DIR, CUSTOMER_XLSX)
    loans_path = os.path.join(DATA_DIR, LOAN_XLSX)

    if os.path.exists(customers_path):
        df = pd.read_excel(customers_path)
        with transaction.atomic():
            for _, r in df.iterrows():
                c, created = Customer.objects.update_or_create(
                    customer_id=int(r.get('customer_id')) if 'customer_id' in df.columns and not pd.isna(r.get('customer_id')) else None,
                    defaults={
                        'first_name': str(r.get('first_name', '')),
                        'last_name': str(r.get('last_name', '')),
                        'phone_number': str(r.get('phone_number', '')),
                        'age': int(r.get('age', 0)) if 'age' in df.columns and not pd.isna(r.get('age')) else 0,
                        'monthly_salary': int(r.get('monthly_salary', 0)),
                        'approved_limit': int(r.get('approved_limit', round_to_nearest_lakh(36*int(r.get('monthly_salary',0))))),
                        'current_debt': float(r.get('current_debt', 0.0) or 0.0),
                    }
                )

    if os.path.exists(loans_path):
        df = pd.read_excel(loans_path)
        with transaction.atomic():
            for _, r in df.iterrows():
                cust_id = int(r.get('customer id'))
                try:
                    customer = Customer.objects.get(customer_id=cust_id)
                except Customer.DoesNotExist:
                    continue
                loan_amount = float(r.get('loan amount', 0.0) or 0.0)
                tenure = int(r.get('tenure', 0) or 0)
                rate = float(r.get('interest rate', 0.0) or 0.0)
                emi = float(r.get('monthly repayment (emi)', 0.0) or 0.0)
                ontime = int(r.get('EMIs paid on time', 0) or 0)
                start_date = parse_date(str(r.get('start date'))) if r.get('start date') else None
                end_date = parse_date(str(r.get('end date'))) if r.get('end date') else None

                if emi == 0 and loan_amount and tenure:
                    emi = monthly_emi(loan_amount, rate, tenure)

                # If 'loan id' present, use it to idempotently load
                kwargs = {}
                if 'loan id' in df.columns and not pd.isna(r.get('loan id')):
                    kwargs['loan_id'] = int(r.get('loan id'))

                Loan.objects.update_or_create(
                    **kwargs,
                    defaults={
                        'customer': customer,
                        'loan_amount': loan_amount,
                        'tenure': tenure,
                        'interest_rate': rate,
                        'monthly_installment': emi,
                        'emis_paid_on_time': ontime,
                        'start_date': start_date,
                        'end_date': end_date,
                        'is_active': True if not end_date else False,
                    }
                )
