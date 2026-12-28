from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import CheckConstraint, Q


class Product(models.Model):
    """Represents a product available in the shop inventory."""

    name = models.CharField(max_length=200, db_index=True)
    description = models.TextField(blank=True)
    mrp = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.00'))],
        verbose_name='MRP',
    )
    purchase_rate = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.00'))],
    )
    dealer_rate = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.00'))],
    )
    stock_count = models.IntegerField(
        default=0,
        validators=[MinValueValidator(0)],
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name', 'id']
        constraints = [
            CheckConstraint(
                condition=Q(mrp__gte=0),
                name='product_mrp_gte_0',
            ),
            CheckConstraint(
                condition=Q(purchase_rate__gte=0),
                name='product_purchase_rate_gte_0',
            ),
            CheckConstraint(
                condition=Q(dealer_rate__gte=0),
                name='product_dealer_rate_gte_0',
            ),
            CheckConstraint(
                condition=Q(stock_count__gte=0),
                name='product_stock_count_gte_0',
            ),
        ]

    def __str__(self):
        return self.name


class Customer(models.Model):
    """Represents a customer of the shop."""

    name = models.CharField(max_length=200, db_index=True)
    number = models.CharField(max_length=20, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name', 'id']

    def __str__(self):
        return f'{self.name} ({self.number})'


class CustomerVisit(models.Model):
    """Records a customer visit and its diagnosis while preserving history."""

    customer = models.ForeignKey(
        Customer,
        on_delete=models.PROTECT,
        related_name='visits',
    )
    diagnosis = models.TextField()
    visit_date = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-visit_date', '-id']

    def __str__(self):
        return f'Visit for {self.customer.name} on {self.visit_date:%Y-%m-%d}'
