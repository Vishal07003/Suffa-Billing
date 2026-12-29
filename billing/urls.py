from django.urls import path

from . import views

urlpatterns = [
    path('', views.dashboard, name='dashboard'),
    path('products/', views.products, name='products'),
    path('products/add/', views.product_add, name='product_add'),
    path('products/<int:pk>/edit/', views.product_edit, name='product_edit'),
    path('products/<int:pk>/delete/', views.product_delete, name='product_delete'),
    path('customers/', views.customers, name='customers'),
    path('customers/add/', views.customer_add, name='customer_add'),
    path('customers/<int:pk>/', views.customer_detail, name='customer_detail'),
    path('customers/<int:pk>/edit/', views.customer_edit, name='customer_edit'),
    path('customers/<int:pk>/delete/', views.customer_delete, name='customer_delete'),
    path('customers/<int:pk>/visits/add/', views.customer_visit_add, name='customer_visit_add'),
    path('billing/', views.billing_view, name='billing'),
    path('billing/add/', views.bill_create, name='bill_create'),
    path('billing/<int:pk>/', views.bill_detail, name='bill_detail'),
    path('stock/details/', views.stock_details, name='stock_details'),
    path('stock/adjust/', views.stock_adjust, name='stock_adjust'),
    path('stock/supply/', views.stock_supply, name='stock_supply'),
    path('stock/movements/', views.stock_movements, name='stock_movements'),
    path('stock/shops/add/', views.shop_add, name='shop_add'),
    path('field-sales/', views.field_sales, name='field_sales'),
    path('field-sales/person/add/', views.field_sales_person_add, name='field_sales_person_add'),
    path('field-sales/person/<int:pk>/edit/', views.field_sales_person_edit, name='field_sales_person_edit'),
    path('field-sales/person/<int:pk>/delete/', views.field_sales_person_delete, name='field_sales_person_delete'),
    path('field-sales/add/', views.field_sale_create, name='field_sale_create'),
    path('field-sales/item/<int:pk>/return/', views.field_sale_return, name='field_sale_return'),
    path('payments/', views.payments, name='payments'),
]
