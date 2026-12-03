from django.contrib.auth import views as auth_views
from django.urls import path, reverse_lazy

from . import manage_views, views

urlpatterns = [
    path('', views.home, name='home'),
    path('login/', views.login_view, name='login'),
    path('signup/', views.signup_view, name='signup'),
    path('signup/verify/', views.signup_verify, name='signup_verify'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
    path('password-change/', views.change_password, name='password_change'),
    path('delete-account/', views.delete_account, name='delete_account'),

    # Staff-only admin area
    path('manage/', manage_views.dashboard, name='admin_dashboard'),
    path('manage/login/', manage_views.admin_login, name='admin_login'),
    path('manage/logout/', manage_views.admin_logout, name='admin_logout'),
    path('manage/users/', manage_views.user_list, name='user_list'),
    path('manage/users/<int:pk>/toggle/', manage_views.user_toggle, name='user_toggle'),
    path('manage/users/<int:pk>/delete/', manage_views.user_delete, name='user_delete'),
    path('manage/tips/', manage_views.tip_list, name='tip_list'),
    path('manage/tips/add/', manage_views.tip_add, name='tip_add'),
    path('manage/tips/<int:pk>/edit/', manage_views.tip_edit, name='tip_edit'),
    path('manage/tips/<int:pk>/toggle/', manage_views.tip_toggle, name='tip_toggle'),
    path('manage/tips/<int:pk>/delete/', manage_views.tip_delete, name='tip_delete'),
    path('manage/packing/', manage_views.pack_list, name='pack_list'),
    path('manage/packing/add/', manage_views.pack_add, name='pack_add'),
    path('manage/packing/<int:pk>/edit/', manage_views.pack_edit, name='pack_edit'),
    path('manage/packing/<int:pk>/toggle/', manage_views.pack_toggle, name='pack_toggle'),
    path('manage/packing/<int:pk>/delete/', manage_views.pack_delete, name='pack_delete'),
    path('manage/reports/', manage_views.reports, name='admin_reports'),
    path('manage/reports/users.csv', manage_views.reports_users_csv, name='admin_reports_csv'),
    path('manage/settings/', manage_views.admin_settings, name='admin_settings'),
    path('manage/destinations/', manage_views.destination_list, name='dest_list'),
    path('manage/destinations/add/', manage_views.destination_add, name='dest_add'),
    path('manage/destinations/<int:pk>/edit/', manage_views.destination_edit, name='dest_edit'),
    path('manage/destinations/<int:pk>/toggle/', manage_views.destination_toggle, name='dest_toggle'),
    path('manage/destinations/<int:pk>/delete/', manage_views.destination_delete, name='dest_delete'),

    # JSON API used by the app screens
    path('api/trips/', views.trips_api, name='trips_api'),
    path('api/trips/<int:pk>/delete/', views.trip_delete, name='trip_delete'),
    path('api/profile/', views.profile_api, name='profile_api'),
    path('api/trips/<int:pk>/', views.trip_detail, name='trip_detail'),
    path('api/trips/<int:pk>/update/', views.trip_update, name='trip_update'),
    path('api/trips/<int:pk>/weather/', views.trip_weather, name='trip_weather'),
    path('api/trips/<int:pk>/<slug:kind>/', views.child_create, name='child_create'),
    path('api/trips/<int:pk>/<slug:kind>/<int:obj>/', views.child_update, name='child_update'),
    path('api/trips/<int:pk>/<slug:kind>/<int:obj>/delete/', views.child_delete, name='child_delete'),
    path('api/saved/', views.saved_api, name='saved_api'),
    path('api/places/<str:key>/', views.place_info_api, name='place_info_api'),
    path('api/rentals/<str:key>/', views.rentals_api, name='rentals_api'),
    path('trips/<int:pk>/print/', views.trip_print, name='trip_print'),

    # Forgot password: Django's built-in views, our own templates
    path('password-reset/', auth_views.PasswordResetView.as_view(
        template_name='core/password_reset.html',
        email_template_name='core/password_reset_email.txt',
        subject_template_name='core/password_reset_subject.txt',
        success_url=reverse_lazy('password_reset_done')), name='password_reset'),
    path('password-reset/sent/', auth_views.PasswordResetDoneView.as_view(
        template_name='core/password_reset_done.html'), name='password_reset_done'),
    path('reset/<uidb64>/<token>/', auth_views.PasswordResetConfirmView.as_view(
        template_name='core/password_reset_confirm.html',
        success_url=reverse_lazy('password_reset_complete')), name='password_reset_confirm'),
    path('reset/done/', auth_views.PasswordResetCompleteView.as_view(
        template_name='core/password_reset_complete.html'), name='password_reset_complete'),
]
