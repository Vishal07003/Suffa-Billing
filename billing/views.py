from django.shortcuts import render


def dashboard(request):
    return render(request, 'dashboard/index.html', {
        'page_title': 'Dashboard',
        'active_nav': 'dashboard',
    })


def products(request):
    return render(request, 'placeholder.html', {
        'page_title': 'Products',
        'active_nav': 'products',
    })


def customers(request):
    return render(request, 'placeholder.html', {
        'page_title': 'Customers',
        'active_nav': 'customers',
    })


def billing_view(request):
    return render(request, 'placeholder.html', {
        'page_title': 'Billing',
        'active_nav': 'billing',
    })


def stock_details(request):
    return render(request, 'placeholder.html', {
        'page_title': 'Stock Details',
        'active_nav': 'stock_details',
    })


def stock_supply(request):
    return render(request, 'placeholder.html', {
        'page_title': 'Stock Supply',
        'active_nav': 'stock_supply',
    })


def field_sales(request):
    return render(request, 'placeholder.html', {
        'page_title': 'Field Sales',
        'active_nav': 'field_sales',
    })


def payments(request):
    return render(request, 'placeholder.html', {
        'page_title': 'Payments',
        'active_nav': 'payments',
    })
