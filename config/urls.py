from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path

from billing.auth_views import RateLimitedLoginView, forgot_password

urlpatterns = [
    path('admin/', admin.site.urls),

    # Authentication (single-page Email OTP password recovery)
    path('accounts/login/', RateLimitedLoginView.as_view(), name='login'),
    path('accounts/logout/', auth_views.LogoutView.as_view(), name='logout'),
    path('accounts/forgot-password/', forgot_password, name='password_reset'),

    # Application
    path('', include('billing.urls')),
]
