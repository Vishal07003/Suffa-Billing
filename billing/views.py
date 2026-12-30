from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import Count, F, Max, ProtectedError, Q, Sum
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.shortcuts import get_object_or_404, redirect, render

from .forms import (
    BillCreateForm,
    CustomerForm,
    CustomerVisitForm,
    FieldSalesPersonForm,
    PaymentForm,
    ProductForm,
    ShopForm,
    StockSupplyForm,
)
from .models import (
    Bill,
    BillItem,
    Customer,
    FieldSale,
    FieldSaleItem,
    FieldSalesPerson,
    Payment,
    Product,
    Shop,
    StockMovement,
    StockSupply,
)
from .services import (
    adjust_stock,
    create_bill,
    create_field_sale,
    create_stock_supply,
    generate_bill_number,
    record_field_sale_return,
    record_payment,
)

LOW_STOCK_THRESHOLD = 5
ALLOWED_PER_PAGE = (10, 20, 50)


def _paginate_queryset(request, queryset):
    """Paginate any queryset with safe page/per_page handling (10, 20, or 50)."""
    try:
        per_page = int(request.GET.get('per_page', 10))
    except (TypeError, ValueError):
        per_page = 10
    if per_page not in ALLOWED_PER_PAGE:
        per_page = 10

    paginator = Paginator(queryset, per_page)
    page_obj = paginator.get_page(request.GET.get('page'))
    return page_obj, per_page


@login_required
def dashboard(request):
    sales_total = Bill.objects.aggregate(total=Sum('total_amount'))['total'] or Decimal('0.00')
    paid_total = Bill.objects.aggregate(total=Sum('paid_amount'))['total'] or Decimal('0.00')
    pending_amount = max(Decimal('0.00'), sales_total - paid_total)

    profit_total = Decimal('0.00')
    for item in BillItem.objects.all():
        profit_total += item.line_profit

    low_stock_items = Product.objects.filter(stock_count__lte=LOW_STOCK_THRESHOLD).order_by('stock_count', 'name')
    recent_bills = Bill.objects.select_related('customer').all()[:5]
    recent_activities = StockMovement.objects.select_related('product').all()[:5]

    return render(request, 'dashboard/index.html', {
        'page_title': 'Dashboard',
        'active_nav': 'dashboard',
        'sales_total': sales_total,
        'profit_total': profit_total,
        'pending_amount': pending_amount,
        'low_stock_count': low_stock_items.count(),
        'low_stock_items': low_stock_items[:5],
        'recent_bills': recent_bills,
        'recent_activities': recent_activities,
        'bill_count': Bill.objects.count(),
        'bill_form': BillCreateForm(),
        'available_products': Product.objects.filter(stock_count__gt=0).order_by('name'),
        'next_bill_number': generate_bill_number(),
    })


@login_required
def products(request):
    query = request.GET.get('q', '').strip()
    stock_status = request.GET.get('stock_status', '').strip()
    sort = request.GET.get('sort', 'name').strip()
    product_list = Product.objects.all()
    if query:
        product_list = product_list.filter(Q(name__icontains=query) | Q(description__icontains=query))
    if stock_status == 'out_of_stock':
        product_list = product_list.filter(stock_count=0)
    elif stock_status == 'low_stock':
        product_list = product_list.filter(stock_count__gt=0, stock_count__lte=LOW_STOCK_THRESHOLD)
    elif stock_status == 'in_stock':
        product_list = product_list.filter(stock_count__gt=LOW_STOCK_THRESHOLD)
    sort_map = {
        'name': ('name', 'id'),
        'mrp': ('mrp', 'id'),
        'stock_count': ('stock_count', 'id'),
    }
    product_list = product_list.order_by(*sort_map.get(sort, ('name', 'id')))
    page_obj, per_page = _paginate_queryset(request, product_list)
    return render(request, 'products/list.html', {
        'page_title': 'Products',
        'active_nav': 'products',
        'products': page_obj,
        'page_obj': page_obj,
        'per_page': per_page,
        'query': query,
        'stock_status': stock_status,
        'sort': sort,
        'low_stock_threshold': LOW_STOCK_THRESHOLD,
        'product_form': ProductForm(),
    })


@login_required
def product_add(request):
    if request.method == 'POST':
        form = ProductForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, 'Product added successfully.')
            return redirect('products')
    else:
        form = ProductForm()

    return render(request, 'products/form.html', {
        'page_title': 'Add Product',
        'active_nav': 'products',
        'form': form,
        'submit_label': 'Save Product',
    })


