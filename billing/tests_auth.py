import re
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from .auth_views import SESSION_LAST_SENT_KEY
from .models import PasswordResetOTP

User = get_user_model()


def _extract_otp_from_email():
    """Extract the 6-digit OTP code from the latest sent email in mail.outbox."""
    body = mail.outbox[-1].body
    match = re.search(r'\b(\d{6})\b', body)
    return match.group(1) if match else None


class AuthenticationTests(TestCase):
    def setUp(self):
        cache.clear()
        self.password = 'InitialStrongPass123!'
        self.user = User.objects.create_user(
            username='owner',
            email='owner@example.com',
            password=self.password,
        )

    def test_unauthorized_access_redirects_to_login(self):
        for route in [
            'dashboard', 'products', 'customers', 'billing',
            'stock_details', 'stock_supply', 'field_sales', 'payments',
        ]:
            response = self.client.get(reverse(route))
            self.assertRedirects(response, f"{reverse('login')}?next={reverse(route)}")

    def test_valid_login_and_session_creation(self):
        response = self.client.post(reverse('login'), {
            'username': 'owner',
            'password': self.password,
        })
        self.assertRedirects(response, reverse('dashboard'))
        self.assertIn('_auth_user_id', self.client.session)

    def test_invalid_login_does_not_authenticate(self):
        response = self.client.post(reverse('login'), {
            'username': 'owner',
            'password': 'WrongPassword!',
        })
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_login_rate_limiting(self):
        for _ in range(5):
            self.client.post(reverse('login'), {
                'username': 'owner',
                'password': 'WrongPassword!',
            })
        response = self.client.post(reverse('login'), {
            'username': 'owner',
            'password': self.password,
        })
        self.assertEqual(response.status_code, 429)

    def test_logout_post_clears_session_and_get_not_allowed(self):
        self.client.force_login(self.user)
        get_response = self.client.get(reverse('logout'))
        self.assertEqual(get_response.status_code, 405)

        post_response = self.client.post(reverse('logout'))
        self.assertRedirects(post_response, reverse('login'))
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_login_post_requires_csrf(self):
        csrf_client = Client(enforce_csrf_checks=True)
        response = csrf_client.post(reverse('login'), {
            'username': 'owner',
            'password': self.password,
        })
        self.assertEqual(response.status_code, 403)

    def test_login_prevents_open_redirect(self):
        response = self.client.post(reverse('login'), {
            'username': 'owner',
            'password': self.password,
            'next': 'https://evil.example.com/steal',
        })
        self.assertRedirects(response, reverse('dashboard'))


