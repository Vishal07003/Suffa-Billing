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
    path('stock/details/', views.stock_details, name='stock_details'),
    path('stock/supply/', views.stock_supply, name='stock_supply'),
    path('field-sales/', views.field_sales, name='field_sales'),
    path('payments/', views.payments, name='payments'),
]
