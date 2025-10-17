from django.urls import path
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView
from . import views
from .views import MeView
from core.views import BookingsMineListView,RatingListCreateView
from core.views import (
    TechnicianListView, TechnicianDetailView, PublicRateView,
    RatingListCreateView, ProductListCreateView, ReportCreateView,
    RegisterTechnicianView, RegisterClientView, MeView,

    TechnicianMeView, TechnicianRatingsList, ProductMineListView
)

urlpatterns = [
    path('auth/token/', TokenObtainPairView.as_view(), name='token_obtain_pair'),
    path('auth/token/refresh/', TokenRefreshView.as_view(), name='token_refresh'),
    path('auth/me/', MeView.as_view(), name='auth-me'),
    path('auth/register/technician/', views.RegisterTechnicianView.as_view(), name='register_technician'),
    path('auth/register/client/', views.RegisterClientView.as_view(), name='register_client'),
    path('bookings/mine/', BookingsMineListView.as_view(), name='bookings_mine'),
    path('technicians/', views.TechnicianListView.as_view(), name='technician_list'),
    path('technicians/<int:pk>/', views.TechnicianDetailView.as_view(), name='technician_detail'),

    # public rating link endpoint (by public_id)
    path('technicians/public/<uuid:public_id>/', views.PublicRateView.as_view(), name='public_rate'),
    path('technicians/me/', TechnicianMeView.as_view(), name='technician_me'),
    path('technicians/me/ratings/', TechnicianRatingsList.as_view(), name='technician_ratings'),

    path('ratings/', views.RatingListCreateView.as_view(), name='rating_create'),
    path('products/', views.ProductListCreateView.as_view(), name='product_list_create'),
    path('reports/', views.ReportCreateView.as_view(), name='report_create'),
    
    path('products/mine/', ProductMineListView.as_view(), name='product_mine'),
    path('reports/', ReportCreateView.as_view(), name='report_create'),
]

