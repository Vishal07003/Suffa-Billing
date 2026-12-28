from django.contrib import admin

from .models import (
    Bill,
    BillItem,
    Customer,
    CustomerVisit,
    FieldSale,
    FieldSaleItem,
    FieldSalesPerson,
    Payment,
    Product,
    StockMovement,
    StockSupply,
)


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


@admin.register(Bill)
class BillAdmin(admin.ModelAdmin):
    list_display = ('bill_number', 'customer', 'total_amount', 'paid_amount', 'status', 'created_at')
    search_fields = ('bill_number', 'customer__name')
    list_filter = ('status',)


@admin.register(BillItem)
class BillItemAdmin(admin.ModelAdmin):
    list_display = ('bill', 'product_name', 'quantity', 'unit_price', 'line_total')


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ('customer', 'bill', 'amount', 'status', 'reference', 'created_at')
    list_filter = ('status',)


@admin.register(FieldSalesPerson)
class FieldSalesPersonAdmin(admin.ModelAdmin):
    list_display = ('name', 'number')


@admin.register(FieldSale)
class FieldSaleAdmin(admin.ModelAdmin):
    list_display = ('id', 'sales_person', 'created_at')


@admin.register(FieldSaleItem)
class FieldSaleItemAdmin(admin.ModelAdmin):
    list_display = ('field_sale', 'product', 'stock_out', 'stock_in')


@admin.register(StockSupply)
class StockSupplyAdmin(admin.ModelAdmin):
    list_display = ('shop_name', 'product', 'stock_required', 'stock_given', 'created_at')


@admin.register(StockMovement)
class StockMovementAdmin(admin.ModelAdmin):
    list_display = ('product', 'movement_type', 'quantity', 'reference', 'created_at')
    list_filter = ('movement_type',)
