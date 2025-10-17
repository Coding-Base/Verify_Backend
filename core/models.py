# core/models.py
import os
import time
import uuid

from django.conf import settings
from django.db import models
from django.utils.text import slugify
from django.dispatch import receiver
from django.db.models.signals import post_save, post_delete

def _ext(filename):
    return os.path.splitext(filename)[1].lower()  # includes dot, e.g. '.jpg'

def product_image_upload_to(instance, filename):
    base_slug = slugify(getattr(instance, 'title', 'product'))[:40] or 'product'
    owner_id = getattr(instance.owner, 'id', 'anon') if getattr(instance, 'owner', None) else 'anon'
    ts = int(time.time())
    return f'products/{owner_id}/{ts}-{base_slug}{_ext(filename)}'

def profile_image_upload_to(instance, filename):
    user = getattr(instance, 'user', None)
    user_id = user.id if user else 'anon'
    ts = int(time.time())
    return f'profiles/{user_id}/profile-{ts}{_ext(filename)}'

def nin_image_upload_to(instance, filename):
    user = getattr(instance, 'user', None)
    user_id = user.id if user else 'anon'
    ts = int(time.time())
    return f'profiles/{user_id}/nin-{ts}{_ext(filename)}'


# core/models.py (add this near the top)

from django.contrib.auth.base_user import BaseUserManager

class UserManager(BaseUserManager):
    """
    Minimal custom user manager compatible with migrations that expect
    core.models.UserManager to exist. Provides create_user and create_superuser.
    """
    use_in_migrations = True

    def _create_user(self, email, password, **extra_fields):
        """
        Create and save a user with the given email and password.
        We normalize email and set password correctly.
        """
        if not email:
            raise ValueError("The given email must be set")
        email = self.normalize_email(email)
        # Delay import of model if needed: self.model is available here.
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        # is_active default is left to the model's default
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_active", True)

        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser must have is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser must have is_superuser=True.")

        return self._create_user(email, password, **extra_fields)


from django.contrib.auth.models import AbstractUser

class User(AbstractUser):
    # Use email as unique login (you already had this)
    username = None
    email = models.EmailField(unique=True)
    is_technician = models.BooleanField(default=False)

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = []

    def __str__(self):
        return self.email


class TechnicianProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='tech_profile')
    full_name = models.CharField(max_length=255)
    date_of_birth = models.DateField(null=True, blank=True)
    exact_location = models.CharField(max_length=512, blank=True)
    nin = models.CharField(max_length=50, blank=True)

    # optional phone number - good to have
    phone_number = models.CharField(max_length=30, blank=True)

    profile_image = models.ImageField(blank=True, null=True, upload_to=profile_image_upload_to)
    nin_image = models.ImageField(blank=True, null=True, upload_to=nin_image_upload_to)

    service = models.CharField(max_length=255, help_text='Primary service offered')
    experience_years = models.PositiveSmallIntegerField(default=0)
    bio = models.TextField(blank=True)

    public_id = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)

    # Cached rating fields — updated by signals for performance
    cached_avg_rating = models.FloatField(null=True, blank=True)
    cached_rating_count = models.PositiveIntegerField(default=0)

    created_at = models.DateTimeField(auto_now_add=True)

    def average_rating(self):
        """
        Compute the average rating on the fly from related Rating objects.
        Used as fallback if cached values are not present.
        """
        qs = self.ratings.all()
        count = qs.count()
        if count == 0:
            return None
        total = sum(r.rating for r in qs)
        return round(total / count, 2)

    @property
    def avg_rating(self):
        """
        Preferred public property used in serializers / views.
        Returns cached value if present; falls back to computing live.
        """
        if self.cached_avg_rating is not None:
            return round(self.cached_avg_rating, 2)
        return self.average_rating()

    @property
    def rating_count(self):
        if self.cached_rating_count is not None:
            return int(self.cached_rating_count)
        return self.ratings.count()

    def update_rating_stats(self):
        """
        Recalculate and persist cached_avg_rating and cached_rating_count.
        Call this after rating create/update/delete (signals do that).
        """
        qs = self.ratings.all()
        count = qs.count()
        if count == 0:
            self.cached_avg_rating = None
            self.cached_rating_count = 0
            self.save(update_fields=['cached_avg_rating', 'cached_rating_count'])
            return
        total = sum(r.rating for r in qs)
        avg = round(total / count, 2)
        self.cached_avg_rating = avg
        self.cached_rating_count = count
        self.save(update_fields=['cached_avg_rating', 'cached_rating_count'])

    def __str__(self):
        return f"{self.full_name} ({self.service})"


class Product(models.Model):
    owner = models.ForeignKey(TechnicianProfile, on_delete=models.CASCADE, related_name='products')
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    image = models.ImageField(blank=True, null=True, upload_to=product_image_upload_to)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.title


class Rating(models.Model):
    technician = models.ForeignKey(TechnicianProfile, on_delete=models.CASCADE, related_name='ratings')
    reviewer_name = models.CharField(max_length=255, blank=True)
    reviewer_email = models.EmailField(blank=True)
    rating = models.PositiveSmallIntegerField()
    comment = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.technician} - {self.rating}"


class Report(models.Model):
    reporter_email = models.EmailField()
    target = models.ForeignKey(TechnicianProfile, on_delete=models.CASCADE)
    reason = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Report by {self.reporter_email} on {self.target}"


# -------------------------
# Signals to keep stats up-to-date
# -------------------------
@receiver(post_save, sender=Rating)
def _rating_saved(sender, instance, created, **kwargs):
    """
    When a rating is created or updated, recalculate the technician's cached stats.
    """
    try:
        tech = instance.technician
        if tech:
            tech.update_rating_stats()
    except Exception:
        # don't break app if stats update fails
        pass


@receiver(post_delete, sender=Rating)
def _rating_deleted(sender, instance, **kwargs):
    """
    Recalculate after a rating is deleted.
    """
    try:
        tech = instance.technician
        if tech:
            tech.update_rating_stats()
    except Exception:
        pass
