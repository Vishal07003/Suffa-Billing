import secrets
import time
from datetime import timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import SetPasswordForm
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.views import LoginView
from django.contrib.sessions.models import Session
from django.core.cache import cache
from django.core.mail import send_mail
from django.db import OperationalError, transaction
from django.db.models import F
from django.shortcuts import redirect, render
from django.utils import timezone

from .forms import OTPRequestForm, OTPVerifyForm
from .models import PasswordResetOTP

User = get_user_model()

# Rate limiting defaults (per window)
LOGIN_MAX_ATTEMPTS = 5
LOGIN_WINDOW_SECONDS = 300  # 5 minutes
OTP_IP_MAX_ATTEMPTS = 10
OTP_EMAIL_MAX_ATTEMPTS = 5
OTP_WINDOW_SECONDS = 300  # 5 minutes

# Recovery session keys
SESSION_EMAIL_KEY = 'otp_recovery_email'
SESSION_OTP_ID_KEY = 'otp_recovery_id'
SESSION_VERIFIED_KEY = 'otp_recovery_verified'
SESSION_LAST_SENT_KEY = 'otp_last_sent_at'


def _get_client_ip(request):
    """Return the client IP address for rate-limiting keys."""
    forwarded = request.META.get('HTTP_X_FORWARDED_FOR')
    if forwarded:
        return forwarded.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR', 'unknown')


def _is_rate_limited(cache_key, max_attempts):
    return cache.get(cache_key, 0) >= max_attempts


def _record_attempt(cache_key, window_seconds):
    attempts = cache.get(cache_key, 0) + 1
    cache.set(cache_key, attempts, timeout=window_seconds)


def _clear_recovery_session(request):
    for key in (SESSION_EMAIL_KEY, SESSION_OTP_ID_KEY, SESSION_VERIFIED_KEY, SESSION_LAST_SENT_KEY):
        request.session.pop(key, None)


def _ensure_session_key(request):
    """Ensure the Django session exists and is saved before binding an OTP."""
    if not request.session.session_key:
        request.session.create()
    return request.session.session_key


def _invalidate_user_sessions(user):
    """Delete all active authenticated sessions belonging to the given user."""
    user_id_str = str(user.pk)
    for session in Session.objects.filter(expire_date__gte=timezone.now()):
        data = session.get_decoded()
        if str(data.get('_auth_user_id')) == user_id_str:
            session.delete()


def _send_otp_email(recipient_email, otp_code, otp_id):
    """Send OTP email safely after commit; invalidate the OTP if delivery fails."""
    try:
        send_mail(
            subject='Password Recovery OTP - Suffa Billing',
            message=(
                f'Your Suffa Billing password recovery OTP is: {otp_code}\n\n'
                f'This code expires in {PasswordResetOTP.EXPIRY_MINUTES} minutes. '
                'If you did not request this, you can ignore this email.'
            ),
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[recipient_email],
            fail_silently=False,
        )
    except Exception:
        # Never expose SMTP credentials, exception details, or OTP values.
        PasswordResetOTP.objects.filter(pk=otp_id).update(is_invalidated=True)


def _issue_otp_for_user(user, session_key):
    """Invalidate previous active OTPs for the user and create a new hashed OTP."""
    otp_code = f'{secrets.randbelow(1_000_000):06d}'
    expires_at = timezone.now() + timedelta(minutes=PasswordResetOTP.EXPIRY_MINUTES)

    with transaction.atomic():
        PasswordResetOTP.objects.filter(
            user=user,
            is_used=False,
            is_invalidated=False,
        ).update(is_invalidated=True)

        otp_record = PasswordResetOTP.objects.create(
            user=user,
            otp_hash=make_password(otp_code),
            session_key=session_key,
            expires_at=expires_at,
        )

        # Send email only after the transaction commits successfully.
        transaction.on_commit(
            lambda: _send_otp_email(user.email, otp_code, otp_record.pk)
        )

    return otp_record


def _get_cooldown_remaining(request):
    last_sent = request.session.get(SESSION_LAST_SENT_KEY)
    if not last_sent:
        return 0
    elapsed = int(time.time() - last_sent)
    remaining = PasswordResetOTP.RESEND_COOLDOWN_SECONDS - elapsed
    return max(0, remaining)


def _get_active_session_otp(request):
    """Return the active OTP record bound to the current session, or None."""
    otp_id = request.session.get(SESSION_OTP_ID_KEY)
    session_key = request.session.session_key
    if not otp_id or not session_key:
        return None
    return (
        PasswordResetOTP.objects.select_related('user')
        .filter(
            pk=otp_id,
            session_key=session_key,
            is_used=False,
            is_invalidated=False,
        )
        .first()
    )