class EmailOTPRecoveryTests(TestCase):
    def setUp(self):
        cache.clear()
        self.password = 'InitialStrongPass123!'
        self.user = User.objects.create_user(
            username='owner',
            email='owner@example.com',
            password=self.password,
        )
        self.url = reverse('password_reset')

    def _send_otp(self, client=None, email='owner@example.com'):
        c = client or self.client
        with self.captureOnCommitCallbacks(execute=True):
            return c.post(self.url, {'action': 'send_otp', 'email': email})

    def test_otp_generation_and_delivery(self):
        response = self._send_otp()
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Verify OTP')
        self.assertEqual(len(mail.outbox), 1)
        otp_code = _extract_otp_from_email()
        self.assertIsNotNone(otp_code)
        # Ensure OTP is stored hashed, never in plaintext
        otp_record = PasswordResetOTP.objects.get(user=self.user)
        self.assertNotEqual(otp_record.otp_hash, otp_code)

    def test_unknown_email_same_generic_response(self):
        response = self._send_otp(email='unknown@example.com')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'If an account exists with this email')
        self.assertContains(response, 'Verify OTP')
        self.assertEqual(len(mail.outbox), 0)

    def test_correct_otp_verification_reveals_password_form(self):
        self._send_otp()
        otp_code = _extract_otp_from_email()
        response = self.client.post(self.url, {'action': 'verify_otp', 'otp': otp_code})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Change Password')

    def test_incorrect_otp_increments_attempts(self):
        self._send_otp()
        otp_code = _extract_otp_from_email()
        wrong_otp = '000000' if otp_code != '000000' else '999999'
        response = self.client.post(self.url, {'action': 'verify_otp', 'otp': wrong_otp})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Invalid OTP. Please try again.')
        self.assertEqual(PasswordResetOTP.objects.get(user=self.user).attempts, 1)

    def test_max_attempts_invalidates_otp(self):
        self._send_otp()
        otp_code = _extract_otp_from_email()
        wrong_otp = '000000' if otp_code != '000000' else '999999'
        for _ in range(5):
            self.client.post(self.url, {'action': 'verify_otp', 'otp': wrong_otp})
        otp_record = PasswordResetOTP.objects.get(user=self.user)
        self.assertEqual(otp_record.attempts, 5)
        self.assertTrue(otp_record.is_invalidated)

        # Even correct OTP must now fail
        response = self.client.post(self.url, {'action': 'verify_otp', 'otp': otp_code})
        self.assertNotContains(response, 'Change Password')

    def test_expired_otp_is_rejected(self):
        self._send_otp()
        otp_code = _extract_otp_from_email()
        PasswordResetOTP.objects.filter(user=self.user).update(
            expires_at=timezone.now() - timedelta(minutes=1)
        )
        response = self.client.post(self.url, {'action': 'verify_otp', 'otp': otp_code})
        self.assertContains(response, 'OTP expired. Please request a new OTP.')
        self.assertNotContains(response, 'Change Password')

    def test_resend_cooldown_and_previous_otp_invalidation(self):
        self._send_otp()
        first_otp = _extract_otp_from_email()
        first_record = PasswordResetOTP.objects.get(user=self.user)

        # Immediate resend is blocked by 60s cooldown
        blocked = self.client.post(self.url, {'action': 'resend_otp'})
        self.assertContains(blocked, 'Please wait')
        self.assertEqual(len(mail.outbox), 1)

        # Advance cooldown in session
        session = self.client.session
        session[SESSION_LAST_SENT_KEY] -= 61
        session.save()

        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(self.url, {'action': 'resend_otp'})
        self.assertEqual(len(mail.outbox), 2)
        first_record.refresh_from_db()
        self.assertTrue(first_record.is_invalidated)

        # Old OTP is no longer accepted
        response = self.client.post(self.url, {'action': 'verify_otp', 'otp': first_otp})
        self.assertNotContains(response, 'Change Password')

    def test_session_isolation(self):
        self._send_otp()
        otp_code = _extract_otp_from_email()
        other_client = Client()
        response = other_client.post(self.url, {'action': 'verify_otp', 'otp': otp_code})
        self.assertContains(response, 'Invalid or expired OTP')
        self.assertNotContains(response, 'Change Password')

    def test_password_mismatch_does_not_change_password(self):
        self._send_otp()
        otp_code = _extract_otp_from_email()
        self.client.post(self.url, {'action': 'verify_otp', 'otp': otp_code})
        response = self.client.post(self.url, {
            'action': 'change_password',
            'new_password1': 'NewStrongPass456!',
            'new_password2': 'DifferentPass789!',
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'didn’t match')
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(self.password))

    def test_successful_password_change_invalidates_otp_and_sessions(self):
        # Log in on another client to verify active session invalidation
        logged_in_client = Client()
        logged_in_client.force_login(self.user)
        self.assertIn('_auth_user_id', logged_in_client.session)

        self._send_otp()
        otp_code = _extract_otp_from_email()
        self.client.post(self.url, {'action': 'verify_otp', 'otp': otp_code})

        response = self.client.post(self.url, {
            'action': 'change_password',
            'new_password1': 'NewStrongPass456!',
            'new_password2': 'NewStrongPass456!',
        })
        self.assertRedirects(response, reverse('login'))

        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('NewStrongPass456!'))

        # OTP is single-use
        otp_record = PasswordResetOTP.objects.get(user=self.user)
        self.assertTrue(otp_record.is_used)

        # Existing authenticated session must be invalidated
        protected_response = logged_in_client.get(reverse('dashboard'))
        self.assertRedirects(protected_response, f"{reverse('login')}?next={reverse('dashboard')}")

    def test_smtp_failure_invalidates_otp_silently(self):
        with patch('billing.auth_views.send_mail', side_effect=Exception('SMTP secret error')):
            with self.captureOnCommitCallbacks(execute=True):
                response = self.client.post(self.url, {
                    'action': 'send_otp',
                    'email': 'owner@example.com',
                })
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'SMTP secret error')
        otp_record = PasswordResetOTP.objects.get(user=self.user)
        self.assertTrue(otp_record.is_invalidated)

    def test_email_rate_limiting(self):
        for i in range(5):
            session = self.client.session
            session.pop(SESSION_LAST_SENT_KEY, None)
            session.save()
            self._send_otp(email='owner@example.com')

        session = self.client.session
        session.pop(SESSION_LAST_SENT_KEY, None)
        session.save()
        response = self._send_otp(email='owner@example.com')
        self.assertEqual(response.status_code, 429)
