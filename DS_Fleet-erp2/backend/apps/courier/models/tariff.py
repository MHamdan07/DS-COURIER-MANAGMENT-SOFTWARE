from decimal import Decimal
from django.db import models
from core.models import SoftDeleteModel
from apps.platform.models import Company
from apps.masterdata.models import City


class CourierTariff(SoftDeleteModel):
    company = models.ForeignKey(Company, on_delete=models.RESTRICT, related_name="courier_tariffs")
    name = models.CharField(max_length=150)
    origin_city = models.ForeignKey(
        City,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        related_name="origin_tariffs",
        help_text="Leave empty if valid for all origin cities",
    )
    destination_city = models.ForeignKey(
        City,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        related_name="destination_tariffs",
        help_text="Leave empty if valid for all destination cities",
    )
    is_same_city = models.BooleanField(default=False)
    
    # Weight tiers
    base_weight_kg = models.DecimalField(max_digits=6, decimal_places=3, default=Decimal("0.500"))
    base_rate = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("150.00"))
    additional_rate_per_kg = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("80.00"))
    
    # Cash On Delivery (COD) charges
    cod_fee_percentage = models.DecimalField(
        max_digits=5, decimal_places=2, default=Decimal("2.00"), help_text="Percentage fee on COD value"
    )
    min_cod_fee = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal("50.00"))
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "courier_tariffs"
        ordering = ["-is_same_city", "name"]

    def __str__(self):
        return f"{self.name} (Base: PKR {self.base_rate})"

    def calculate_charges(self, chargeable_weight_kg: Decimal, cod_amount: Decimal = Decimal("0.00")) -> dict:
        """Calculates freight charges and COD fees based on weight and cash amount."""
        chargeable_weight_kg = max(Decimal("0.100"), chargeable_weight_kg)
        
        # Base delivery fee
        fee = self.base_rate
        if chargeable_weight_kg > self.base_weight_kg:
            extra_weight = chargeable_weight_kg - self.base_weight_kg
            # Round up extra weight to nearest 0.5kg or 1kg increments
            import math
            extra_units = Decimal(str(math.ceil(float(extra_weight))))
            fee += extra_units * self.additional_rate_per_kg

        # COD Handling fee
        cod_fee = Decimal("0.00")
        if cod_amount > Decimal("0.00"):
            percent_fee = (cod_amount * self.cod_fee_percentage) / Decimal("100.0")
            cod_fee = max(self.min_cod_fee, percent_fee)

        return {
            "delivery_fee": round(fee, 2),
            "cod_fee": round(cod_fee, 2),
            "total_charges": round(fee + cod_fee, 2),
        }
