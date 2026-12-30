from django import forms
from django.utils import timezone

from .models import (
    Bill,
    Customer,
    CustomerVisit,
    FieldSalesPerson,
    Payment,
    Product,
    Shop,
    StockSupply,
)
from .validators import validate_indian_mobile


class ProductForm(forms.ModelForm):
    """Form for creating and updating products with server-side validation."""

    class Meta:
        model = Product
        fields = [
            'name',
            'description',
            'mrp',
            'purchase_rate',
            'dealer_rate',
            'stock_count',
        ]
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Enter product name'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Optional description'}),
            'mrp': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'min': '0'}),
            'purchase_rate': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'min': '0'}),
            'dealer_rate': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'min': '0'}),
            'stock_count': forms.NumberInput(attrs={'class': 'form-control', 'min': '0'}),
        }

    def clean_name(self):
        name = self.cleaned_data['name'].strip()
        if not name:
            raise forms.ValidationError('Product name cannot be empty.')
        return name

    def clean_mrp(self):
        mrp = self.cleaned_data['mrp']
        if mrp is not None and mrp <= 0:
            raise forms.ValidationError('MRP must be greater than zero.')
        return mrp


class CustomerForm(forms.ModelForm):
    """Form for creating and updating customers."""

    class Meta:
        model = Customer
        fields = ['name', 'number', 'description']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Enter customer name'}),
            'number': forms.TextInput(attrs={
                'type': 'tel',
                'class': 'form-control',
                'placeholder': 'Enter 10-digit mobile number',
                'inputmode': 'numeric',
                'maxlength': '10',
                'pattern': '[6-9][0-9]{9}',
            }),
            'description': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 2,
                'placeholder': 'Optional description or notes',
            }),
        }

    def clean_name(self):
        name = self.cleaned_data['name'].strip()
        if not name:
            raise forms.ValidationError('Customer name cannot be empty.')
        return name

    def clean_number(self):
        number = self.cleaned_data['number'].strip()
        validate_indian_mobile(number)
        qs = Customer.objects.filter(number=number)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError('A customer with this mobile number already exists.')
        return number


class CustomerVisitForm(forms.ModelForm):
    """Form for recording a new customer visit and diagnosis."""

    class Meta:
        model = CustomerVisit
        fields = ['diagnosis']
        widgets = {
            'diagnosis': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
                'placeholder': 'Enter visit diagnosis',
            }),
        }

    def clean_diagnosis(self):
        diagnosis = self.cleaned_data['diagnosis'].strip()
        if not diagnosis:
            raise forms.ValidationError('Diagnosis cannot be empty.')
        return diagnosis


class OTPRequestForm(forms.Form):
    """Validates email address for requesting a password recovery OTP."""

    email = forms.EmailField(
        error_messages={
            'invalid': 'Please enter a valid email address.',
            'required': 'Please enter a valid email address.',
        },
        widget=forms.EmailInput(attrs={
            'class': 'form-control',
            'placeholder': 'Enter registered email',
            'autocomplete': 'email',
        })
    )

    def clean_email(self):
        return self.cleaned_data['email'].strip().lower()


class OTPVerifyForm(forms.Form):
    """Validates a 6-digit numeric OTP code."""

    otp = forms.CharField(
        min_length=6,
        max_length=6,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Enter 6-digit OTP',
            'inputmode': 'numeric',
            'maxlength': '6',
            'autocomplete': 'one-time-code',
        }),
    )

    def clean_otp(self):
        otp = self.cleaned_data['otp'].strip()
        if not otp.isdigit() or len(otp) != 6:
            raise forms.ValidationError('Please enter a valid 6-digit numeric OTP.')
        return otp


class BillCreateForm(forms.Form):
    """Header form for creating a bill."""

    customer = forms.ModelChoiceField(
        queryset=Customer.objects.all(),
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    bill_date = forms.DateField(
        required=True,
        initial=timezone.localdate,
        widget=forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
    )
    age = forms.IntegerField(
        required=False,
        min_value=0,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'min': '0', 'placeholder': 'Age'}),
    )
    weight = forms.DecimalField(
        required=False,
        min_value=0,
        max_digits=6,
        decimal_places=2,
        label='Weight (kg)',
        widget=forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'min': '0', 'placeholder': 'kg'}),
    )
    diagnosis = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={
            'class': 'form-control',
            'rows': 2,
            'placeholder': 'Optional diagnosis for this visit',
        }),
    )


class FieldSalesPersonForm(forms.ModelForm):
    """Form for adding a field sales person."""

    class Meta:
        model = FieldSalesPerson
        fields = ['name', 'number']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Enter name'}),
            'number': forms.TextInput(attrs={
                'type': 'tel',
                'class': 'form-control',
                'placeholder': 'Enter 10-digit mobile number',
                'inputmode': 'numeric',
                'maxlength': '10',
                'pattern': '[6-9][0-9]{9}',
            }),
        }

    def clean_name(self):
        name = self.cleaned_data['name'].strip()
        if not name:
            raise forms.ValidationError('Name cannot be empty.')
        return name

    def clean_number(self):
        number = self.cleaned_data['number'].strip()
        validate_indian_mobile(number)
        qs = FieldSalesPerson.objects.filter(number=number)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError('A field sales person with this mobile number already exists.')
        return number


class ShopForm(forms.ModelForm):
    """Form for registering a shop that receives stock supplies."""

    class Meta:
        model = Shop
        fields = ['name', 'details']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Enter shop name'}),
            'details': forms.Textarea(attrs={'class': 'form-control', 'rows': 2, 'placeholder': 'Optional shop details'}),
        }

    def clean_name(self):
        name = self.cleaned_data['name'].strip()
        if not name:
            raise forms.ValidationError('Shop name cannot be empty.')
        qs = Shop.objects.filter(name__iexact=name)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError('A shop with this name already exists.')
        return name


class StockSupplyForm(forms.ModelForm):
    """Form for recording stock supply to another shop."""

    class Meta:
        model = StockSupply
        fields = ['shop_name', 'shop_details', 'product', 'stock_required', 'stock_given']
        widgets = {
            'shop_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Enter shop name'}),
            'shop_details': forms.Textarea(attrs={'class': 'form-control', 'rows': 2, 'placeholder': 'Shop details'}),
            'product': forms.Select(attrs={'class': 'form-select'}),
            'stock_required': forms.NumberInput(attrs={'class': 'form-control', 'min': '0'}),
            'stock_given': forms.NumberInput(attrs={'class': 'form-control', 'min': '0'}),
        }


class PaymentForm(forms.ModelForm):
    """Form for recording a bill-wise payment with validated Payment Status."""

    class Meta:
        model = Payment
        fields = ['bill', 'amount', 'status', 'reference']
        widgets = {
            'bill': forms.Select(attrs={'class': 'form-select'}),
            'amount': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'min': '0.01'}),
            'status': forms.Select(attrs={'class': 'form-select'}),
            'reference': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Optional unique reference'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['bill'].queryset = Bill.objects.select_related('customer').all()
        self.fields['bill'].required = True
        self.fields['status'].required = True
        self.fields['status'].initial = Payment.STATUS_PENDING
