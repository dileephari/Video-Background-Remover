from django.db import models

from django.contrib.auth.models import User

class UploadedVideo(models.Model):
    title = models.CharField(max_length=200)
    processed_video = models.FileField(upload_to="processed/")
    uploaded_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.title



class SubscriptionPlan(models.Model):
    name = models.CharField(max_length=50)  # Free, Premium, Pro
    description = models.TextField(blank=True)
    price = models.DecimalField(max_digits=6, decimal_places=2, default=0.0)
    can_convert_formats = models.BooleanField(default=False)   # mp4, avi, webm etc.
    can_add_effects = models.BooleanField(default=False)       # blur, timestamp, filters
    can_download_hd = models.BooleanField(default=False)       # 1080p/4k

    def __str__(self):
        return self.name


class UserSubscription(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    plan = models.ForeignKey(SubscriptionPlan, on_delete=models.SET_NULL, null=True)
    start_date = models.DateTimeField(auto_now_add=True)
    expiry_date = models.DateTimeField(null=True, blank=True)

    def is_active(self):
        from django.utils import timezone
        return self.expiry_date is None or self.expiry_date > timezone.now()

    def __str__(self):
        return f"{self.user.username} - {self.plan.name if self.plan else 'No Plan'}"
    

class UserProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    is_premium = models.BooleanField(default=False)

    def __str__(self):
        return self.user.username    
    