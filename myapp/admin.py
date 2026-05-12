from django.contrib import admin
from .models import Booking, MenuItem, Cart, CartItem, MpesaTransaction

# Register your models here.
admin.site.register(Booking)
admin.site.register(MenuItem)
admin.site.register(Cart)
admin.site.register(CartItem)

@admin.register(MpesaTransaction)
class MpesaTransactionAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'user',
        'amount',
        'phone_number',
        'status',
        'merchant_request_id',
        'checkout_request_id',
        'created_at',
    )
    list_filter = ('status', 'created_at')
    search_fields = ('user__username', 'phone_number', 'merchant_request_id', 'checkout_request_id')
    readonly_fields = ('callback_payload', 'created_at', 'updated_at')
