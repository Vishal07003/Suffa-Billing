from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.test import TestCase
from django.urls import reverse

from .forms import CustomerForm, CustomerVisitForm, ProductForm
from .models import Customer, CustomerVisit, Product

User = get_user_model()


class ProductModelTests(TestCase):
    def test_create_product_and_str(self):
        product = Product.objects.create(
            name='Sample Rice 5kg',
            description='Premium quality rice',
            mrp=Decimal('450.00'),
            purchase_rate=Decimal('380.00'),
            dealer_rate=Decimal('410.00'),
            stock_count=25,
        )
        self.assertEqual(str(product), 'Sample Rice 5kg')
        self.assertEqual(product.mrp, Decimal('450.00'))

    def test_negative_mrp_raises_integrity_error(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Product.objects.create(
                    name='Invalid MRP',
                    mrp=Decimal('-1.00'),
                    purchase_rate=Decimal('10.00'),
                    dealer_rate=Decimal('12.00'),
                    stock_count=5,
                )

    def test_negative_purchase_rate_raises_integrity_error(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Product.objects.create(
                    name='Invalid Purchase',
                    mrp=Decimal('15.00'),
                    purchase_rate=Decimal('-5.00'),
                    dealer_rate=Decimal('12.00'),
                    stock_count=5,
                )

    def test_negative_dealer_rate_raises_integrity_error(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Product.objects.create(
                    name='Invalid Dealer',
                    mrp=Decimal('15.00'),
                    purchase_rate=Decimal('10.00'),
                    dealer_rate=Decimal('-2.00'),
                    stock_count=5,
                )

    def test_negative_stock_count_raises_integrity_error(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Product.objects.create(
                    name='Invalid Stock',
                    mrp=Decimal('15.00'),
                    purchase_rate=Decimal('10.00'),
                    dealer_rate=Decimal('12.00'),
                    stock_count=-1,
                )


class ProductFormTests(TestCase):
    def test_valid_form(self):
        form = ProductForm(data={
            'name': '  Sugar 1kg  ',
            'description': 'White sugar',
            'mrp': '50.00',
            'purchase_rate': '40.00',
            'dealer_rate': '45.00',
            'stock_count': '100',
        })
        self.assertTrue(form.is_valid())
        self.assertEqual(form.cleaned_data['name'], 'Sugar 1kg')

    def test_blank_name_is_invalid(self):
        form = ProductForm(data={
            'name': '   ',
            'description': '',
            'mrp': '50.00',
            'purchase_rate': '40.00',
            'dealer_rate': '45.00',
            'stock_count': '10',
        })
        self.assertFalse(form.is_valid())
        self.assertIn('name', form.errors)

    def test_negative_values_are_invalid(self):
        form = ProductForm(data={
            'name': 'Test Item',
            'description': '',
            'mrp': '-10.00',
            'purchase_rate': '-5.00',
            'dealer_rate': '-1.00',
            'stock_count': '-3',
        })
        self.assertFalse(form.is_valid())
        self.assertIn('mrp', form.errors)
        self.assertIn('purchase_rate', form.errors)
        self.assertIn('dealer_rate', form.errors)
        self.assertIn('stock_count', form.errors)


class ProductCRUDViewTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='owner', password='StrongPassword123!')
        self.client.force_login(self.user)
        self.product = Product.objects.create(
            name='Cooking Oil 1L',
            description='Refined oil',
            mrp=Decimal('160.00'),
            purchase_rate=Decimal('135.00'),
            dealer_rate=Decimal('145.00'),
            stock_count=40,
        )

    def test_product_list_view(self):
        response = self.client.get(reverse('products'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Cooking Oil 1L')

    def test_product_add_view(self):
        response = self.client.get(reverse('product_add'))
        self.assertEqual(response.status_code, 200)

        post_response = self.client.post(reverse('product_add'), {
            'name': 'Wheat Flour 2kg',
            'description': 'Whole wheat',
            'mrp': '95.00',
            'purchase_rate': '78.00',
            'dealer_rate': '85.00',
            'stock_count': '20',
        })
        self.assertRedirects(post_response, reverse('products'))
        self.assertTrue(Product.objects.filter(name='Wheat Flour 2kg').exists())

    def test_product_edit_view(self):
        url = reverse('product_edit', args=[self.product.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)

        post_response = self.client.post(url, {
            'name': 'Cooking Oil 1L Updated',
            'description': 'Refined sunflower oil',
            'mrp': '165.00',
            'purchase_rate': '138.00',
            'dealer_rate': '148.00',
            'stock_count': '35',
        })
        self.assertRedirects(post_response, reverse('products'))
        self.product.refresh_from_db()
        self.assertEqual(self.product.name, 'Cooking Oil 1L Updated')
        self.assertEqual(self.product.stock_count, 35)

    def test_product_delete_view(self):
        url = reverse('product_delete', args=[self.product.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Cooking Oil 1L')

        post_response = self.client.post(url)
        self.assertRedirects(post_response, reverse('products'))
        self.assertFalse(Product.objects.filter(pk=self.product.pk).exists())

    def test_edit_nonexistent_product_returns_404(self):
        response = self.client.get(reverse('product_edit', args=[9999]))
        self.assertEqual(response.status_code, 404)


class CustomerModelTests(TestCase):
    def test_create_customer_and_str(self):
        customer = Customer.objects.create(name='Ameen', number='9876543210')
        self.assertEqual(str(customer), 'Ameen (9876543210)')

    def test_customer_with_visits_cannot_be_deleted_at_db_level(self):
        customer = Customer.objects.create(name='Salman', number='9123456780')
        CustomerVisit.objects.create(customer=customer, diagnosis='Initial checkup')
        with self.assertRaises(ProtectedError):
            customer.delete()


class CustomerFormTests(TestCase):
    def test_valid_customer_form_strips_whitespace(self):
        form = CustomerForm(data={'name': '  Zaid  ', 'number': '  9000011111  '})
        self.assertTrue(form.is_valid())
        self.assertEqual(form.cleaned_data['name'], 'Zaid')
        self.assertEqual(form.cleaned_data['number'], '9000011111')

    def test_blank_customer_fields_invalid(self):
        form = CustomerForm(data={'name': '   ', 'number': '   '})
        self.assertFalse(form.is_valid())
        self.assertIn('name', form.errors)
        self.assertIn('number', form.errors)

    def test_blank_visit_diagnosis_invalid(self):
        form = CustomerVisitForm(data={'diagnosis': '   '})
        self.assertFalse(form.is_valid())
        self.assertIn('diagnosis', form.errors)


class CustomerCRUDAndVisitViewTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='owner', password='StrongPassword123!')
        self.client.force_login(self.user)
        self.customer = Customer.objects.create(name='Yusuf', number='9998887776')

    def test_customer_list_view(self):
        response = self.client.get(reverse('customers'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Yusuf')

    def test_customer_add_and_detail_view(self):
        response = self.client.post(reverse('customer_add'), {
            'name': 'Bilal',
            'number': '8887776665',
        })
        new_customer = Customer.objects.get(name='Bilal')
        self.assertRedirects(response, reverse('customer_detail', args=[new_customer.pk]))

    def test_customer_edit_view(self):
        url = reverse('customer_edit', args=[self.customer.pk])
        response = self.client.post(url, {
            'name': 'Yusuf Updated',
            'number': '9998880000',
        })
        self.assertRedirects(response, reverse('customer_detail', args=[self.customer.pk]))
        self.customer.refresh_from_db()
        self.assertEqual(self.customer.name, 'Yusuf Updated')
        self.assertEqual(self.customer.number, '9998880000')

    def test_add_multiple_visits_preserves_history(self):
        url = reverse('customer_visit_add', args=[self.customer.pk])
        self.client.post(url, {'diagnosis': 'First diagnosis'})
        self.client.post(url, {'diagnosis': 'Follow-up diagnosis'})

        self.assertEqual(self.customer.visits.count(), 2)
        detail = self.client.get(reverse('customer_detail', args=[self.customer.pk]))
        self.assertContains(detail, 'First diagnosis')
        self.assertContains(detail, 'Follow-up diagnosis')

    def test_delete_customer_without_visits_succeeds(self):
        url = reverse('customer_delete', args=[self.customer.pk])
        response = self.client.post(url)
        self.assertRedirects(response, reverse('customers'))
        self.assertFalse(Customer.objects.filter(pk=self.customer.pk).exists())

    def test_delete_customer_with_visits_is_blocked(self):
        CustomerVisit.objects.create(customer=self.customer, diagnosis='Fever')
        url = reverse('customer_delete', args=[self.customer.pk])

        # GET shows warning
        get_response = self.client.get(url)
        self.assertContains(get_response, 'cannot be deleted')

        # POST is blocked by ProtectedError and preserves record
        post_response = self.client.post(url)
        self.assertRedirects(post_response, reverse('customer_detail', args=[self.customer.pk]))
        self.assertTrue(Customer.objects.filter(pk=self.customer.pk).exists())
        self.assertEqual(self.customer.visits.count(), 1)
