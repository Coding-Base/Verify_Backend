# core/admin.py
from django.contrib import admin
from django.core.mail import send_mail
from django.conf import settings
from django.utils.html import format_html

from .models import User, TechnicianProfile, Product, Rating, Report

# ----------------------------------------------------------------------
# Helper: send activation email (wrapped to tolerate failures)
# ----------------------------------------------------------------------
def _send_activation_email(user):
    try:
        subject = "Your Verify account has been approved ✅"
        body = (
            f"Hello {user.email},\n\n"
            "Congratulations — your technician account has been approved by our team.\n\n"
            f"You can now sign in and configure your profile: {settings.FRONTEND_URL.rstrip('/')}/login\n\n"
            "Best regards,\nThe Verify Team"
        )
        send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [user.email], fail_silently=False)
    except Exception:
        # don't crash admin if mail sending fails; admin can check logs
        # you might want to log.exception(...) here in production
        pass

# ----------------------------------------------------------------------
# User admin
# ----------------------------------------------------------------------
@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    list_display = ('id', 'email', 'is_technician', 'is_active', 'is_staff', 'is_superuser')
    list_filter = ('is_technician', 'is_active', 'is_staff', 'is_superuser')
    search_fields = ('email',)
    readonly_fields = ('id',)
    actions = ('activate_users', 'deactivate_users')

    fieldsets = (
        (None, {'fields': ('email', 'is_active')}),
        ('Permissions', {'fields': ('is_technician', 'is_staff', 'is_superuser', 'groups', 'user_permissions')}),
        ('Important dates', {'fields': ('last_login', 'date_joined')}),
    )

    def activate_users(self, request, queryset):
        activated = 0
        for user in queryset:
            if not user.is_active:
                user.is_active = True
                user.save()
                activated += 1
                # send congratulation email
                _send_activation_email(user)
        self.message_user(request, f"Activated {activated} user(s).")
    activate_users.short_description = "Activate selected users and notify them"

    def deactivate_users(self, request, queryset):
        deactivated = 0
        for user in queryset:
            if user.is_active:
                user.is_active = False
                user.save()
                deactivated += 1
        self.message_user(request, f"Deactivated {deactivated} user(s).")
    deactivate_users.short_description = "Deactivate selected users"

    def save_model(self, request, obj, form, change):
        """
        When saving a User in admin, if we're flipping is_active from False -> True,
        send the activation email.
        """
        # detect old state
        previous_is_active = None
        if obj.pk:
            try:
                previous_is_active = User.objects.get(pk=obj.pk).is_active
            except User.DoesNotExist:
                previous_is_active = None

        super().save_model(request, obj, form, change)

        # If previously inactive and now active, email the user
        if previous_is_active is False and obj.is_active is True:
            _send_activation_email(obj)

# ----------------------------------------------------------------------
# TechnicianProfile admin
# ----------------------------------------------------------------------
@admin.register(TechnicianProfile)
class TechnicianProfileAdmin(admin.ModelAdmin):
    list_display = ('id', 'user_email', 'full_name', 'service', 'experience_years', 'is_active')
    search_fields = ('full_name', 'service', 'user__email')
    list_filter = ('service',)
    actions = ('approve_technicians', 'deactivate_technicians')
    readonly_fields = ('public_id',)

    def user_email(self, obj):
        return obj.user.email
    user_email.short_description = 'Email'
    user_email.admin_order_field = 'user__email'

    def is_active(self, obj):
        return obj.user.is_active
    is_active.boolean = True
    is_active.short_description = 'Account active'

    def approve_technicians(self, request, queryset):
        approved = 0
        for profile in queryset:
            user = profile.user
            if not user.is_active:
                user.is_active = True
                user.save()
                approved += 1
                _send_activation_email(user)
        self.message_user(request, f"Approved {approved} technician(s).")
    approve_technicians.short_description = "Approve selected technicians (activate account)"

    def deactivate_technicians(self, request, queryset):
        count = 0
        for profile in queryset:
            user = profile.user
            if user.is_active:
                user.is_active = False
                user.save()
                count += 1
        self.message_user(request, f"Deactivated {count} technician(s).")
    deactivate_technicians.short_description = "Deactivate selected technicians"

    def save_model(self, request, obj, form, change):
        # If admin edits the profile and the user's is_active flips, we want the email behavior
        previous_active = None
        if obj.user_id:
            try:
                previous_active = User.objects.get(pk=obj.user_id).is_active
            except User.DoesNotExist:
                previous_active = None

        super().save_model(request, obj, form, change)

        # If the admin activated the user by editing the profile and the account moved False->True
        try:
            if previous_active is False and obj.user.is_active is True:
                _send_activation_email(obj.user)
        except Exception:
            pass

# ----------------------------------------------------------------------
# Product / Rating / Report admins (show more fields)
# ----------------------------------------------------------------------
@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ('title', 'owner_link', 'price', 'created_at')
    search_fields = ('title', 'owner__full_name', 'owner__user__email')

    def owner_link(self, obj):
        if obj.owner and obj.owner.user:
            return format_html('<a href="/admin/core/technicianprofile/{}/change/">{}</a>', obj.owner.id, obj.owner.full_name)
        return "-"
    owner_link.short_description = 'Owner'

@admin.register(Rating)
class RatingAdmin(admin.ModelAdmin):
    list_display = ('technician', 'rating', 'reviewer_email', 'created_at')
    search_fields = ('technician__full_name', 'reviewer_email', 'comment')

@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):
    list_display = ('reporter_email', 'target', 'created_at')
    search_fields = ('reporter_email', 'target__full_name', 'reason')
