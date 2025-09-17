from django.contrib import admin
from .models import UploadedVideo
from .models import SubscriptionPlan, UserSubscription
from .models import UserProfile

@admin.register(UploadedVideo)
class UploadedVideoAdmin(admin.ModelAdmin):
    list_display = ("id", "title", "processed_video", "uploaded_at")


@admin.register(SubscriptionPlan)
class SubscriptionPlanAdmin(admin.ModelAdmin):
    list_display = ("name", "price", "can_convert_formats", "can_add_effects", "can_download_hd")
    list_filter = ("can_convert_formats", "can_add_effects", "can_download_hd")

@admin.register(UserSubscription)
class UserSubscriptionAdmin(admin.ModelAdmin):
    list_display = ("user", "plan", "start_date", "expiry_date", "is_active")
    list_filter = ("plan",)
    search_fields = ("user__username",)

class UserProfile(admin.ModelAdmin):
    list_display = ("user", "is_premium", "created_at")
    list_filter = ("is_premium", "created_at")
    search_fields = ("user__username", "user__email")
    ordering = ("-created_at",)    