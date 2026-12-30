from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import CheckConstraint, F, Index, Q
from django.utils import timezone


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
    description = models.TextField(blank=True)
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


class Bill(models.Model):
    """Represents a customer bill with server-calculated totals."""

    STATUS_PENDING = 'pending'
    STATUS_PARTIAL = 'partial'
    STATUS_PAID = 'paid'
    STATUS_CHOICES = [
        (STATUS_PENDING, 'Pending'),
        (STATUS_PARTIAL, 'Partially Paid'),
        (STATUS_PAID, 'Paid'),
    ]

    bill_number = models.CharField(max_length=32, unique=True, db_index=True)
    customer = models.ForeignKey(
        Customer,
        on_delete=models.PROTECT,
        related_name='bills',
    )
    bill_date = models.DateField(default=timezone.localdate, db_index=True)
    age = models.PositiveIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(0)],
    )
    weight = models.DecimalField(
        max_digits=6,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal('0.00'))],
        verbose_name='Weight (kg)',
    )
    diagnosis = models.TextField(blank=True)
    total_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0.00'))],
    )
    paid_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0.00'))],
    )
    status = models.CharField(
        max_length=16,
        choices=STATUS_CHOICES,
        default=STATUS_PENDING,
        db_index=True,
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-created_at', '-id']
        indexes = [
            Index(fields=['status', '-created_at'], name='bill_status_date_idx'),
        ]
        constraints = [
            CheckConstraint(condition=Q(total_amount__gte=0), name='bill_total_gte_0'),
            CheckConstraint(condition=Q(paid_amount__gte=0), name='bill_paid_gte_0'),
        ]

    @property
    def balance_due(self):
        return max(Decimal('0.00'), self.total_amount - self.paid_amount)

    def __str__(self):
        return f'{self.bill_number} - {self.customer.name}'


class BillItem(models.Model):
    """Line item on a bill storing historical product price snapshots."""

    bill = models.ForeignKey(
        Bill,
        on_delete=models.CASCADE,
        related_name='items',
    )
    product = models.ForeignKey(
        Product,
        on_delete=models.PROTECT,
        related_name='bill_items',
    )
    product_name = models.CharField(max_length=200)
    unit_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.00'))],
    )
    purchase_rate = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.00'))],
    )
    quantity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    line_total = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.00'))],
    )

    class Meta:
        constraints = [
            CheckConstraint(condition=Q(quantity__gte=1), name='bill_item_qty_gte_1'),
            CheckConstraint(condition=Q(unit_price__gte=0), name='bill_item_price_gte_0'),
            CheckConstraint(condition=Q(line_total__gte=0), name='bill_item_total_gte_0'),
        ]

    @property
    def line_profit(self):
        return (self.unit_price - self.purchase_rate) * self.quantity

    def __str__(self):
        return f'{self.product_name} x {self.quantity}'


