from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path

from billing.auth_views import RateLimitedLoginView, RateLimitedPasswordResetView

urlpatterns = [
    path('admin/', admin.site.urls),

    # Authentication
    path('accounts/login/', RateLimitedLoginView.as_view(), name='login'),
    path('accounts/logout/', auth_views.LogoutView.as_view(), name='logout'),
    path(
        'accounts/password-reset/',
        RateLimitedPasswordResetView.as_view(),
        name='password_reset',
    ),
    path(
        'accounts/password-reset/done/',
        auth_views.PasswordResetDoneView.as_view(
            template_name='registration/password_reset_done.html'
        ),
        name='password_reset_done',
    ),
    path(
        'accounts/reset/<uidb64>/<token>/',
        auth_views.PasswordResetConfirmView.as_view(
            template_name='registration/password_reset_confirm.html'
        ),
        name='password_reset_confirm',
    ),
    path(
        'accounts/reset/done/',
        auth_views.PasswordResetCompleteView.as_view(
            template_name='registration/password_reset_complete.html'
        ),
        name='password_reset_complete',
    ),

    # Application
    path('', include('billing.urls')),
]