class RateLimitedLoginView(LoginView):
    """Django built-in LoginView with simple IP-based rate limiting."""

    template_name = 'registration/login.html'
    redirect_authenticated_user = True

    def post(self, request, *args, **kwargs):
        cache_key = f'login_attempts:{_get_client_ip(request)}'
        if _is_rate_limited(cache_key, LOGIN_MAX_ATTEMPTS):
            messages.error(request, 'Too many login attempts. Please try again in a few minutes.')
            return render(
                request,
                self.template_name,
                {'form': self.get_form()},
                status=429,
            )

        response = super().post(request, *args, **kwargs)
        if response.status_code == 302:
            cache.delete(cache_key)
        else:
            _record_attempt(cache_key, LOGIN_WINDOW_SECONDS)
        return response


def forgot_password(request):
    """Single-page 3-state email OTP password recovery view."""
    email_form = OTPRequestForm()
    otp_form = OTPVerifyForm()
    password_form = None
    state = 1
    status_code = 200

    # Determine current state from session
    if request.session.get(SESSION_EMAIL_KEY):
        state = 2
        if request.session.get(SESSION_VERIFIED_KEY):
            active_otp = _get_active_session_otp(request)
            if active_otp and active_otp.is_verified and active_otp.expires_at > timezone.now():
                state = 3
                password_form = SetPasswordForm(user=active_otp.user)
            else:
                _clear_recovery_session(request)
                state = 1

    if request.method == 'POST':
        action = request.POST.get('action', '')
        client_ip = _get_client_ip(request)
        ip_cache_key = f'otp_ip:{client_ip}'

        if action == 'change_email':
            active_otp = _get_active_session_otp(request)
            if active_otp:
                PasswordResetOTP.objects.filter(pk=active_otp.pk).update(is_invalidated=True)
            _clear_recovery_session(request)
            return redirect('password_reset')

        if action in ('send_otp', 'resend_otp'):
            if action == 'send_otp':
                email_form = OTPRequestForm(request.POST)
                if not email_form.is_valid():
                    state = 1
                else:
                    email = email_form.cleaned_data['email']
                    email_cache_key = f'otp_email:{email}'
                    if _is_rate_limited(ip_cache_key, OTP_IP_MAX_ATTEMPTS) or _is_rate_limited(
                        email_cache_key, OTP_EMAIL_MAX_ATTEMPTS
                    ):
                        messages.error(request, 'Too many OTP requests. Please try again later.')
                        status_code = 429
                    elif _get_cooldown_remaining(request) > 0:
                        messages.error(
                            request,
                            f'Please wait {_get_cooldown_remaining(request)} seconds before requesting another OTP.',
                        )
                        state = 2 if request.session.get(SESSION_EMAIL_KEY) else 1
                    else:
                        _record_attempt(ip_cache_key, OTP_WINDOW_SECONDS)
                        _record_attempt(email_cache_key, OTP_WINDOW_SECONDS)
                        session_key = _ensure_session_key(request)
                        try:
                            user = User.objects.filter(email__iexact=email, is_active=True).first()
                            if user:
                                otp_record = _issue_otp_for_user(user, session_key)
                                request.session[SESSION_OTP_ID_KEY] = otp_record.pk
                            else:
                                request.session.pop(SESSION_OTP_ID_KEY, None)
                            request.session[SESSION_EMAIL_KEY] = email
                            request.session[SESSION_VERIFIED_KEY] = False
                            request.session[SESSION_LAST_SENT_KEY] = int(time.time())
                            # Generic message to prevent email enumeration.
                            messages.info(
                                request,
                                'If an account exists with this email, a 6-digit OTP has been sent.',
                            )
                            state = 2
                        except OperationalError:
                            messages.error(request, 'Service is temporarily busy. Please try again.')
                            status_code = 503
            else:
                # resend_otp uses the email already stored in the recovery session
                email = request.session.get(SESSION_EMAIL_KEY)
                if not email:
                    _clear_recovery_session(request)
                    state = 1
                else:
                    email_cache_key = f'otp_email:{email}'
                    if _get_cooldown_remaining(request) > 0:
                        messages.error(
                            request,
                            f'Please wait {_get_cooldown_remaining(request)} seconds before resending OTP.',
                        )
                        state = 2
                    elif _is_rate_limited(ip_cache_key, OTP_IP_MAX_ATTEMPTS) or _is_rate_limited(
                        email_cache_key, OTP_EMAIL_MAX_ATTEMPTS
                    ):
                        messages.error(request, 'Too many OTP requests. Please try again later.')
                        state = 2
                        status_code = 429
                    else:
                        _record_attempt(ip_cache_key, OTP_WINDOW_SECONDS)
                        _record_attempt(email_cache_key, OTP_WINDOW_SECONDS)
                        session_key = _ensure_session_key(request)
                        try:
                            user = User.objects.filter(email__iexact=email, is_active=True).first()
                            if user:
                                otp_record = _issue_otp_for_user(user, session_key)
                                request.session[SESSION_OTP_ID_KEY] = otp_record.pk
                            request.session[SESSION_VERIFIED_KEY] = False
                            request.session[SESSION_LAST_SENT_KEY] = int(time.time())
                            messages.info(
                                request,
                                'If an account exists with this email, a new 6-digit OTP has been sent.',
                            )
                            state = 2
                        except OperationalError:
                            messages.error(request, 'Service is temporarily busy. Please try again.')
                            state = 2
                            status_code = 503

        elif action == 'verify_otp':
            otp_form = OTPVerifyForm(request.POST)
            state = 2
            if otp_form.is_valid():
                entered_otp = otp_form.cleaned_data['otp']
                try:
                    with transaction.atomic():
                        otp_record = _get_active_session_otp(request)
                        if not otp_record:
                            messages.error(request, 'Invalid or expired OTP. Please request a new one.')
                        elif otp_record.expires_at <= timezone.now():
                            PasswordResetOTP.objects.filter(pk=otp_record.pk).update(is_invalidated=True)
                            _clear_recovery_session(request)
                            messages.error(request, 'OTP expired. Please request a new OTP.')
                            state = 1
                        elif otp_record.attempts >= PasswordResetOTP.MAX_ATTEMPTS:
                            PasswordResetOTP.objects.filter(pk=otp_record.pk).update(is_invalidated=True)
                            messages.error(request, 'Maximum verification attempts exceeded. Please request a new OTP.')
                        elif check_password(entered_otp, otp_record.otp_hash):
                            # Conditionally mark verified only if still active and under attempt limit
                            updated = PasswordResetOTP.objects.filter(
                                pk=otp_record.pk,
                                is_used=False,
                                is_invalidated=False,
                                attempts__lt=PasswordResetOTP.MAX_ATTEMPTS,
                            ).update(is_verified=True)
                            if updated:
                                request.session[SESSION_VERIFIED_KEY] = True
                                state = 3
                                password_form = SetPasswordForm(user=otp_record.user)
                            else:
                                messages.error(request, 'Invalid or expired OTP. Please request a new one.')
                        else:
                            # Atomically increment attempts only while below MAX_ATTEMPTS
                            updated = PasswordResetOTP.objects.filter(
                                pk=otp_record.pk,
                                is_used=False,
                                is_invalidated=False,
                                attempts__lt=PasswordResetOTP.MAX_ATTEMPTS,
                            ).update(attempts=F('attempts') + 1)
                            if updated:
                                otp_record.refresh_from_db(fields=['attempts'])
                                remaining = PasswordResetOTP.MAX_ATTEMPTS - otp_record.attempts
                                if remaining <= 0:
                                    PasswordResetOTP.objects.filter(pk=otp_record.pk).update(is_invalidated=True)
                                    messages.error(
                                        request,
                                        'Maximum verification attempts exceeded. Please request a new OTP.',
                                    )
                                else:
                                    messages.error(request, 'Invalid OTP. Please try again.')
                            else:
                                messages.error(
                                    request,
                                    'Maximum verification attempts exceeded. Please request a new OTP.',
                                )
                except OperationalError:
                    messages.error(request, 'Service is temporarily busy. Please try again.')
                    status_code = 503

        elif action == 'change_password':
            active_otp = _get_active_session_otp(request)
            if (
                not request.session.get(SESSION_VERIFIED_KEY)
                or not active_otp
                or not active_otp.is_verified
                or active_otp.expires_at <= timezone.now()
            ):
                _clear_recovery_session(request)
                messages.error(request, 'Recovery session expired. Please start again.')
                state = 1
            else:
                state = 3
                password_form = SetPasswordForm(user=active_otp.user, data=request.POST)
                if password_form.is_valid():
                    try:
                        with transaction.atomic():
                            # Revalidate and consume OTP atomically
                            consumed = PasswordResetOTP.objects.filter(
                                pk=active_otp.pk,
                                session_key=request.session.session_key,
                                is_verified=True,
                                is_used=False,
                                is_invalidated=False,
                                expires_at__gt=timezone.now(),
                            ).update(is_used=True, is_invalidated=True)
                            if not consumed:
                                _clear_recovery_session(request)
                                messages.error(request, 'OTP is no longer valid. Please start again.')
                                return redirect('password_reset')

                            user = active_otp.user
                            user.set_password(password_form.cleaned_data['new_password1'])
                            user.save(update_fields=['password'])

                        _invalidate_user_sessions(user)
                        _clear_recovery_session(request)
                        messages.success(
                            request,
                            'Password changed successfully. Please sign in with your new password.',
                        )
                        return redirect('login')
                    except OperationalError:
                        messages.error(request, 'Service is temporarily busy. Please try again.')
                        status_code = 503

    recovery_email = request.session.get(SESSION_EMAIL_KEY, '')
    if state in (2, 3) and recovery_email and not email_form.is_bound:
        email_form = OTPRequestForm(initial={'email': recovery_email})

    return render(
        request,
        'registration/password_reset_form.html',
        {
            'state': state,
            'email_form': email_form,
            'otp_form': otp_form,
            'password_form': password_form,
            'recovery_email': recovery_email,
            'cooldown_remaining': _get_cooldown_remaining(request),
        },
        status=status_code,
    )
