from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import AuditEvent, Course, Institution, Person, audit

admin.site.site_header = "Newsoft Learn administration"
admin.site.register(Institution)


@admin.register(Person)
class Accounts(UserAdmin):
    fieldsets = UserAdmin.fieldsets + (
        ("Learning access", {"fields": ("institution", "role", "must_change")}),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        (
            "Learning access",
            {"fields": ("first_name", "last_name", "institution", "role")},
        ),
    )
    list_display = [
        "username",
        "first_name",
        "last_name",
        "institution",
        "role",
        "is_active",
        "must_change",
    ]
    list_filter = ["institution", "role", "is_active", "must_change"]
    search_fields = ["username", "first_name", "last_name"]

    def save_model(self, request, obj, form, change):
        # A password issued by an operator is temporary: the person replaces it.
        if not change:
            obj.must_change = True
        super().save_model(request, obj, form, change)
        audit(
            request.user,
            "account_changed" if change else "account_created",
            obj.username,
        )

    def user_change_password(self, request, id, form_url=""):
        response = super().user_change_password(request, id, form_url)
        if request.method == "POST" and response.status_code == 302:
            target = Person.objects.filter(pk=id).exclude(pk=request.user.pk)
            if target.update(must_change=True):
                audit(request.user, "password_reset", target.first().username)
        return response


@admin.register(Course)
class Courses(admin.ModelAdmin):
    list_display = ["code", "title", "institution", "lecturer"]
    readonly_fields = ["institution", "lecturer", "students", "invite"]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(AuditEvent)
class Audit(admin.ModelAdmin):
    list_display = ["when", "action", "actor", "institution", "detail"]
    list_filter = ["action", "institution"]
    date_hierarchy = "when"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
