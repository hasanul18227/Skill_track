from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from .models import (
    User,
    Module,
    Enrollment,
    SkillScore,
    Quiz,
    Task,
    Badge,
    Certificate,
    Feedback,
    Notification,
    Conversation,
    DirectMessage,
)


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    # Based on Django's UserAdmin so passwords are hashed. A plain ModelAdmin would save the typed
    # password as raw text, and that account could never sign in.
    list_display = ("username", "email", "role", "department", "progress_percent", "marks", "milestone_stage", "is_staff")
    list_filter = ("role", "milestone_stage", "department")
    search_fields = ("username", "email", "first_name", "last_name")
    fieldsets = BaseUserAdmin.fieldsets + (
        ("SkillTrack", {"fields": ("role", "department", "manager", "progress_percent", "marks", "milestone_stage")}),
    )


@admin.register(Module)
class ModuleAdmin(admin.ModelAdmin):
    list_display = ("module_id", "title", "category", "level", "deadline", "is_hidden_bonus")
    list_filter = ("level", "category", "is_hidden_bonus")
    search_fields = ("module_id", "title")


@admin.register(Enrollment)
class EnrollmentAdmin(admin.ModelAdmin):
    list_display = ("user", "module", "progress", "quiz_score", "status", "deadline")
    list_filter = ("status",)


@admin.register(SkillScore)
class SkillScoreAdmin(admin.ModelAdmin):
    list_display = ("user", "skill_name", "current_score", "target_score")


@admin.register(Quiz)
class QuizAdmin(admin.ModelAdmin):
    list_display = ("quiz_id", "title", "module", "total_questions", "deadline")


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = ("task_id", "title", "assigned_to", "status", "deadline")
    list_filter = ("status",)


@admin.register(Badge)
class BadgeAdmin(admin.ModelAdmin):
    list_display = ("user", "title", "awarded_at")


@admin.register(Certificate)
class CertificateAdmin(admin.ModelAdmin):
    list_display = ("certificate_id", "user", "module", "verification_status", "issued_at")
    list_filter = ("verification_status",)


@admin.register(Feedback)
class FeedbackAdmin(admin.ModelAdmin):
    list_display = ("user", "module", "rating", "created_at")
    list_filter = ("rating",)


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("user", "type", "is_read", "created_at")
    list_filter = ("type", "is_read")


@admin.register(Conversation)
class ConversationAdmin(admin.ModelAdmin):
    list_display = ("id", "subject", "category", "employee", "manager", "updated_at")
    list_filter = ("category", "updated_at")
    search_fields = ("subject", "employee__username", "manager__username")


@admin.register(DirectMessage)
class DirectMessageAdmin(admin.ModelAdmin):
    list_display = ("id", "conversation", "sender", "is_read", "created_at")
    list_filter = ("is_read", "created_at")
    search_fields = ("body", "sender__username", "conversation__subject")
