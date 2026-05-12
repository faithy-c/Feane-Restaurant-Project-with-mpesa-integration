import base64
import datetime
import json
import os

import requests
from decimal import Decimal, ROUND_HALF_UP
from django.conf import settings
from django.http import JsonResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth import login, authenticate
from django.contrib.auth.forms import UserCreationForm, AuthenticationForm
from django.contrib.auth.decorators import login_required
from django.views.decorators.csrf import csrf_exempt
from .models import Booking, MenuItem, Cart, CartItem, MpesaTransaction
from datetime import date

def get_or_create_cart(user):
    """Get or create a cart for the user"""
    cart, created = Cart.objects.get_or_create(user=user)
    return cart

def normalize_mpesa_phone(phone):
    phone = ''.join(ch for ch in phone if ch.isdigit())
    if phone.startswith('0') and len(phone) == 10:
        return '254' + phone[1:]
    if phone.startswith('7') and len(phone) == 9:
        return '254' + phone
    if phone.startswith('+'):
        return phone[1:]
    return phone


def is_valid_mpesa_phone(phone):
    return bool(phone and len(phone) == 12 and phone.startswith('2547'))

def get_mpesa_auth_token():
    consumer_key = settings.MPESA_CONSUMER_KEY
    consumer_secret = settings.MPESA_CONSUMER_SECRET
    if not consumer_key or not consumer_secret:
        return None, 'M-Pesa consumer key and secret are not configured.'

    env = settings.MPESA_ENV.lower()
    url = 'https://sandbox.safaricom.co.ke/oauth/v1/generate?grant_type=client_credentials'
    if env == 'production':
        url = 'https://api.safaricom.co.ke/oauth/v1/generate?grant_type=client_credentials'

    response = requests.get(url, auth=(consumer_key, consumer_secret), timeout=20)
    if response.status_code != 200:
        return None, f'Unable to authenticate with M-Pesa: {response.text}'

    return response.json().get('access_token'), None

def get_stk_password():
    shortcode = settings.MPESA_SHORTCODE
    passkey = settings.MPESA_PASSKEY
    if not shortcode or not passkey:
        return None, None

    timestamp = datetime.datetime.now().strftime('%Y%m%d%H%M%S')
    data = shortcode + passkey + timestamp
    password = base64.b64encode(data.encode('utf-8')).decode('utf-8')
    return password, timestamp

def stk_push(phone_number, amount, account_reference='RestaurantOrder', transaction_desc='Food order payment'):
    token, error = get_mpesa_auth_token()
    if error:
        return None, error

    password, timestamp = get_stk_password()
    if not password or not timestamp:
        return None, 'M-Pesa shortcode and passkey are not configured.'

    env = settings.MPESA_ENV.lower()
    url = 'https://sandbox.safaricom.co.ke/mpesa/stkpush/v1/processrequest'
    if env == 'production':
        url = 'https://api.safaricom.co.ke/mpesa/stkpush/v1/processrequest'

    amount_value = amount
    if isinstance(amount_value, Decimal):
        amount_value = int(amount_value.to_integral_value(rounding=ROUND_HALF_UP))
    else:
        amount_value = int(round(amount_value))

    payload = {
        'BusinessShortCode': settings.MPESA_SHORTCODE,
        'Password': password,
        'Timestamp': timestamp,
        'TransactionType': 'CustomerPayBillOnline',
        'Amount': amount_value,
        'PartyA': phone_number,
        'PartyB': settings.MPESA_SHORTCODE,
        'PhoneNumber': phone_number,
        'CallBackURL': settings.MPESA_CALLBACK_URL,
        'AccountReference': account_reference,
        'TransactionDesc': transaction_desc,
    }
    headers = {
        'Authorization': f'Bearer {token}',
        'Content-Type': 'application/json'
    }

    response = requests.post(url, json=payload, headers=headers, timeout=20)
    if response.status_code != 200:
        return None, f'M-Pesa request failed: {response.status_code} - {response.text}'

    return response.json(), None

