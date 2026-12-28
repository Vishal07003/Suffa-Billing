from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import CheckConstraint, Index, Q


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


class PasswordResetOTP(models.Model):
    """Stores hashed single-use 6-digit OTPs bound to a recovery session."""

    MAX_ATTEMPTS = 5
    EXPIRY_MINUTES = 10
    RESEND_COOLDOWN_SECONDS = 60

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='password_reset_otps',
    )
    otp_hash = models.CharField(max_length=128)
    session_key = models.CharField(max_length=64, db_index=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    is_used = models.BooleanField(default=False)
    is_verified = models.BooleanField(default=False)
    is_invalidated = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(db_index=True)

    class Meta:
        ordering = ['-created_at', '-id']
        indexes = [
            Index(
                fields=['session_key', 'is_used', 'is_invalidated'],
                name='otp_session_active_idx',
            ),
        ]
        constraints = [
            CheckConstraint(
                condition=Q(attempts__lte=5),
                name='password_reset_otp_attempts_lte_5',
            ),
        ]

    def __str__(self):
        return f'OTP for user {self.user_id} (expires {self.expires_at:%Y-%m-%d %H:%M})'
