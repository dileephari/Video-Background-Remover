
from django.urls import path
from .views import logout_view
from .import views

urlpatterns = [
    path('', views.home, name='home'),
    path('business', views.business, name='business'),
    path('register/', views.register,name='register'),
    path('login', views.login_user, name='login'),
    path("upload_rvm/", views.upload_and_process, name="upload_rvm"),
    path('processed/<str:filename>/', views.processed_video, name="processed_video"),
    path('progress/', views.get_progress, name="get_progress"),
    path('upload_image/', views.upload_image, name='upload_image'),
    path('processed/<str:filename>/', views.processed_image, name='processed_image'),
    path('logout/', logout_view, name='logout'),
    path("upgrade_to_premium/", views.upgrade_to_premium, name="upgrade_to_premium"),
    path('pay/', views.payment, name='payment'),
    
    
]