@csrf_exempt
def mpesa_callback(request):
    if request.method != 'POST':
        return JsonResponse({'error': 'Only POST is allowed.'}, status=405)

    try:
        payload = json.loads(request.body.decode('utf-8'))
    except json.JSONDecodeError:
        payload = {'error': 'Invalid JSON received.'}

    stk_callback = payload.get('Body', {}).get('stkCallback') if isinstance(payload, dict) else None
    merchant_request_id = ''
    checkout_request_id = ''
    result_code = None
    result_desc = ''

    if stk_callback:
        merchant_request_id = stk_callback.get('MerchantRequestID', '')
        checkout_request_id = stk_callback.get('CheckoutRequestID', '')
        result_code = stk_callback.get('ResultCode')
        result_desc = stk_callback.get('ResultDesc', '')

    transaction = None
    if checkout_request_id:
        transaction = MpesaTransaction.objects.filter(checkout_request_id=checkout_request_id).order_by('-created_at').first()
    if not transaction and merchant_request_id:
        transaction = MpesaTransaction.objects.filter(merchant_request_id=merchant_request_id).order_by('-created_at').first()

    if transaction:
        transaction.callback_payload = payload
        transaction.response_code = str(result_code) if result_code is not None else transaction.response_code
        transaction.response_description = result_desc or transaction.response_description
        transaction.status = 'success' if result_code == 0 else 'failed'
        transaction.save()
    else:
        MpesaTransaction.objects.create(
            user=None,
            cart=None,
            amount=0,
            phone_number=payload.get('Body', {}).get('stkCallback', {}).get('PhoneNumber', '') or '',
            account_reference='',
            transaction_desc='Callback only',
            merchant_request_id=merchant_request_id,
            checkout_request_id=checkout_request_id,
            response_code=str(result_code) if result_code is not None else '',
            response_description=result_desc,
            callback_payload=payload,
            status='success' if result_code == 0 else 'failed'
        )

    return JsonResponse({'ResultCode': 0, 'ResultDesc': 'Accepted'})

# Create your views here.
def login_page(request):
    if request.user.is_authenticated:
        return redirect('home')
    
    if request.method == 'POST':
        form = AuthenticationForm(request, data=request.POST)
        if form.is_valid():
            username = form.cleaned_data.get('username')
            password = form.cleaned_data.get('password')
            user = authenticate(username=username, password=password)
            if user is not None:
                login(request, user)
                messages.success(request, f'Welcome back, {username}!')
                return redirect('home')
        else:
            messages.error(request, 'Invalid username or password')
    else:
        form = AuthenticationForm()
    
    return render(request, 'registration/login.html', {'form': form})

@login_required(login_url='index')
def index(request):
    return render(request,'index.html')
@login_required(login_url='index')
def about(request):
    return render(request,'about.html')

@login_required(login_url='index')
def menu(request):
    menu_items = MenuItem.objects.all()
    return render(request,'menu.html', {'menu_items': menu_items})

@login_required(login_url='index')
def book(request):
    if request.method == 'POST':
        name = request.POST.get('name')
        phone = request.POST.get('phone')
        email = request.POST.get('email')
        persons_str = request.POST.get('persons')
        date_str = request.POST.get('date')
        try:
            persons = int(persons_str)
            booking_date = date.fromisoformat(date_str)
            # Save to database
            booking = Booking.objects.create(
                name=name,
                phone=phone,
                email=email,
                persons=persons,
                date=booking_date
            )
            messages.success(request, f'Table booked successfully for {name} on {date_str}!')
        except ValueError as e:
            messages.error(request, 'Invalid data provided. Please check your inputs.')
        return redirect('book')
    return render(request,'book.html')

def register(request):
    if request.method == 'POST':
        form = UserCreationForm(request.POST)
        if form.is_valid():
            user = form.save()
            username = form.cleaned_data.get('username')
            password = form.cleaned_data.get('password1')
            user = authenticate(username=username, password=password)
            login(request, user)
            messages.success(request, f'Account created successfully for {username}!')
            return redirect('home')
        else:
            for field, errors in form.errors.items():
                for error in errors:
                    messages.error(request, f'{field}: {error}')
    else:
        form = UserCreationForm()
    return render(request, 'registration/register.html', {'form': form})

