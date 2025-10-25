from django.contrib import admin
from .models import Customer, Loan

@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ("customer_id","first_name","last_name","phone_number","monthly_salary","approved_limit","current_debt")
    search_fields = ("first_name","last_name","phone_number")

@admin.register(Loan)
class LoanAdmin(admin.ModelAdmin):
    list_display = ("loan_id","customer","loan_amount","tenure","interest_rate","monthly_installment","emis_paid_on_time","is_active")
    search_fields = ("loan_id",)
    list_filter = ("is_active",)
