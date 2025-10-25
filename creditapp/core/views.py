from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework import status
from django.shortcuts import get_object_or_404
from datetime import date

from .models import Customer, Loan
from .serializers import (
    RegisterRequestSerializer, RegisterResponseSerializer,
    CheckEligibilityRequestSerializer, CheckEligibilityResponseSerializer,
    CreateLoanRequestSerializer, CreateLoanResponseSerializer,
    LoanDetailSerializer, LoanListItemSerializer
)
from .utils import (
    round_to_nearest_lakh, monthly_emi, compute_credit_score,
    required_min_rate, corrected_interest, can_afford, sum_current_emis
)

@api_view(['POST'])
def register(request):
    serializer = RegisterRequestSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    data = serializer.validated_data
    first_name = data['first_name']
    last_name = data['last_name']
    age = data['age']
    monthly_income = data['monthly_income']
    phone_number = data['phone_number']

    approved_limit = round_to_nearest_lakh(36 * monthly_income)

    customer, created = Customer.objects.get_or_create(
        phone_number=phone_number,
        defaults={
            'first_name': first_name,
            'last_name': last_name,
            'age': age,
            'monthly_salary': monthly_income,
            'approved_limit': approved_limit,
            'current_debt': 0.0,
        }
    )

    resp = {
        'customer_id': customer.customer_id,
        'name': f"{customer.first_name} {customer.last_name}",
        'age': customer.age,
        'monthly_income': customer.monthly_salary,
        'approved_limit': customer.approved_limit,
        'phone_number': customer.phone_number,
    }
    return Response(RegisterResponseSerializer(resp).data)

@api_view(['POST'])
def check_eligibility(request):
    serializer = CheckEligibilityRequestSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    v = serializer.validated_data
    customer = get_object_or_404(Customer, pk=v['customer_id'])

    cs = compute_credit_score(customer)

    proposed_emi = monthly_emi(v['loan_amount'], v['interest_rate'], v['tenure'])

    if not can_afford(customer, proposed_emi):
        return Response({
            'customer_id': customer.customer_id,
            'approval': False,
            'interest_rate': v['interest_rate'],
            'corrected_interest_rate': v['interest_rate'],
            'tenure': v['tenure'],
            'monthly_installment': round(proposed_emi, 2),
        })

    approved, min_rate = required_min_rate(cs.score)
    corr_rate = corrected_interest(v['interest_rate'], min_rate)
    corr_emi = monthly_emi(v['loan_amount'], corr_rate, v['tenure'])

    return Response({
        'customer_id': customer.customer_id,
        'approval': bool(approved),
        'interest_rate': v['interest_rate'],
        'corrected_interest_rate': round(corr_rate, 2),
        'tenure': v['tenure'],
        'monthly_installment': round(corr_emi, 2),
    })

@api_view(['POST'])
def create_loan(request):
    serializer = CreateLoanRequestSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    v = serializer.validated_data
    customer = get_object_or_404(Customer, pk=v['customer_id'])

    cs = compute_credit_score(customer)

    proposed_emi = monthly_emi(v['loan_amount'], v['interest_rate'], v['tenure'])

    if not can_afford(customer, proposed_emi):
        return Response({
            'loan_id': None,
            'customer_id': customer.customer_id,
            'loan_approved': False,
            'message': 'Sum of EMIs would exceed 50% of monthly salary',
            'monthly_installment': round(proposed_emi, 2)
        })

    approved, min_rate = required_min_rate(cs.score)
    if not approved:
        return Response({
            'loan_id': None,
            'customer_id': customer.customer_id,
            'loan_approved': False,
            'message': 'Credit score insufficient for approval',
            'monthly_installment': round(proposed_emi, 2)
        })

    rate = corrected_interest(v['interest_rate'], min_rate)
    emi = monthly_emi(v['loan_amount'], rate, v['tenure'])

    if not can_afford(customer, emi):
        return Response({
            'loan_id': None,
            'customer_id': customer.customer_id,
            'loan_approved': False,
            'message': 'Corrected rate causes EMI to exceed 50% of salary',
            'monthly_installment': round(emi, 2)
        })

    loan = Loan.objects.create(
        customer=customer,
        loan_amount=v['loan_amount'],
        tenure=v['tenure'],
        interest_rate=rate,
        monthly_installment=emi,
        emis_paid_on_time=0,
        start_date=date.today(),
        is_active=True,
    )

    customer.current_debt = float(customer.current_debt) + float(v['loan_amount'])
    customer.save(update_fields=["current_debt"])

    return Response({
        'loan_id': loan.loan_id,
        'customer_id': customer.customer_id,
        'loan_approved': True,
        'message': 'Loan approved',
        'monthly_installment': round(emi, 2)
    })

@api_view(['GET'])
def view_loan(request, loan_id: int):
    loan = get_object_or_404(Loan, pk=loan_id)
    data = LoanDetailSerializer(loan).data
    return Response(data)

@api_view(['GET'])
def view_loans_by_customer(request, customer_id: int):
    loans = Loan.objects.filter(customer_id=customer_id, is_active=True)
    items = []
    for l in loans:
        remaining = max(0, int(l.tenure) - int(l.emis_paid_on_time))
        items.append({
            'loan_id': l.loan_id,
            'loan_amount': l.loan_amount,
            'interest_rate': l.interest_rate,
            'monthly_installment': round(l.monthly_installment, 2),
            'repayments_left': remaining,
        })
    return Response(LoanListItemSerializer(items, many=True).data)
