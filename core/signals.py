# core/signals.py
from django.db.models.signals import pre_save, post_save
from django.dispatch import receiver
from django.conf import settings
from django.core.mail import send_mail
from django.contrib.auth import get_user_model

User = get_user_model()

@receiver(pre_save, sender=User)
def _capture_prev_active(sender, instance, **kwargs):
    """
    Save previous value of is_active to the instance so post_save can compare.
    """
    if not instance.pk:
        instance._was_active = False
        return
    try:
        prev = sender.objects.get(pk=instance.pk)
        instance._was_active = bool(getattr(prev, 'is_active', False))
    except sender.DoesNotExist:
        instance._was_active = False

@receiver(post_save, sender=User)
def send_approval_email_on_activation(sender, instance, created, **kwargs):
    """
    When a technician account is activated (is_active goes False->True), notify the user.
    """
    # only act when not created (activation of existing account)
    was_active = getattr(instance, '_was_active', False)
    is_tech = getattr(instance, 'is_technician', False)
    if is_tech and not was_active and instance.is_active:
        try:
            login_link = f"{getattr(settings, 'FRONTEND_URL', 'http://localhost:5173')}/login"
            subject = "Your Verify account has been approved"
            body = (
                f"Congratulations {getattr(instance, 'email', '')},\n\n"
                "Your account has been verified and approved by our team. "
                "You can now login to your dashboard and complete your profile.\n\n"
                f"Login here: {login_link}\n\n"
                "— Verify Team"
            )
            send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [instance.email], fail_silently=True)
        except Exception:
            # log in real app
            pass