@login_required
def product_edit(request, pk):
    product = get_object_or_404(Product, pk=pk)
    if request.method == 'POST':
        form = ProductForm(request.POST, instance=product)
        if form.is_valid():
            form.save()
            messages.success(request, 'Product updated successfully.')
            return redirect('products')
    else:
        form = ProductForm(instance=product)

    return render(request, 'products/form.html', {
        'page_title': 'Edit Product',
        'active_nav': 'products',
        'form': form,
        'product': product,
        'submit_label': 'Save Changes',
        'is_low_stock': product.stock_count <= LOW_STOCK_THRESHOLD,
    })


@login_required
def product_delete(request, pk):
    product = get_object_or_404(Product, pk=pk)
    if request.method == 'POST':
        try:
            product.delete()
            messages.success(request, 'Product deleted successfully.')
            return redirect('products')
        except ProtectedError:
            messages.error(
                request,
                'Cannot delete this product because it is referenced in existing bills, field sales, or stock supply records.',
            )
            return redirect('product_edit', pk=product.pk)

    return render(request, 'products/confirm_delete.html', {
        'page_title': 'Delete Product',
        'active_nav': 'products',
        'product': product,
    })


@login_required
def customers(request):
    query = request.GET.get('q', '').strip()
    sort = request.GET.get('sort', 'name').strip()
    customer_list = Customer.objects.annotate(
        visit_count=Count('visits', distinct=True),
        last_visit=Max('visits__visit_date'),
        total_billed=Sum('bills__total_amount'),
        total_paid=Sum('bills__paid_amount'),
    )
    if query:
        customer_list = customer_list.filter(Q(name__icontains=query) | Q(number__icontains=query))
    if sort == 'latest':
        customer_list = customer_list.order_by('-created_at', '-id')
    else:
        customer_list = customer_list.order_by('name', 'id')
    page_obj, per_page = _paginate_queryset(request, customer_list)
    return render(request, 'customers/list.html', {
        'page_title': 'Customers',
        'active_nav': 'customers',
        'customers': page_obj,
        'page_obj': page_obj,
        'per_page': per_page,
        'query': query,
        'sort': sort,
        'customer_form': CustomerForm(),
    })


@login_required
def customer_add(request):
    if request.method == 'POST':
        form = CustomerForm(request.POST)
        if form.is_valid():
            customer = form.save()
            messages.success(request, 'Customer added successfully.')
            return redirect('customer_detail', pk=customer.pk)
        if request.POST.get('source') == 'modal':
            customer_list = Customer.objects.annotate(
                visit_count=Count('visits', distinct=True),
                last_visit=Max('visits__visit_date'),
                total_billed=Sum('bills__total_amount'),
                total_paid=Sum('bills__paid_amount'),
            ).order_by('name', 'id')
            page_obj, per_page = _paginate_queryset(request, customer_list)
            return render(request, 'customers/list.html', {
                'page_title': 'Customers',
                'active_nav': 'customers',
                'customers': page_obj,
                'page_obj': page_obj,
                'per_page': per_page,
                'query': '',
                'customer_form': form,
            })
    else:
        form = CustomerForm()

    return render(request, 'customers/form.html', {
        'page_title': 'Add Customer',
        'active_nav': 'customers',
        'form': form,
        'submit_label': 'Save Customer',
    })


@login_required
def customer_detail(request, pk):
    customer = get_object_or_404(Customer, pk=pk)
    visits = customer.visits.all()
    bills = customer.bills.all()
    total_billed = bills.aggregate(total=Sum('total_amount'))['total'] or Decimal('0.00')
    total_paid = bills.aggregate(total=Sum('paid_amount'))['total'] or Decimal('0.00')
    pending_balance = max(Decimal('0.00'), total_billed - total_paid)
    visit_form = CustomerVisitForm()
    return render(request, 'customers/detail.html', {
        'page_title': customer.name,
        'active_nav': 'customers',
        'customer': customer,
        'visits': visits,
        'bills': bills,
        'total_billed': total_billed,
        'pending_balance': pending_balance,
        'visit_form': visit_form,
        'edit_form': CustomerForm(instance=customer),
        'bill_form': BillCreateForm(initial={'customer': customer.pk}),
        'available_products': Product.objects.filter(stock_count__gt=0).order_by('name'),
        'next_bill_number': generate_bill_number(),
    })


