from django import forms

from .models import (
    Bill,
    Customer,
    CustomerVisit,
    FieldSalesPerson,
    Payment,
    Product,
    StockSupply,
)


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


class CustomerForm(forms.ModelForm):
    """Form for creating and updating customers."""

    class Meta:
        model = Customer
        fields = ['name', 'number']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Enter customer name'}),
            'number': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Enter phone number'}),
        }

    def clean_name(self):
        name = self.cleaned_data['name'].strip()
        if not name:
            raise forms.ValidationError('Customer name cannot be empty.')
        return name

    def clean_number(self):
        number = self.cleaned_data['number'].strip()
        if not number:
            raise forms.ValidationError('Phone number cannot be empty.')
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
            'number': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Enter phone number'}),
        }

    def clean_name(self):
        name = self.cleaned_data['name'].strip()
        if not name:
            raise forms.ValidationError('Name cannot be empty.')
        return name

    def clean_number(self):
        number = self.cleaned_data['number'].strip()
        if not number:
            raise forms.ValidationError('Phone number cannot be empty.')
        return number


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
    """Form for recording a bill-wise payment. Customer and status are server-derived."""

    class Meta:
        model = Payment
        fields = ['bill', 'amount', 'reference']
        widgets = {
            'bill': forms.Select(attrs={'class': 'form-select'}),
            'amount': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'min': '0.01'}),
            'reference': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Optional unique reference'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['bill'].queryset = Bill.objects.select_related('customer').all()
        self.fields['bill'].required = True
