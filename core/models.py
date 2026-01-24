# core/models.py
import os
import time
import uuid

from django.conf import settings
from django.db import models
from django.utils.text import slugify
from django.dispatch import receiver
from django.db.models.signals import post_save, post_delete
from django.utils import timezone

from django.contrib.auth.base_user import BaseUserManager
from django.contrib.auth.models import AbstractUser


# ---------- small helpers ----------
def _ext(filename):
    """Return the file extension including dot, in lower case."""
    return os.path.splitext(filename)[1].lower()


def product_image_upload_to(instance, filename):
    """Upload path for product images."""
    base_slug = slugify(getattr(instance, 'title', 'product'))[:40] or 'product'
    owner_id = getattr(getattr(instance, 'owner', None), 'id', 'anon')
    ts = int(time.time())
    return f'products/{owner_id}/{ts}-{base_slug}{_ext(filename)}'


def profile_image_upload_to(instance, filename):
    """Upload path for technician/profile images."""
    user = getattr(instance, 'user', None)
    user_id = getattr(user, 'id', 'anon')
    ts = int(time.time())
    return f'profiles/{user_id}/profile-{ts}{_ext(filename)}'


def nin_image_upload_to(instance, filename):
    """Upload path for NIN document images."""
    user = getattr(instance, 'user', None)
    user_id = getattr(user, 'id', 'anon')
    ts = int(time.time())
    return f'profiles/{user_id}/nin-{ts}{_ext(filename)}'


def project_image_upload_to(instance, filename):
    """
    Upload path for project image files. Accepts either:
      - instance is a Project (has owner), or
      - instance is a ProjectImage (has project -> owner)
    Falls back safely if owner not found.
    """
    owner = None
    # If instance is a Project
    if hasattr(instance, 'owner'):
        owner = getattr(instance, 'owner', None)
    # If instance is a ProjectImage that references project
    elif hasattr(instance, 'project'):
        owner = getattr(getattr(instance, 'project', None), 'owner', None)

    owner_id = getattr(getattr(owner, 'user', owner), 'id', getattr(owner, 'id', 'anon')) if owner else 'anon'
    ts = int(time.time())
    title = None
    if hasattr(instance, 'title'):
        title = getattr(instance, 'title')
    elif hasattr(instance, 'project') and getattr(instance, 'project', None):
        title = getattr(getattr(instance, 'project'), 'title', None)
    safe = slugify(title or 'project')[:40] or 'project'
    return f'projects/{owner_id}/{ts}-{safe}{_ext(filename)}'


# -----------------------
# User manager + custom user
# -----------------------
class UserManager(BaseUserManager):
    """
    Minimal custom user manager compatible with migrations that expect
    core.models.UserManager to exist. Provides create_user and create_superuser.
    """
    use_in_migrations = True

    def _create_user(self, email, password, **extra_fields):
        if not email:
            raise ValueError("The given email must be set")
        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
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


class User(AbstractUser):
    """
    Custom user that uses email as the unique identifier.
    """
    username = None
    email = models.EmailField(unique=True)
    is_technician = models.BooleanField(default=False)

    objects = UserManager()

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = []

    def __str__(self):
        return self.email


# -----------------------
# Technician profile
# -----------------------
class TechnicianProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='tech_profile')
    full_name = models.CharField(max_length=255)
    date_of_birth = models.DateField(null=True, blank=True)
    exact_location = models.CharField(max_length=512, blank=True)
    nin = models.CharField(max_length=50, blank=True)
    phone_number = models.CharField(max_length=30, blank=True)

    profile_image = models.ImageField(blank=True, null=True, upload_to=profile_image_upload_to)
    nin_image = models.ImageField(blank=True, null=True, upload_to=nin_image_upload_to)

    service = models.CharField(max_length=255, help_text='Primary service offered', blank=True)
    experience_years = models.PositiveSmallIntegerField(default=0)
    bio = models.TextField(blank=True)

    public_id = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)

    # Cached rating fields — updated by signals for performance
    cached_avg_rating = models.FloatField(null=True, blank=True)
    cached_rating_count = models.PositiveIntegerField(default=0)

    # Verification fields
    is_verified = models.BooleanField(default=False)
    nin_verified_at = models.DateTimeField(null=True, blank=True)
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name='verified_techs'
    )

    created_at = models.DateTimeField(auto_now_add=True)

    def average_rating(self):
        qs = self.ratings.all()
        count = qs.count()
        if count == 0:
            return None
        total = sum(r.rating for r in qs)
        return round(total / count, 2)

    @property
    def avg_rating(self):
        if self.cached_avg_rating is not None:
            return round(self.cached_avg_rating, 2)
        return self.average_rating()

    @property
    def rating_count(self):
        if self.cached_rating_count is not None:
            return int(self.cached_rating_count)
        return self.ratings.count()

    def update_rating_stats(self):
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


# -----------------------
# Product
# -----------------------
class Product(models.Model):
    owner = models.ForeignKey(TechnicianProfile, on_delete=models.CASCADE, related_name='products')
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    image = models.ImageField(blank=True, null=True, upload_to=product_image_upload_to)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.title


# -----------------------
# Ratings
# -----------------------
class Rating(models.Model):
    technician = models.ForeignKey(TechnicianProfile, on_delete=models.CASCADE, related_name='ratings')
    reviewer_name = models.CharField(max_length=255, blank=True)
    reviewer_email = models.EmailField(blank=True)
    rating = models.PositiveSmallIntegerField()
    comment = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.technician} - {self.rating}"


# -----------------------
# Reports
# -----------------------
class Report(models.Model):
    reporter_email = models.EmailField()
    target = models.ForeignKey(TechnicianProfile, on_delete=models.CASCADE)
    reason = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Report by {self.reporter_email} on {self.target}"

# In your models.py - Project model section
class Project(models.Model):
    owner = models.ForeignKey(TechnicianProfile, on_delete=models.CASCADE, related_name='projects')
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    exact_location = models.CharField(max_length=512, blank=True)
    client_name = models.CharField(max_length=255, blank=True)
    client_contact = models.CharField(max_length=128, blank=True)
    public_id = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.title} ({self.owner})"


class ProjectImage(models.Model):
    project = models.ForeignKey('core.Project', on_delete=models.CASCADE, related_name='images')
    image = models.ImageField(upload_to=project_image_upload_to)
    caption = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        title = getattr(self.project, 'title', str(getattr(self.project, 'id', 'unknown')))
        return f"Image for {title}"






@receiver(post_save, sender=Rating)
def _rating_saved(sender, instance, created, **kwargs):
    try:
        tech = instance.technician
        if tech:
            tech.update_rating_stats()
    except Exception:
        pass


@receiver(post_delete, sender=Rating)
def _rating_deleted(sender, instance, **kwargs):
    try:
        tech = instance.technician
        if tech:
            tech.update_rating_stats()
    except Exception:
        pass
