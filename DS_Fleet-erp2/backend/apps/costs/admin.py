from django.contrib import admin
from apps.costs.models import (
    CostAllocation,
    DriverAdvance,
    Expense,
    ExpenseCategory,
    ExpensePolicy,
    FuelSensorReading,
    FuelTransaction,
    Incentive,
)

admin.site.register(FuelTransaction)
admin.site.register(FuelSensorReading)
admin.site.register(ExpenseCategory)
admin.site.register(ExpensePolicy)
admin.site.register(DriverAdvance)
admin.site.register(Expense)
admin.site.register(Incentive)
admin.site.register(CostAllocation)
