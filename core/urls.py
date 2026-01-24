# core/urls.py
from django.urls import path
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView
from . import views

urlpatterns = [
    path('auth/token/', TokenObtainPairView.as_view(), name='token_obtain_pair'),
    path('auth/token/refresh/', TokenRefreshView.as_view(), name='token_refresh'),
    path('auth/me/', views.MeView.as_view(), name='auth-me'),
    path('auth/register/technician/', views.RegisterTechnicianView.as_view(), name='register_technician'),
    path('auth/register/client/', views.RegisterClientView.as_view(), name='register_client'),

    # bookings
    path('bookings/mine/', views.BookingsMineListView.as_view(), name='bookings_mine'),

    # technicians list/detail/public rate and me
    path('technicians/', views.TechnicianListView.as_view(), name='technician_list'),
    path('technicians/<int:pk>/', views.TechnicianDetailView.as_view(), name='technician_detail'),
    path('technicians/public/<uuid:public_id>/', views.PublicRateView.as_view(), name='public_rate'),
    path('technicians/me/', views.TechnicianMeView.as_view(), name='technician_me'),
    path('technicians/me/ratings/', views.TechnicianRatingsList.as_view(), name='technician_ratings'),

    # technician verification (new)
    path('technicians/verify-nin/', views.TechnicianVerifyNINView.as_view(), name='technician_verify_nin'),

    # ratings / products / reports
    path('ratings/', views.RatingListCreateView.as_view(), name='rating_create'),
    path('products/', views.ProductListCreateView.as_view(), name='product_list_create'),
    path('reports/', views.ReportCreateView.as_view(), name='report_create'),
    path('products/mine/', views.ProductMineListView.as_view(), name='product_mine'),

    # projects (new)
    
    path('projects/', views.ProjectListCreateView.as_view(), name='projects_list_create'),
    path('projects/mine/', views.ProjectMineListView.as_view(), name='projects_mine'),
    path('projects/public/<uuid:public_id>/', views.ProjectPublicDetailView.as_view(), name='project_public_detail'),
    path('projects/', views.ProjectListCreateView.as_view(), name='projects_list_create'),
    path('projects/mine/', views.ProjectMineListView.as_view(), name='project_mine'),
    
]
