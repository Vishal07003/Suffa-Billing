from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from .models import Bill, Customer, FieldSalesPerson, Payment, Product, StockMovement
from .services import (
    create_bill,
    create_field_sale,
    create_stock_supply,
    record_field_sale_return,
    record_payment,
)

User = get_user_model()


class BillingAndIntegrityTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='owner', password='StrongPassword123!')
        self.client.force_login(self.user)
        self.customer = Customer.objects.create(name='Rahman Traders', number='9876543210')
        self.product = Product.objects.create(
            name='LED Bulb 9W',
            description='Warm white',
            mrp=Decimal('120.00'),
            purchase_rate=Decimal('85.00'),
            dealer_rate=Decimal('98.00'),
            stock_count=10,
        )

    def test_create_bill_calculates_totals_and_deducts_stock(self):
        bill = create_bill(
            customer=self.customer,
            diagnosis='Routine replacement',
            items=[{'product': self.product, 'quantity': 3}],
            bill_number='INV-TEST-1',
        )
        self.assertEqual(bill.total_amount, Decimal('360.00'))
        self.assertEqual(bill.status, Bill.STATUS_PENDING)
        self.assertEqual(bill.items.first().line_profit, Decimal('105.00'))
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_count, 7)
        self.assertEqual(self.customer.visits.count(), 1)
        self.assertEqual(StockMovement.objects.filter(movement_type=StockMovement.TYPE_BILL_OUT).count(), 1)

    def test_create_bill_rolls_back_on_insufficient_stock(self):
        with self.assertRaises(ValidationError):
            create_bill(
                customer=self.customer,
                diagnosis='Too much',
                items=[{'product': self.product, 'quantity': 99}],
                bill_number='INV-FAIL-1',
            )
        self.assertFalse(Bill.objects.filter(bill_number='INV-FAIL-1').exists())
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_count, 10)

    def test_duplicate_bill_number_rejected(self):
        create_bill(
            customer=self.customer,
            diagnosis='',
            items=[{'product': self.product, 'quantity': 1}],
            bill_number='INV-DUP',
        )
        with self.assertRaises(ValidationError):
            create_bill(
                customer=self.customer,
                diagnosis='',
                items=[{'product': self.product, 'quantity': 1}],
                bill_number='INV-DUP',
            )

    def test_payment_partial_paid_overpayment_and_duplicate_ref(self):
        bill = create_bill(
            customer=self.customer,
            diagnosis='',
            items=[{'product': self.product, 'quantity': 2}],
            bill_number='INV-PAY',
        )
        # Zero and negative rejected
        with self.assertRaises(ValidationError):
            record_payment(bill=bill, amount=Decimal('0.00'))
        with self.assertRaises(ValidationError):
            record_payment(bill=bill, amount=Decimal('-10.00'))

        # First partial payment
        record_payment(bill=bill, amount=Decimal('100.00'), reference='REF-1')
        bill.refresh_from_db()
        self.assertEqual(bill.paid_amount, Decimal('100.00'))
        self.assertEqual(bill.status, Bill.STATUS_PARTIAL)

        # Duplicate reference rejected and rolls back paid_amount
        with self.assertRaises(ValidationError):
            record_payment(bill=bill, amount=Decimal('50.00'), reference='REF-1')
        bill.refresh_from_db()
        self.assertEqual(bill.paid_amount, Decimal('100.00'))

        # Overpayment rejected
        with self.assertRaises(ValidationError):
            record_payment(bill=bill, amount=Decimal('200.00'), reference='REF-OVER')

        # Second partial payment
        record_payment(bill=bill, amount=Decimal('40.00'), reference='REF-2')
        bill.refresh_from_db()
        self.assertEqual(bill.status, Bill.STATUS_PARTIAL)
        self.assertEqual(bill.balance_due, Decimal('100.00'))

        # Final payment settles bill
        record_payment(bill=bill, amount=Decimal('100.00'), reference='REF-3')
        bill.refresh_from_db()
        self.assertEqual(bill.status, Bill.STATUS_PAID)
        self.assertEqual(bill.balance_due, Decimal('0.00'))
        self.assertEqual(bill.payments.count(), 3)

    def test_field_sale_stock_out_and_return(self):
        person = FieldSalesPerson.objects.create(name='Tariq', number='9000000001')
        sale = create_field_sale(sales_person=person, items=[{'product': self.product, 'stock_out': 4}])
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_count, 6)

        item = sale.items.first()
        record_field_sale_return(field_sale_item=item, return_qty=2)
        self.product.refresh_from_db()
        item.refresh_from_db()
        self.assertEqual(self.product.stock_count, 8)
        self.assertEqual(item.stock_in, 2)

    def test_stock_supply_deducts_only_when_given(self):
        create_stock_supply(
            shop_name='Al-Noor Shop',
            shop_details='Main road',
            product=self.product,
            stock_required=5,
            stock_given=0,
        )
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_count, 10)

        create_stock_supply(
            shop_name='Al-Noor Shop',
            shop_details='Main road',
            product=self.product,
            stock_required=5,
            stock_given=3,
        )
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_count, 7)

    def test_all_module_pages_render(self):
        for route in ['dashboard', 'products', 'customers', 'billing', 'bill_create', 'stock_details', 'stock_supply', 'field_sales', 'field_sale_create', 'payments']:
            response = self.client.get(reverse(route))
            self.assertEqual(response.status_code, 200, f'Route {route} failed')
