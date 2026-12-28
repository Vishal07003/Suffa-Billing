from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count, ProtectedError
from django.shortcuts import get_object_or_404, redirect, render

from .forms import CustomerForm, CustomerVisitForm, ProductForm
from .models import Customer, Product


@login_required
def dashboard(request):
    return render(request, 'dashboard/index.html', {
        'page_title': 'Dashboard',
        'active_nav': 'dashboard',
    })


@login_required
def products(request):
    product_list = Product.objects.all()
    return render(request, 'products/list.html', {
        'page_title': 'Products',
        'active_nav': 'products',
        'products': product_list,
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
        'submit_label': 'Update Product',
    })


@login_required
def product_delete(request, pk):
    product = get_object_or_404(Product, pk=pk)
    if request.method == 'POST':
        product.delete()
        messages.success(request, 'Product deleted successfully.')
        return redirect('products')

    return render(request, 'products/confirm_delete.html', {
        'page_title': 'Delete Product',
        'active_nav': 'products',
        'product': product,
    })


@login_required
def customers(request):
    customer_list = Customer.objects.annotate(visit_count=Count('visits'))
    return render(request, 'customers/list.html', {
        'page_title': 'Customers',
        'active_nav': 'customers',
        'customers': customer_list,
    })


@login_required
def customer_add(request):
    if request.method == 'POST':
        form = CustomerForm(request.POST)
        if form.is_valid():
            customer = form.save()
            messages.success(request, 'Customer added successfully.')
            return redirect('customer_detail', pk=customer.pk)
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
    visit_form = CustomerVisitForm()
    return render(request, 'customers/detail.html', {
        'page_title': customer.name,
        'active_nav': 'customers',
        'customer': customer,
        'visits': visits,
        'visit_form': visit_form,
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
                'Cannot delete this customer because existing visit records must be preserved.',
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
        # Re-render detail page with validation errors
        visits = customer.visits.all()
        return render(request, 'customers/detail.html', {
            'page_title': customer.name,
            'active_nav': 'customers',
            'customer': customer,
            'visits': visits,
            'visit_form': form,
        })

    return redirect('customer_detail', pk=customer.pk)


@login_required
def billing_view(request):
    return render(request, 'placeholder.html', {
        'page_title': 'Billing',
        'active_nav': 'billing',
    })


@login_required
def stock_details(request):
    return render(request, 'placeholder.html', {
        'page_title': 'Stock Details',
        'active_nav': 'stock_details',
    })


@login_required
def stock_supply(request):
    return render(request, 'placeholder.html', {
        'page_title': 'Stock Supply',
        'active_nav': 'stock_supply',
    })


@login_required
def field_sales(request):
    return render(request, 'placeholder.html', {
        'page_title': 'Field Sales',
        'active_nav': 'field_sales',
    })


@login_required
def payments(request):
    return render(request, 'placeholder.html', {
        'page_title': 'Payments',
        'active_nav': 'payments',
    })
