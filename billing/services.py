from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import F

from .models import (
    Bill,
    BillItem,
    CustomerVisit,
    FieldSale,
    FieldSaleItem,
    Payment,
    Product,
    StockMovement,
    StockSupply,
)


def _deduct_stock(product, quantity, movement_type, reference):
    """Conditionally deduct stock using F() expression to prevent negative stock."""
    if quantity <= 0:
        raise ValidationError('Quantity must be greater than zero.')

    updated = Product.objects.filter(
        pk=product.pk,
        stock_count__gte=quantity,
    ).update(stock_count=F('stock_count') - quantity)

    if not updated:
        raise ValidationError(
            f'Insufficient stock for "{product.name}". Available: {product.stock_count}, requested: {quantity}.'
        )

    StockMovement.objects.create(
        product=product,
        movement_type=movement_type,
        quantity=-quantity,
        reference=reference,
    )


def _add_stock(product, quantity, movement_type, reference):
    """Atomically increment product stock and log a StockMovement record."""
    if quantity <= 0:
        raise ValidationError('Quantity must be greater than zero.')

    Product.objects.filter(pk=product.pk).update(stock_count=F('stock_count') + quantity)
    StockMovement.objects.create(
        product=product,
        movement_type=movement_type,
        quantity=quantity,
        reference=reference,
    )


def generate_bill_number():
    """Generate the next sequential numeric bill number with min 2 digits (01, 02, ... 99, 100)."""
    max_seq = 0
    for num in Bill.objects.values_list('bill_number', flat=True):
        if num.isdigit():
            max_seq = max(max_seq, int(num))
    return f'{max_seq + 1:02d}'


def create_bill(*, customer, diagnosis, items, bill_number=None, bill_date=None, age=None, weight=None):
    """
    Create a Bill, BillItems, optional CustomerVisit, deduct stock, and record
    StockMovements atomically. Rolls back completely on any validation failure.

    items: list of dicts {'product': Product, 'quantity': int}
    """
    if not items:
        raise ValidationError('At least one product line is required.')

    bill_num = (bill_number or generate_bill_number()).strip()

    with transaction.atomic():
        if Bill.objects.filter(bill_number=bill_num).exists():
            raise ValidationError(f'Bill number "{bill_num}" already exists.')

        create_kwargs = {
            'bill_number': bill_num,
            'customer': customer,
            'diagnosis': (diagnosis or '').strip(),
            'age': age,
            'weight': weight,
            'total_amount': Decimal('0.00'),
            'paid_amount': Decimal('0.00'),
            'status': Bill.STATUS_PENDING,
        }
        if bill_date is not None:
            create_kwargs['bill_date'] = bill_date

        bill = Bill.objects.create(**create_kwargs)

        total = Decimal('0.00')
        for entry in items:
            product = Product.objects.get(pk=entry['product'].pk)
            qty = int(entry['quantity'])
            if qty <= 0:
                raise ValidationError(f'Quantity for "{product.name}" must be at least 1.')

            # Server-side price snapshot (uses MRP) and line total
            unit_price = product.mrp
            line_total = unit_price * qty

            _deduct_stock(
                product=product,
                quantity=qty,
                movement_type=StockMovement.TYPE_BILL_OUT,
                reference=bill.bill_number,
            )

            BillItem.objects.create(
                bill=bill,
                product=product,
                product_name=product.name,
                unit_price=unit_price,
                purchase_rate=product.purchase_rate,
                quantity=qty,
                line_total=line_total,
            )
            total += line_total

        bill.total_amount = total
        bill.save(update_fields=['total_amount'])

        CustomerVisit.objects.create(
            customer=customer,
            diagnosis=bill.diagnosis or f'Bill {bill.bill_number}',
        )

        return bill