@login_required(login_url='index')
def add_to_cart(request, item_id):
    """Add item to cart"""
    menu_item = get_object_or_404(MenuItem, id=item_id)
    cart = get_or_create_cart(request.user)
    
    quantity = int(request.POST.get('quantity', 1))
    
    cart_item, created = CartItem.objects.get_or_create(
        cart=cart,
        menu_item=menu_item,
        defaults={'quantity': quantity}
    )
    
    if not created:
        cart_item.quantity += quantity
        cart_item.save()
    
    messages.success(request, f'{menu_item.name} added to cart!')
    return redirect('cart')

@login_required(login_url='index')
def view_cart(request):
    """View shopping cart"""
    cart = get_or_create_cart(request.user)
    cart_items = cart.cartitem_set.all()
    total = cart.get_total()
    
    return render(request, 'cart.html', {
        'cart': cart,
        'cart_items': cart_items,
        'total': total
    })

@login_required(login_url='index')
def checkout(request):
    cart = get_or_create_cart(request.user)
    cart_items = cart.cartitem_set.all()
    total = cart.get_total()

    if not cart_items:
        messages.error(request, 'Your cart is empty. Add items before proceeding to payment.')
        return redirect('cart')

    if request.method == 'POST':
        phone = request.POST.get('phone', '').strip()
        if not phone:
            messages.error(request, 'Enter your phone number to complete payment.')
            return redirect('checkout')

        phone_number = normalize_mpesa_phone(phone)
        if not is_valid_mpesa_phone(phone_number):
            messages.error(request, 'Enter a valid Kenyan M-Pesa phone number in the format 2547XXXXXXXX.')
            return redirect('checkout')

        response, error = stk_push(phone_number, total, account_reference=f'Order-{request.user.username}', transaction_desc='Food order payment')
        transaction_data = {
            'user': request.user,
            'cart': cart,
            'amount': total,
            'phone_number': phone_number,
            'account_reference': f'Order-{request.user.username}',
            'transaction_desc': 'Food order payment',
            'callback_payload': {'initiating_response': response if response else {}},
        }

        if error:
            transaction_data.update({
                'status': 'failed',
                'response_description': error,
            })
            MpesaTransaction.objects.create(**transaction_data)
            messages.error(request, error)
        else:
            transaction_data.update({
                'merchant_request_id': response.get('MerchantRequestID', ''),
                'checkout_request_id': response.get('CheckoutRequestID', ''),
                'response_code': response.get('ResponseCode', ''),
                'response_description': response.get('ResponseDescription', ''),
                'status': 'pending' if response.get('ResponseCode') == '0' else 'failed',
            })
            MpesaTransaction.objects.create(**transaction_data)

            if response.get('ResponseCode') == '0':
                messages.success(request, f'M-Pesa payment request sent to {phone_number}. Confirm payment on your phone.')
            else:
                messages.error(request, f"Payment request failed: {response.get('ResponseDescription', response)}")

        return redirect('checkout')

    return render(request, 'checkout.html', {
        'cart_items': cart_items,
        'total': total,
        'mpesa_configured': bool(settings.MPESA_CONSUMER_KEY and settings.MPESA_CONSUMER_SECRET and settings.MPESA_PASSKEY),
        'callback_url': settings.MPESA_CALLBACK_URL,
    })

@login_required(login_url='index')
def remove_from_cart(request, item_id):
    """Remove item from cart"""
    cart_item = get_object_or_404(CartItem, id=item_id)
    menu_item_name = cart_item.menu_item.name
    cart_item.delete()
    messages.success(request, f'{menu_item_name} removed from cart!')
    return redirect('cart')

@login_required(login_url='index')
def update_cart_quantity(request, item_id):
    """Update quantity of item in cart"""
    cart_item = get_object_or_404(CartItem, id=item_id)
    quantity = int(request.POST.get('quantity', 1))
    
    if quantity > 0:
        cart_item.quantity = quantity
        cart_item.save()
        messages.success(request, f'Quantity updated for {cart_item.menu_item.name}')
    else:
        cart_item.delete()
        messages.success(request, f'{cart_item.menu_item.name} removed from cart!')
    
    return redirect('cart')