@login_required
def customer_edit(request, pk):
    customer = get_object_or_404(Customer, pk=pk)
    if request.method == 'POST':
        form = CustomerForm(request.POST, instance=customer)
        if form.is_valid():
            form.save()
            messages.success(request, 'Customer updated successfully.')
            return redirect('customer_detail', pk=customer.pk)
        if request.POST.get('source') == 'modal':
            visits = customer.visits.all()
            bills = customer.bills.all()
            total_billed = bills.aggregate(total=Sum('total_amount'))['total'] or Decimal('0.00')
            total_paid = bills.aggregate(total=Sum('paid_amount'))['total'] or Decimal('0.00')
            return render(request, 'customers/detail.html', {
                'page_title': customer.name,
                'active_nav': 'customers',
                'customer': customer,
                'visits': visits,
                'bills': bills,
                'total_billed': total_billed,
                'pending_balance': max(Decimal('0.00'), total_billed - total_paid),
                'visit_form': CustomerVisitForm(),
                'edit_form': form,
                'bill_form': BillCreateForm(initial={'customer': customer.pk}),
                'available_products': Product.objects.filter(stock_count__gt=0).order_by('name'),
                'next_bill_number': generate_bill_number(),
            })
    else:
        form = CustomerForm(instance=customer)

    return render(request, 'customers/form.html', {
        'page_title': 'Edit Customer',
        'active_nav': 'customers',
        'form': form,
        'customer': customer,
        'submit_label': 'Update Customer',
    })


@login_required
def customer_delete(request, pk):
    customer = get_object_or_404(Customer, pk=pk)
    visit_count = customer.visits.count()

    if request.method == 'POST':
        try:
            customer.delete()
            messages.success(request, 'Customer deleted successfully.')
            return redirect('customers')
        except ProtectedError:
            messages.error(
                request,
                'Cannot delete this customer because existing visit, bill, or payment records must be preserved.',
            )
            return redirect('customer_detail', pk=customer.pk)

    return render(request, 'customers/confirm_delete.html', {
        'page_title': 'Delete Customer',
        'active_nav': 'customers',
        'customer': customer,
        'visit_count': visit_count,
    })


@login_required
def customer_visit_add(request, pk):
    customer = get_object_or_404(Customer, pk=pk)
    if request.method == 'POST':
        form = CustomerVisitForm(request.POST)
        if form.is_valid():
            visit = form.save(commit=False)
            visit.customer = customer
            visit.save()
            messages.success(request, 'Visit recorded successfully.')
            return redirect('customer_detail', pk=customer.pk)
        visits = customer.visits.all()
        bills = customer.bills.all()
        total_billed = bills.aggregate(total=Sum('total_amount'))['total'] or Decimal('0.00')
        total_paid = bills.aggregate(total=Sum('paid_amount'))['total'] or Decimal('0.00')
        return render(request, 'customers/detail.html', {
            'page_title': customer.name,
            'active_nav': 'customers',
            'customer': customer,
            'visits': visits,
            'bills': bills,
            'total_billed': total_billed,
            'pending_balance': max(Decimal('0.00'), total_billed - total_paid),
            'visit_form': form,
        })

    return redirect('customer_detail', pk=customer.pk)


@login_required
def billing_view(request):
    query = request.GET.get('q', '').strip()
    status_filter = request.GET.get('status', '').strip()
    bills = Bill.objects.select_related('customer').all()
    if query:
        bills = bills.filter(Q(bill_number__icontains=query) | Q(customer__name__icontains=query))
    if status_filter in (Bill.STATUS_PENDING, Bill.STATUS_PARTIAL, Bill.STATUS_PAID):
        bills = bills.filter(status=status_filter)
    page_obj, per_page = _paginate_queryset(request, bills)
    return render(request, 'billing/list.html', {
        'page_title': 'Billing',
        'active_nav': 'billing',
        'bills': page_obj,
        'page_obj': page_obj,
        'per_page': per_page,
        'query': query,
        'status_filter': status_filter,
        'bill_form': BillCreateForm(),
        'available_products': Product.objects.filter(stock_count__gt=0).order_by('name'),
        'next_bill_number': generate_bill_number(),
    })