class Payment(models.Model):
    """Records a payment against a customer bill."""

    STATUS_PENDING = 'pending'
    STATUS_PARTIAL = 'partial'
    STATUS_PAID = 'paid'
    STATUS_CHOICES = [
        (STATUS_PENDING, 'Pending'),
        (STATUS_PARTIAL, 'Partially Paid'),
        (STATUS_PAID, 'Paid'),
    ]

    customer = models.ForeignKey(
        Customer,
        on_delete=models.PROTECT,
        related_name='payments',
    )
    bill = models.ForeignKey(
        Bill,
        on_delete=models.PROTECT,
        related_name='payments',
    )
    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.01'))],
    )
    status = models.CharField(
        max_length=16,
        choices=STATUS_CHOICES,
        default=STATUS_PAID,
        db_index=True,
    )
    reference = models.CharField(max_length=64, unique=True, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-created_at', '-id']
        constraints = [
            CheckConstraint(condition=Q(amount__gt=0), name='payment_amount_gt_0'),
        ]

    def __str__(self):
        return f'Payment ₹{self.amount} - {self.customer.name}'


class FieldSalesPerson(models.Model):
    """Represents a field sales person."""

    name = models.CharField(max_length=200, db_index=True)
    number = models.CharField(max_length=20, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name', 'id']

    def __str__(self):
        return f'{self.name} ({self.number})'


class FieldSale(models.Model):
    """Represents a field sale dispatch associated with a sales person."""

    sales_person = models.ForeignKey(
        FieldSalesPerson,
        on_delete=models.PROTECT,
        related_name='field_sales',
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-created_at', '-id']

    def __str__(self):
        return f'Field Sale #{self.pk} - {self.sales_person.name}'


class FieldSaleItem(models.Model):
    """Product line tracking stock out and stock in/returns for a field sale."""

    field_sale = models.ForeignKey(
        FieldSale,
        on_delete=models.CASCADE,
        related_name='items',
    )
    product = models.ForeignKey(
        Product,
        on_delete=models.PROTECT,
        related_name='field_sale_items',
    )
    stock_out = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    stock_in = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [
            CheckConstraint(condition=Q(stock_out__gte=1), name='field_sale_out_gte_1'),
            CheckConstraint(condition=Q(stock_in__gte=0), name='field_sale_in_gte_0'),
            CheckConstraint(condition=Q(stock_in__lte=F('stock_out')), name='field_sale_in_lte_out'),
        ]

    @property
    def sold_quantity(self):
        return self.stock_out - self.stock_in

    def __str__(self):
        return f'{self.product.name} (out: {self.stock_out}, in: {self.stock_in})'


class Shop(models.Model):
    """Represents another shop that receives stock supplies."""

    name = models.CharField(max_length=200, unique=True, db_index=True)
    details = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name', 'id']

    def __str__(self):
        return self.name


class StockSupply(models.Model):
    """Tracks stock supply to another shop. Deducts stock only when given > 0."""

    STATUS_ACTIVE = 'active'
    STATUS_COMPLETED = 'completed'
    STATUS_CHOICES = [
        (STATUS_ACTIVE, 'Active'),
        (STATUS_COMPLETED, 'Completed'),
    ]

    shop = models.ForeignKey(
        Shop,
        on_delete=models.PROTECT,
        related_name='stock_supplies',
        null=True,
        blank=True,
    )
    shop_name = models.CharField(max_length=200, db_index=True)
    shop_details = models.TextField(blank=True)
    product = models.ForeignKey(
        Product,
        on_delete=models.PROTECT,
        related_name='stock_supplies',
    )
    stock_required = models.PositiveIntegerField(default=0)
    stock_given = models.PositiveIntegerField(default=0)
    status = models.CharField(
        max_length=16,
        choices=STATUS_CHOICES,
        default=STATUS_ACTIVE,
        db_index=True,
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-created_at', '-id']
        indexes = [
            Index(fields=['shop_name', '-created_at'], name='supply_shop_date_idx'),
        ]
        constraints = [
            CheckConstraint(condition=Q(stock_required__gte=0), name='supply_required_gte_0'),
            CheckConstraint(condition=Q(stock_given__gte=0), name='supply_given_gte_0'),
        ]

    @property
    def remaining_quantity(self):
        return max(0, self.stock_required - self.stock_given)

    def __str__(self):
        return f'{self.shop_name} - {self.product.name} (given: {self.stock_given})'


class StockMovement(models.Model):
    """Internal audit log for every stock change."""

    TYPE_BILL_OUT = 'bill_out'
    TYPE_FIELD_OUT = 'field_out'
    TYPE_FIELD_RETURN = 'field_return'
    TYPE_SUPPLY_OUT = 'supply_out'
    TYPE_ADJUSTMENT = 'adjustment'
    TYPE_CHOICES = [
        (TYPE_BILL_OUT, 'Bill Sale'),
        (TYPE_FIELD_OUT, 'Field Sale Stock Out'),
        (TYPE_FIELD_RETURN, 'Field Sale Return'),
        (TYPE_SUPPLY_OUT, 'Stock Supply Out'),
        (TYPE_ADJUSTMENT, 'Stock Adjustment'),
    ]

    product = models.ForeignKey(
        Product,
        on_delete=models.PROTECT,
        related_name='stock_movements',
    )
    movement_type = models.CharField(max_length=20, choices=TYPE_CHOICES, db_index=True)
    quantity = models.IntegerField()
    reference = models.CharField(max_length=100, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-created_at', '-id']
        indexes = [
            Index(fields=['product', '-created_at'], name='movement_prod_date_idx'),
        ]

    def __str__(self):
        return f'{self.get_movement_type_display()} ({self.quantity}) - {self.product.name}'
