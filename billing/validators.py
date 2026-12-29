import re

from django.core.exceptions import ValidationError

INDIAN_MOBILE_REGEX = re.compile(r'^[6-9]\d{9}$')


def validate_indian_mobile(value):
    """Validate that a mobile number is exactly 10 digits starting with 6–9."""
    if not value or not INDIAN_MOBILE_REGEX.match(value):
        raise ValidationError(
            'Enter a valid 10-digit Indian mobile number starting with 6, 7, 8, or 9.'
        )
    return value
