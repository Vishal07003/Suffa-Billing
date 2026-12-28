from django.contrib import admin

from .models import Customer, CustomerVisit, Product


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ('name', 'mrp', 'purchase_rate', 'dealer_rate', 'stock_count', 'updated_at')
    search_fields = ('name',)


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ('name', 'number', 'updated_at')
    search_fields = ('name', 'number')


@admin.register(CustomerVisit)
class CustomerVisitAdmin(admin.ModelAdmin):
    list_display = ('customer', 'visit_date')
    search_fields = ('customer__name', 'diagnosis')