@login_required
def bill_create(request):
    products_qs = Product.objects.filter(stock_count__gt=0).order_by('name')
    initial_customer = request.GET.get('customer')
    form = BillCreateForm(request.POST or None, initial={'customer': initial_customer} if initial_customer else None)
    bill_error = None

    if request.method == 'POST':
        if form.is_valid():
            product_ids = request.POST.getlist('product_id')
            quantities = request.POST.getlist('quantity')
            items = []
            for pid, qty_str in zip(product_ids, quantities):
                if not pid or not qty_str:
                    continue
                try:
                    qty = int(qty_str)
                except ValueError:
                    bill_error = 'Invalid quantity entered.'
                    items = []
                    break
                if qty > 0:
                    product = get_object_or_404(Product, pk=pid)
                    items.append({'product': product, 'quantity': qty})

            if not bill_error:
                try:
                    bill = create_bill(
                        customer=form.cleaned_data['customer'],
                        diagnosis=form.cleaned_data['diagnosis'],
                        items=items,
                        bill_date=form.cleaned_data.get('bill_date'),
                        age=form.cleaned_data.get('age'),
                        weight=form.cleaned_data.get('weight'),
                    )
                    messages.success(request, f'Bill {bill.bill_number} created successfully.')
                    return redirect('bill_detail', pk=bill.pk)
                except ValidationError as exc:
                    bill_error = '; '.join(exc.messages)

        if request.POST.get('source') == 'modal':
            bills = Bill.objects.select_related('customer').all()
            page_obj, per_page = _paginate_queryset(request, bills)
            return render(request, 'billing/list.html', {
                'page_title': 'Billing',
                'active_nav': 'billing',
                'bills': page_obj,
                'page_obj': page_obj,
                'per_page': per_page,
                'bill_form': form,
                'bill_error': bill_error,
                'available_products': products_qs,
                'next_bill_number': generate_bill_number(),
            })

        if bill_error:
            messages.error(request, bill_error)

    return render(request, 'billing/create.html', {
        'page_title': 'New Bill',
        'active_nav': 'billing',
        'form': form,
        'products': products_qs,
    })


@login_required
def bill_detail(request, pk):
    bill = get_object_or_404(Bill.objects.select_related('customer'), pk=pk)
    items = bill.items.select_related('product').all()
    payments_qs = bill.payments.all()
    next_url = request.GET.get('next', '').strip()
    if next_url and url_has_allowed_host_and_scheme(
        next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        back_url = next_url
        if next_url.startswith('/payments/'):
            back_label = 'Back to Payments'
        elif next_url.startswith('/customers/'):
            back_label = 'Back to Customer'
        elif next_url == '/':
            back_label = 'Back to Dashboard'
        else:
            back_label = 'Back to Billing'
    else:
        back_url = reverse('billing')
        back_label = 'Back to Billing'

    return render(request, 'billing/detail.html', {
        'page_title': 'Bill Details',
        'active_nav': 'billing',
        'bill': bill,
        'items': items,
        'payments': payments_qs,
        'payment_form': PaymentForm(initial={'bill': bill.pk}),
        'back_url': back_url,
        'back_label': back_label,
    })


@login_required
def stock_adjust(request):
    if request.method == 'POST':
        product_id = request.POST.get('product')
        actual_stock = request.POST.get('actual_stock')
        reason = request.POST.get('reason', '')
        product = get_object_or_404(Product, pk=product_id)
        try:
            movement = adjust_stock(
                product=product,
                actual_stock=actual_stock,
                reason=reason,
            )
            messages.success(request, f'Stock adjusted for {product.name} ({movement.quantity:+d}).')
        except (ValueError, TypeError, ValidationError) as exc:
            msg = '; '.join(exc.messages) if isinstance(exc, ValidationError) else 'Invalid stock quantity.'
            messages.error(request, msg)
    return redirect('stock_details')


@login_required
def stock_movements(request):
    query = request.GET.get('q', '').strip()
    movement_type = request.GET.get('type', '').strip()
    movements_qs = StockMovement.objects.select_related('product').all()
    if query:
        movements_qs = movements_qs.filter(Q(product__name__icontains=query) | Q(reference__icontains=query))
    valid_types = {choice[0] for choice in StockMovement.TYPE_CHOICES}
    if movement_type in valid_types:
        movements_qs = movements_qs.filter(movement_type=movement_type)
    page_obj, per_page = _paginate_queryset(request, movements_qs)
    return render(request, 'stock/movements.html', {
        'page_title': 'Stock Movements',
        'active_nav': 'stock_details',
        'movements': page_obj,
        'page_obj': page_obj,
        'per_page': per_page,
        'query': query,
        'movement_type': movement_type,
        'movement_types': StockMovement.TYPE_CHOICES,
    })


@login_required
def stock_details(request):
    query = request.GET.get('q', '').strip()
    product_qs = Product.objects.all()
    if query:
        product_qs = product_qs.filter(name__icontains=query)
    page_obj, per_page = _paginate_queryset(request, product_qs)
    supplies = StockSupply.objects.select_related('product', 'shop').all()[:5]
    movements = StockMovement.objects.select_related('product').all()[:5]
    return render(request, 'stock/details.html', {
        'page_title': 'Stock Details',
        'active_nav': 'stock_details',
        'products': page_obj,
        'all_products': Product.objects.all(),
        'page_obj': page_obj,
        'per_page': per_page,
        'query': query,
        'supplies': supplies,
        'shops': Shop.objects.all(),
        'shop_form': ShopForm(),
        'supply_form': StockSupplyForm(),
        'movements': movements,
        'low_stock_threshold': LOW_STOCK_THRESHOLD,
    })


@login_required
def shop_add(request):
    if request.method == 'POST':
        form = ShopForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, 'Shop registered successfully.')
        else:
            for err in form.errors.values():
                messages.error(request, err[0])
    return redirect('stock_supply')


