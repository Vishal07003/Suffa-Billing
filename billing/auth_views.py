from django.conf import settings
from django.contrib import messages
from django.contrib.auth.views import LoginView, PasswordResetView
from django.core.cache import cache
from django.http import HttpResponse
from django.shortcuts import render

# Rate limiting defaults (per client IP per window)
LOGIN_MAX_ATTEMPTS = 5
LOGIN_WINDOW_SECONDS = 300  # 5 minutes
RESET_MAX_ATTEMPTS = 5
RESET_WINDOW_SECONDS = 300  # 5 minutes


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
        # Clear counter on successful redirect (login), otherwise increment.
        if response.status_code == 302:
            cache.delete(cache_key)
        else:
            _record_attempt(cache_key, LOGIN_WINDOW_SECONDS)
        return response


class RateLimitedPasswordResetView(PasswordResetView):
    """Django built-in PasswordResetView with simple IP-based rate limiting."""

    template_name = 'registration/password_reset_form.html'
    email_template_name = 'registration/password_reset_email.html'
    subject_template_name = 'registration/password_reset_subject.txt'

    def post(self, request, *args, **kwargs):
        cache_key = f'reset_attempts:{_get_client_ip(request)}'
        if _is_rate_limited(cache_key, RESET_MAX_ATTEMPTS):
            messages.error(request, 'Too many password reset requests. Please try again later.')
            return HttpResponse('Too many password reset requests. Please try again later.', status=429)

        _record_attempt(cache_key, RESET_WINDOW_SECONDS)
        return super().post(request, *args, **kwargs)

    def form_valid(self, form):
        # Always generate https:// links in production (when DEBUG=False)
        opts = {
            'use_https': not settings.DEBUG or self.request.is_secure(),
            'token_generator': self.token_generator,
            'from_email': self.from_email,
            'email_template_name': self.email_template_name,
            'subject_template_name': self.subject_template_name,
            'request': self.request,
            'html_email_template_name': self.html_email_template_name,
            'extra_email_context': self.extra_email_context,
        }
        form.save(**opts)
        return super(PasswordResetView, self).form_valid(form)
