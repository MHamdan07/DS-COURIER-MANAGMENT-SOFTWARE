from django.db import migrations


def rename_expense_category_codes(apps, schema_editor):
    ExpenseCategory = apps.get_model("costs", "ExpenseCategory")
    code_map = {
        "TOLL": ("tolls", "Tolls & Weighbridge Charges"),
        "MEAL": ("meals", "Driver Meals"),
        "LOAD": ("loading", "Loading & Labor Charges"),
        "UNLD": ("unloading", "Unloading Charges"),
        "WASH": ("washing", "Vehicle Washing & Cleaning"),
        "TYRE": ("tyres", "Emergency Tyre Repair & Punctures"),
        "REPR": ("repairs", "Minor En-route Vehicle Repairs"),
        "MISC": ("miscellaneous", "Miscellaneous Trip Expenses"),
    }
    for old_code, (new_code, new_name) in code_map.items():
        ExpenseCategory.objects.filter(code=old_code).update(code=new_code, name=new_name)


def reverse_rename_expense_category_codes(apps, schema_editor):
    ExpenseCategory = apps.get_model("costs", "ExpenseCategory")
    reverse_map = {
        "tolls": ("TOLL", "Tolls & Weighbridge Charges"),
        "meals": ("MEAL", "Driver Meals & Daily Allowance"),
        "loading": ("LOAD", "Loading & Labor Charges"),
        "unloading": ("UNLD", "Unloading Charges"),
        "washing": ("WASH", "Vehicle Washing & Cleaning"),
        "tyres": ("TYRE", "Emergency Tyre Repair & Punctures"),
        "repairs": ("REPR", "Minor En-route Vehicle Repairs"),
        "miscellaneous": ("MISC", "Miscellaneous Trip Expenses"),
    }
    for new_code, (old_code, old_name) in reverse_map.items():
        ExpenseCategory.objects.filter(code=new_code).update(code=old_code, name=old_name)


class Migration(migrations.Migration):

    dependencies = [
        ("costs", "0003_seed_data"),
    ]

    operations = [
        migrations.RunPython(rename_expense_category_codes, reverse_code=reverse_rename_expense_category_codes),
    ]