@login_required
def stock_supply(request):
    if request.method == 'POST':
        form = StockSupplyForm(request.POST)
        if form.is_valid():
            try:
                supply = create_stock_supply(
                    shop_name=form.cleaned_data['shop_name'],
                    shop_details=form.cleaned_data['shop_details'],
                    product=form.cleaned_data['product'],
                    stock_required=form.cleaned_data['stock_required'],
                    stock_given=form.cleaned_data['stock_given'],
                )
                messages.success(request, f'Stock supply to {supply.shop_name} recorded.')
                return redirect('stock_supply')
            except ValidationError as exc:
                messages.error(request, '; '.join(exc.messages))
    else:
        form = StockSupplyForm()

    query = request.GET.get('q', '').strip()
    status_filter = request.GET.get('status', '').strip()
    supplies_qs = StockSupply.objects.select_related('product', 'shop').all()
    if query:
        supplies_qs = supplies_qs.filter(Q(shop_name__icontains=query) | Q(product__name__icontains=query))
    if status_filter in (StockSupply.STATUS_ACTIVE, StockSupply.STATUS_COMPLETED):
        supplies_qs = supplies_qs.filter(status=status_filter)
    page_obj, per_page = _paginate_queryset(request, supplies_qs)
    return render(request, 'stock/supply.html', {
        'page_title': 'Stock Supply',
        'active_nav': 'stock_supply',
        'form': form,
        'shop_form': ShopForm(),
        'shops': Shop.objects.all(),
        'supplies': page_obj,
        'page_obj': page_obj,
        'per_page': per_page,
        'query': query,
        'status_filter': status_filter,
    })


@login_required
def field_sales(request):
    query = request.GET.get('q', '').strip()
    sales_people = FieldSalesPerson.objects.all()
    sales_qs = FieldSale.objects.select_related('sales_person').prefetch_related('items__product').all()
    if query:
        sales_qs = sales_qs.filter(
            Q(sales_person__name__icontains=query) | Q(items__product__name__icontains=query)
        ).distinct()
    page_obj, per_page = _paginate_queryset(request, sales_qs)
    person_form = FieldSalesPersonForm()
    return render(request, 'field_sales/list.html', {
        'page_title': 'Field Sales',
        'active_nav': 'field_sales',
        'sales_people': sales_people,
        'sales': page_obj,
        'page_obj': page_obj,
        'per_page': per_page,
        'query': query,
        'person_form': person_form,
        'available_products': Product.objects.filter(stock_count__gt=0).order_by('name'),
    })


@login_required
def field_sales_person_add(request):
    if request.method == 'POST':
        form = FieldSalesPersonForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, 'Field sales person added.')
            return redirect('field_sales')
        sales_people = FieldSalesPerson.objects.all()
        sales_qs = FieldSale.objects.select_related('sales_person').prefetch_related('items__product').all()
        page_obj, per_page = _paginate_queryset(request, sales_qs)
        return render(request, 'field_sales/list.html', {
            'page_title': 'Field Sales',
            'active_nav': 'field_sales',
            'sales_people': sales_people,
            'sales': page_obj,
            'page_obj': page_obj,
            'per_page': per_page,
            'person_form': form,
            'available_products': Product.objects.filter(stock_count__gt=0).order_by('name'),
        })
    return redirect('field_sales')


