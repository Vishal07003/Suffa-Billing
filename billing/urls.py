from django.urls import path

from . import views

urlpatterns = [
    path('', views.dashboard, name='dashboard'),
    path('products/', views.products, name='products'),
    path('customers/', views.customers, name='customers'),
    path('billing/', views.billing_view, name='billing'),
    path('stock/details/', views.stock_details, name='stock_details'),
    path('stock/supply/', views.stock_supply, name='stock_supply'),
    path('field-sales/', views.field_sales, name='field_sales'),
    path('payments/', views.payments, name='payments'),
]
