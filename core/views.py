# core/views.py
import random
import string
from django.conf import settings
from django.core.mail import send_mail
from django.shortcuts import get_object_or_404
from django.apps import apps
from django.contrib.auth import get_user_model
from django.db import IntegrityError

from rest_framework import generics, permissions, filters, status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.pagination import PageNumberPagination
from rest_framework.generics import GenericAPIView
from rest_framework.permissions import IsAuthenticated

from rest_framework_simplejwt.tokens import RefreshToken

from .models import TechnicianProfile, Product, Rating, Report
from .serializers import (
    TechnicianProfileSerializer, ProductSerializer,
    RatingSerializer, ReportSerializer, UserSerializer
)

User = get_user_model()
USERNAME_FIELD = getattr(User, 'USERNAME_FIELD', 'username')


# -------------------------
# Helpers
# -------------------------
def _sanitize_base(s: str) -> str:
    if not s:
        return ''
    return ''.join(ch if ch.isalnum() or ch in ('_', '-') else '_' for ch in s).lower()


def _make_unique_username(base: str) -> str:
    base_clean = _sanitize_base(base)[:28] or 'user'
    candidate = base_clean
    lookup = {USERNAME_FIELD: candidate} if USERNAME_FIELD else {'username': candidate}
    while User.objects.filter(**lookup).exists():
        suffix = ''.join(random.choices(string.ascii_lowercase + string.digits, k=4))
        candidate = (base_clean[:24] + suffix) if len(base_clean) > 24 else base_clean + suffix
        lookup = {USERNAME_FIELD: candidate} if USERNAME_FIELD else {'username': candidate}
    return candidate


def _model_field_names(model):
    """Return list of concrete field names for a model (exclude relations)."""
    return [f.name for f in model._meta.fields]


def _create_user_flexible(requested_username, email, password, extra_fields=None):
    """
    Create a user in a flexible way that works with many custom user models.
    1) Attempt to call the manager's create_user(**kwargs).
    2) If that fails due to signature mismatch, build the model instance directly,
       call set_password() and save().
    """
    extra_fields = extra_fields or {}
    field_names = _model_field_names(User)

    # Build kwargs only for fields that exist on the model
    kwargs = {}
    if USERNAME_FIELD in field_names:
        kwargs[USERNAME_FIELD] = requested_username
    # include email if model has it
    if 'email' in field_names:
        kwargs['email'] = email
    # include any other extra fields present on model
    for k, v in extra_fields.items():
        if k in field_names:
            kwargs[k] = v

    # Try manager create_user first (preferred)
    try:
        user = User.objects.create_user(**{**kwargs, 'password': password})
        return user
    except TypeError:
        # Manager signature doesn't match. Fall back to direct creation.
        pass
    except Exception:
        # bubble up unique/other exceptions
        raise

    # Direct model instance creation
    try:
        user = User(**kwargs)
        user.set_password(password)
        user.save()
        return user
    except IntegrityError:
        # re-raise for caller to handle duplicates
        raise
    except TypeError as e:
        # last resort: try creating with email only
        try:
            alt_kwargs = {}
            if 'email' in field_names:
                alt_kwargs['email'] = email
            user = User(**alt_kwargs)
            user.set_password(password)
            user.save()
            return user
        except Exception:
            raise e


# -------------------------
# Pagination
# -------------------------
class StandardResultsSetPagination(PageNumberPagination):
    page_size = 12
    page_size_query_param = 'page_size'
    max_page_size = 100


# -------------------------
# Technician list & detail
# -------------------------
class TechnicianListView(generics.ListAPIView):
    queryset = TechnicianProfile.objects.select_related('user').all()
    serializer_class = TechnicianProfileSerializer
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['full_name', 'service', 'exact_location', f'user__{USERNAME_FIELD}']
    ordering_fields = ['experience_years']
    pagination_class = StandardResultsSetPagination


class TechnicianDetailView(generics.RetrieveAPIView):
    queryset = TechnicianProfile.objects.all()
    serializer_class = TechnicianProfileSerializer
    lookup_field = 'pk'


# -------------------------
# Public rating endpoint (public profile + create)
# -------------------------
class PublicRateView(generics.GenericAPIView):
    serializer_class = RatingSerializer
    permission_classes = [permissions.AllowAny]

    def get(self, request, public_id):
        tech = get_object_or_404(TechnicianProfile, public_id=public_id)
        data = TechnicianProfileSerializer(tech, context={'request': request}).data
        return Response(data)

    def post(self, request, public_id):
        tech = get_object_or_404(TechnicianProfile, public_id=public_id)
        payload = request.data.copy()
        payload['technician'] = tech.id
        ser = RatingSerializer(data=payload)
        ser.is_valid(raise_exception=True)
        rating = ser.save()

        # After save signals should update cached stats; refresh and return updated tech info
        try:
            tech.refresh_from_db()
            tech_data = TechnicianProfileSerializer(tech, context={'request': request}).data
        except Exception:
            tech_data = None

        return Response({
            'rating': RatingSerializer(rating).data,
            'technician': tech_data
        }, status=status.HTTP_201_CREATED)