@login_required
def field_sales_person_edit(request, pk):
    person = get_object_or_404(FieldSalesPerson, pk=pk)
    if request.method == 'POST':
        form = FieldSalesPersonForm(request.POST, instance=person)
        if form.is_valid():
            form.save()
            messages.success(request, 'Field sales person updated.')
            return redirect('field_sales')
        sales_people = FieldSalesPerson.objects.all()
        sales_qs = FieldSale.objects.select_related('sales_person').prefetch_related('items__product').all()
        page_obj, per_page = _paginate_queryset(request, sales_qs)
        return render(request, 'field_sales/list.html', {
            'page_title': 'Field Sales',
            'active_nav': 'field_sales',
            'sales_people': sales_people,
            'sales': page_obj,
            'page_obj': page_obj,
            'per_page': per_page,
            'person_form': FieldSalesPersonForm(),
            'edit_person_form': form,
            'edit_person': person,
            'available_products': Product.objects.filter(stock_count__gt=0).order_by('name'),
        })
    return redirect('field_sales')


@login_required
def field_sales_person_delete(request, pk):
    person = get_object_or_404(FieldSalesPerson, pk=pk)
    if request.method == 'POST':
        try:
            person.delete()
            messages.success(request, 'Field sales person deleted.')
        except ProtectedError:
            messages.error(
                request,
                'Cannot delete this field sales person because historical field sale records exist.',
            )
    return redirect('field_sales')


@login_required
def field_sale_create(request):
    sales_people = FieldSalesPerson.objects.all()
    products_qs = Product.objects.filter(stock_count__gt=0).order_by('name')

    if request.method == 'POST':
        person_id = request.POST.get('sales_person')
        person = get_object_or_404(FieldSalesPerson, pk=person_id)
        product_ids = request.POST.getlist('product_id')
        stock_outs = request.POST.getlist('stock_out')
        items = []
        for pid, qty_str in zip(product_ids, stock_outs):
            if not pid or not qty_str:
                continue
            try:
                qty = int(qty_str)
            except ValueError:
                messages.error(request, 'Invalid quantity.')
                items = []
                break
            if qty > 0:
                product = get_object_or_404(Product, pk=pid)
                items.append({'product': product, 'stock_out': qty})

        try:
            create_field_sale(sales_person=person, items=items)
            messages.success(request, 'Field sale stock out recorded.')
            return redirect('field_sales')
        except ValidationError as exc:
            messages.error(request, '; '.join(exc.messages))

    return render(request, 'field_sales/create.html', {
        'page_title': 'New Field Sale',
        'active_nav': 'field_sales',
        'sales_people': sales_people,
        'products': products_qs,
    })


@login_required
def field_sale_return(request, pk):
    item = get_object_or_404(FieldSaleItem.objects.select_related('product'), pk=pk)
    if request.method == 'POST':
        try:
            return_qty = int(request.POST.get('return_qty', '0'))
            record_field_sale_return(field_sale_item=item, return_qty=return_qty)
            messages.success(request, f'Returned {return_qty} x {item.product.name} to stock.')
        except (ValueError, ValidationError) as exc:
            msg = '; '.join(exc.messages) if isinstance(exc, ValidationError) else 'Invalid return quantity.'
            messages.error(request, msg)
    return redirect('field_sales')


@login_required
def payments(request):
    if request.method == 'POST':
        form = PaymentForm(request.POST)
        if form.is_valid():
            try:
                record_payment(
                    bill=form.cleaned_data['bill'],
                    amount=form.cleaned_data['amount'],
                    reference=form.cleaned_data['reference'],
                    selected_status=form.cleaned_data['status'],
                )
                messages.success(request, 'Payment recorded successfully.')
                if request.POST.get('next_bill'):
                    return redirect('bill_detail', pk=form.cleaned_data['bill'].pk)
                return redirect('payments')
            except ValidationError as exc:
                messages.error(request, '; '.join(exc.messages))
    else:
        form = PaymentForm()

    query = request.GET.get('q', '').strip()
    status_filter = request.GET.get('status', '').strip()
    bill_list = Bill.objects.select_related('customer').all()
    if query:
        bill_list = bill_list.filter(
            Q(bill_number__icontains=query) | Q(customer__name__icontains=query)
        )
    if status_filter in (Bill.STATUS_PENDING, Bill.STATUS_PARTIAL, Bill.STATUS_PAID):
        bill_list = bill_list.filter(status=status_filter)
    page_obj, per_page = _paginate_queryset(request, bill_list)
    return render(request, 'payments/list.html', {
        'page_title': 'Payments',
        'active_nav': 'payments',
        'form': form,
        'payments': page_obj,
        'page_obj': page_obj,
        'per_page': per_page,
        'query': query,
        'status_filter': status_filter,
    })
