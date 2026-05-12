from django.urls import path
from . import views
urlpatterns=[
    path('',views.login_page, name='index'),
    path('home/',views.index, name='home'),
    path('about/',views.about,name='about'),
    path('menu/',views.menu,name='menu'),
    path('book/',views.book,name='book'),
    path('register/', views.register, name='register'),
    path('cart/', views.view_cart, name='cart'),
    path('checkout/', views.checkout, name='checkout'),
    path('mpesa/callback/', views.mpesa_callback, name='mpesa_callback'),
    path('add-to-cart/<int:item_id>/', views.add_to_cart, name='add_to_cart'),
    path('remove-from-cart/<int:item_id>/', views.remove_from_cart, name='remove_from_cart'),
    path('update-cart/<int:item_id>/', views.update_cart_quantity, name='update_cart'),
]