def record_payment(*, bill, amount, reference=None, selected_status=None):
    """
    Record a bill-wise Payment and update Bill paid_amount and status atomically.
    - Customer is always derived from the Bill.
    - Status is always calculated server-side from paid_amount vs total_amount.
    - If selected_status is provided, validates it does not contradict the actual bill balance.
    - Uses conditional UPDATE to prevent concurrent overpayment on SQLite.
    - Prevents duplicate payment references.
    """
    amount = Decimal(amount)
    if amount <= Decimal('0.00'):
        raise ValidationError('Payment amount must be greater than zero.')

    ref = (reference or '').strip() or None

    try:
        with transaction.atomic():
            # Conditionally increment paid_amount only if it will not exceed total_amount
            updated = Bill.objects.filter(
                pk=bill.pk,
                paid_amount__lte=F('total_amount') - amount,
            ).update(paid_amount=F('paid_amount') + amount)

            if not updated:
                fresh_bill = Bill.objects.get(pk=bill.pk)
                raise ValidationError(
                    f'Payment exceeds balance due (₹{fresh_bill.balance_due}).'
                )

            fresh_bill = Bill.objects.select_related('customer').get(pk=bill.pk)
            if fresh_bill.paid_amount >= fresh_bill.total_amount:
                derived_status = Bill.STATUS_PAID
            elif fresh_bill.paid_amount > Decimal('0.00'):
                derived_status = Bill.STATUS_PARTIAL
            else:
                derived_status = Bill.STATUS_PENDING

            if selected_status and selected_status != derived_status:
                raise ValidationError(
                    f'Selected status does not match the bill balance. Expected "{fresh_bill.get_status_display() if False else dict(Bill.STATUS_CHOICES)[derived_status]}".'
                )

            fresh_bill.status = derived_status
            fresh_bill.save(update_fields=['status'])

            return Payment.objects.create(
                customer=fresh_bill.customer,
                bill=fresh_bill,
                amount=amount,
                status=derived_status,
                reference=ref,
            )
    except IntegrityError as exc:
        raise ValidationError('Duplicate payment reference.') from exc


def create_field_sale(*, sales_person, items):
    """
    Create a FieldSale dispatch and atomically deduct Stock Out quantities.
    items: list of dicts {'product': Product, 'stock_out': int}
    """
    if not items:
        raise ValidationError('At least one product line is required.')

    with transaction.atomic():
        sale = FieldSale.objects.create(sales_person=sales_person)
        for entry in items:
            product = Product.objects.get(pk=entry['product'].pk)
            qty_out = int(entry['stock_out'])
            _deduct_stock(
                product=product,
                quantity=qty_out,
                movement_type=StockMovement.TYPE_FIELD_OUT,
                reference=f'FS-{sale.pk}',
            )
            FieldSaleItem.objects.create(
                field_sale=sale,
                product=product,
                stock_out=qty_out,
                stock_in=0,
            )
        return sale


def record_field_sale_return(*, field_sale_item, return_qty):
    """Atomically record Stock In / Returns for a FieldSaleItem."""
    qty = int(return_qty)
    if qty <= 0:
        raise ValidationError('Return quantity must be greater than zero.')

    with transaction.atomic():
        updated = FieldSaleItem.objects.filter(
            pk=field_sale_item.pk,
            stock_in__lte=F('stock_out') - qty,
        ).update(stock_in=F('stock_in') + qty)

        if not updated:
            raise ValidationError('Return quantity exceeds remaining stock out.')

        _add_stock(
            product=field_sale_item.product,
            quantity=qty,
            movement_type=StockMovement.TYPE_FIELD_RETURN,
            reference=f'FS-{field_sale_item.field_sale_id}-RET',
        )


def create_stock_supply(*, shop_name, shop_details, product, stock_required, stock_given):
    """
    Create a StockSupply record.
    Deducts product stock ONLY when stock_given > 0.
    """
    required = int(stock_required)
    given = int(stock_given)
    if required < 0 or given < 0:
        raise ValidationError('Stock quantities cannot be negative.')

    with transaction.atomic():
        supply = StockSupply.objects.create(
            shop_name=shop_name.strip(),
            shop_details=(shop_details or '').strip(),
            product=product,
            stock_required=required,
            stock_given=given,
        )
        if given > 0:
            _deduct_stock(
                product=product,
                quantity=given,
                movement_type=StockMovement.TYPE_SUPPLY_OUT,
                reference=f'SUP-{supply.pk}',
            )
        return supply


def adjust_stock(*, product, actual_stock, reason):
    """
    Atomically adjust Product.stock_count to actual_stock and record a StockMovement audit entry.
    Difference is calculated server-side. Negative stock is rejected.
    """
    actual = int(actual_stock)
    reason_text = (reason or '').strip()
    if actual < 0:
        raise ValidationError('Actual stock quantity cannot be negative.')
    if not reason_text:
        raise ValidationError('Adjustment reason is required.')

    with transaction.atomic():
        fresh = Product.objects.get(pk=product.pk)
        diff = actual - fresh.stock_count
        if diff == 0:
            raise ValidationError('Actual stock matches current stock; no adjustment needed.')

        Product.objects.filter(pk=fresh.pk).update(stock_count=actual)
        return StockMovement.objects.create(
            product=fresh,
            movement_type=StockMovement.TYPE_ADJUSTMENT,
            quantity=diff,
            reference=reason_text[:100],
        )