# -------------------------
# Products
# -------------------------
class ProductListCreateView(generics.ListCreateAPIView):
    queryset = Product.objects.all().select_related('owner')
    serializer_class = ProductSerializer
    pagination_class = StandardResultsSetPagination

    def perform_create(self, serializer):
        tech_profile = getattr(self.request.user, 'tech_profile', None)
        if tech_profile:
            serializer.save(owner=tech_profile)
        else:
            serializer.save()


# ProductMine - list products owned by the authenticated technician
class ProductMineListView(generics.ListAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = ProductSerializer
    pagination_class = StandardResultsSetPagination

    def get_queryset(self):
        user = self.request.user
        tech = getattr(user, 'tech_profile', None)
        if not tech:
            return Product.objects.none()
        return Product.objects.filter(owner=tech).order_by('-id')


# -------------------------
# Ratings (list + create)
# -------------------------
class RatingListCreateView(generics.ListCreateAPIView):
    """
    GET  /api/ratings/?technician=<id>   -> list (paginated) ratings, optionally filtered by technician id
    POST /api/ratings/                   -> create rating (allows anonymous/public POST)
    """
    serializer_class = RatingSerializer
    permission_classes = [permissions.AllowAny]
    pagination_class = StandardResultsSetPagination

    def get_queryset(self):
        qs = Rating.objects.all().order_by('-created_at')
        tech = self.request.query_params.get('technician') or self.request.query_params.get('technician_id')
        if tech:
            # try integer id first
            try:
                int_id = int(tech)
                qs = qs.filter(technician__id=int_id)
            except Exception:
                # fallback: maybe public_id or raw value
                if hasattr(Rating._meta.get_field('technician').related_model, 'public_id'):
                    qs = qs.filter(technician__public_id=tech)
                else:
                    # best effort: filter by technician field equality
                    qs = qs.filter(technician=tech)
        return qs

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        rating = serializer.save()

        # Refresh technician and include updated stats
        try:
            tech = rating.technician
            tech.refresh_from_db()
            tech_data = TechnicianProfileSerializer(tech, context={'request': request}).data
        except Exception:
            tech_data = None

        return Response({
            'rating': RatingSerializer(rating).data,
            'technician': tech_data
        }, status=status.HTTP_201_CREATED)


# Ratings for current technician (authenticated)
class TechnicianRatingsList(generics.ListAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = RatingSerializer
    pagination_class = StandardResultsSetPagination

    def get_queryset(self):
        tech = getattr(self.request.user, 'tech_profile', None)
        if not tech:
            return Rating.objects.none()
        return Rating.objects.filter(technician=tech).order_by('-created_at')


# -------------------------
# Reports (and email)
# -------------------------
class ReportCreateView(generics.CreateAPIView):
    serializer_class = ReportSerializer
    permission_classes = [permissions.AllowAny]

    def perform_create(self, serializer):
        report = serializer.save()
        subject = f"New report received for {report.target.full_name}"
        body = (
            f"Reporter: {report.reporter_email}\n"
            f"Target: {report.target.full_name}\n"
            f"Reason: {report.reason}\n"
            f"Profile link: {settings.FRONTEND_URL}/profile/{report.target.id}"
        )
        send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [settings.MANAGEMENT_EMAIL], fail_silently=True)


# -------------------------
# Registration endpoints
# -------------------------
# RegisterTechnicianView (creates user, deactivates, creates profile, emails management)
class RegisterTechnicianView(APIView):
    """
    Register a technician account.

    - Creates a user in a flexible way (uses _create_user_flexible helper).
    - Marks the user as a technician and sets is_active=False (admin approval required).
    - Creates a TechnicianProfile attached to the user.
    - Saves uploaded profile/nin images if provided.
    - Sends a notification email to MANAGEMENT_EMAIL for manual verification.
    - Does NOT return JWT tokens (technicians must be activated by admin first).
    """
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        data = request.data
        email = data.get('email')
        password = data.get('password')

        if not email or not password:
            return Response({"detail": "email and password are required"}, status=status.HTTP_400_BAD_REQUEST)

        # create a username-like value for USERNAME_FIELD if needed
        requested_username = data.get(USERNAME_FIELD)
        if not requested_username:
            local = (email.split('@')[0] if '@' in email else email)
            requested_username = _make_unique_username(local)

        # prevent duplicate by email if your model uses email as unique
        if 'email' in _model_field_names(User) and User.objects.filter(email=email).exists():
            return Response({"detail": "Email exists"}, status=status.HTTP_400_BAD_REQUEST)

        # build extra user fields from allowed keys
        extra_user_fields = {}
        for k in ('first_name', 'last_name', 'is_technician', 'phone_number'):
            if k in _model_field_names(User) and data.get(k) is not None:
                extra_user_fields[k] = data.get(k)

        # create user (flexible helper handles many custom user models)
        try:
            user = _create_user_flexible(requested_username, email, password, extra_user_fields)
        except IntegrityError:
            return Response({"detail": "User with that identifier already exists"}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"detail": f"User creation failed: {str(e)}"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        # mark as technician flag where applicable and deactivate until admin approval
        try:
            if hasattr(user, 'is_technician'):
                user.is_technician = True
            # Deactivate account pending manual approval
            user.is_active = False
            user.save()
        except Exception:
            # best-effort: try to save again or continue
            try:
                user.save()
            except Exception:
                pass

        # Create technician profile (only include fields that exist on the model)
        tech_fields = {
            'user': user,
            'full_name': data.get('full_name', ''),
            'service': data.get('service', ''),
            'experience_years': int(data.get('experience_years') or 0),
            'exact_location': data.get('exact_location', ''),
            'nin': data.get('nin', '')
        }

        # Add optional phone_number if the TechnicianProfile model has that field
        if 'phone_number' in _model_field_names(TechnicianProfile):
            tech_fields['phone_number'] = data.get('phone_number', '')

        # Add date_of_birth if present and the model supports it
        if 'date_of_birth' in _model_field_names(TechnicianProfile) and data.get('date_of_birth'):
            tech_fields['date_of_birth'] = data.get('date_of_birth')

        try:
            tech_profile = TechnicianProfile.objects.create(**tech_fields)
        except Exception as e:
            # If profile creation fails, attempt to delete the user to avoid orphan accounts (best-effort)
            try:
                user.delete()
            except Exception:
                pass
            return Response({"detail": f"Failed to create technician profile: {str(e)}"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        # Save uploaded files if provided
        try:
            if 'profile_image' in request.FILES and hasattr(tech_profile, 'profile_image'):
                tech_profile.profile_image = request.FILES['profile_image']
            if 'nin_image' in request.FILES and hasattr(tech_profile, 'nin_image'):
                tech_profile.nin_image = request.FILES['nin_image']
            # store raw verification payload if provided and the model supports such a field
            if data.get('nin_verification_data') and 'nin_verification_data' in _model_field_names(TechnicianProfile):
                tech_profile.nin_verification_data = data.get('nin_verification_data')
            tech_profile.save()
        except Exception:
            # ignore file save errors for now (log in real app)
            pass

        # Send email to admin/management for manual verification (best-effort)
        try:
            admin_email = getattr(settings, 'MANAGEMENT_EMAIL', None) or getattr(settings, 'DEFAULT_FROM_EMAIL', None)
            subject = f"New Technician Application: {tech_profile.full_name or requested_username}"
            body_lines = [
                "New technician application received.",
                "",
                f"Name: {tech_profile.full_name}",
                f"Profession / Service: {tech_profile.service}",
                f"Date of birth: {data.get('date_of_birth', '')}",
            ]
            if 'phone_number' in _model_field_names(TechnicianProfile):
                body_lines.append(f"Phone number: {getattr(tech_profile, 'phone_number', '')}")
            # include email
            body_lines.append(f"Email: {user.email}")
            body_lines.append("")
            body_lines.append("Please review and activate this account from the admin panel.")
            body = "\n".join(body_lines)

            if admin_email:
                send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [admin_email], fail_silently=True)
        except Exception:
            # swallow mail errors in registration flow; admin will still be able to see pending users in admin UI
            pass

        # Return a neutral response: technician is pending verification and should not receive tokens yet
        return Response({
            "detail": "Technician account created and pending manual verification.",
            "pending_verification": True,
            "user_id": user.id,
            "technician_profile_id": tech_profile.id
        }, status=status.HTTP_201_CREATED)


class RegisterClientView(APIView):
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        data = request.data
        email = data.get('email')
        password = data.get('password')

        if not email or not password:
            return Response({"detail": "email and password are required"}, status=status.HTTP_400_BAD_REQUEST)

        requested_username = data.get(USERNAME_FIELD)
        if not requested_username:
            local = (email.split('@')[0] if '@' in email else email)
            requested_username = _make_unique_username(local)

        if 'email' in _model_field_names(User) and User.objects.filter(email=email).exists():
            return Response({"detail": "Email exists"}, status=status.HTTP_400_BAD_REQUEST)

        try:
            user = _create_user_flexible(requested_username, email, password, {})
        except IntegrityError:
            return Response({"detail": "User with that identifier already exists"}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"detail": f"User creation failed: {str(e)}"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        if hasattr(user, 'is_technician'):
            try:
                user.is_technician = False
                user.save()
            except Exception:
                pass

        refresh = RefreshToken.for_user(user)
        return Response({
            "refresh": str(refresh),
            "access": str(refresh.access_token),
            "user": {
                "id": user.id,
                USERNAME_FIELD: getattr(user, USERNAME_FIELD, None),
                "email": getattr(user, "email", None),
                "is_technician": getattr(user, "is_technician", False)
            }
        }, status=status.HTTP_201_CREATED)


# -------------------------
# /auth/me/ endpoint
# -------------------------
class MeView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        user = request.user
        data = {
            "id": user.id,
            USERNAME_FIELD: getattr(user, USERNAME_FIELD, None),
            "email": getattr(user, "email", None),
            "is_staff": user.is_staff,
            "is_superuser": user.is_superuser,
            "is_technician": getattr(user, "is_technician", False),
        }

        try:
            tech = getattr(user, "tech_profile", None)
            if tech:
                data["tech_profile"] = {
                    "id": tech.id,
                    "full_name": tech.full_name,
                    "service": tech.service,
                    "experience_years": tech.experience_years,
                    "public_id": str(tech.public_id) if getattr(tech, 'public_id', None) else None,
                    "profile_image": request.build_absolute_uri(tech.profile_image.url) if getattr(tech, 'profile_image', None) else None,
                    "average_rating": getattr(tech, 'avg_rating', None),
                    "rating_count": getattr(tech, 'rating_count', 0),
                }
        except Exception:
            pass

        return Response(data)


# -------------------------
# Technician "me" view - return the technician profile for current user
# -------------------------
class TechnicianMeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        tech = getattr(request.user, 'tech_profile', None)
        if not tech:
            return Response({"detail": "Technician profile not found for this user."}, status=404)
        serializer = TechnicianProfileSerializer(tech, context={'request': request})
        return Response(serializer.data)

    def put(self, request):
        tech = getattr(request.user, 'tech_profile', None)
        if not tech:
            return Response({"detail": "Technician profile not found for this user."}, status=404)
        serializer = TechnicianProfileSerializer(tech, data=request.data, partial=True, context={'request': request})
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


# -------------------------
# Bookings - defensive endpoint for technician's bookings
# -------------------------
class BookingsMineListView(GenericAPIView):
    """
    Defensive endpoint to return bookings related to the authenticated technician.
    If a Booking model does not exist, returns an empty paginated response.
    """
    permission_classes = [IsAuthenticated]
    pagination_class = StandardResultsSetPagination

    def get(self, request, *args, **kwargs):
        try:
            Booking = apps.get_model('core', 'Booking')
        except LookupError:
            return Response({
                'count': 0,
                'next': None,
                'previous': None,
                'results': []
            })

        tech = getattr(request.user, 'tech_profile', None)

        candidate_filters = []
        if tech is not None:
            candidate_filters.extend([
                {'technician': tech},
                {'technician_profile': tech},
                {'owner': tech},
                {'provider': tech},
                {'tech': tech},
                {'technician_id': getattr(tech, 'id', None)},
            ])

        candidate_filters.extend([
            {'user': request.user},
            {'client': request.user},
            {'customer': request.user},
        ])

        qs = Booking.objects.none()
        for f in candidate_filters:
            f_clean = {k: v for k, v in f.items() if v is not None}
            if not f_clean:
                continue
            try:
                candidate_qs = Booking.objects.filter(**f_clean).order_by('-id')
                qs = candidate_qs
                break
            except Exception:
                continue

        page = self.paginate_queryset(qs)
        results = []
        if page is not None:
            for obj in page:
                results.append({
                    'id': getattr(obj, 'id', None),
                    'client_name': getattr(obj, 'client_name', None) or getattr(getattr(obj, 'client', None), 'username', None) or getattr(getattr(obj, 'client', None), 'email', None),
                    'status': getattr(obj, 'status', None),
                    'scheduled_for': getattr(obj, 'scheduled_for', None) or getattr(obj, 'date', None),
                })
            return self.get_paginated_response(results)

        for obj in qs:
            results.append({
                'id': getattr(obj, 'id', None),
                'client_name': getattr(obj, 'client_name', None) or getattr(getattr(obj, 'client', None), 'username', None) or getattr(getattr(obj, 'client', None), 'email', None),
                'status': getattr(obj, 'status', None),
                'scheduled_for': getattr(obj, 'scheduled_for', None) or getattr(obj, 'date', None),
            })
        return Response(results, status=status.HTTP_200_OK)
