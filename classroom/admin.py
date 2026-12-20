from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from django.contrib import messages
from django.utils.html import format_html

from .models import (
    AuditEvent,
    Department,
    Faculty,
    Course,
    Institution,
    Invitation,
    Person,
    Resource,
    audit,
    clean_id,
)

admin.site.site_header = "Learn App administration"
admin.site.site_title = "Learn App"
admin.site.index_title = "Institutions, departments, people and invitations"


@admin.register(Institution)
class Institutions(admin.ModelAdmin):
    """Each institution has a 365-day subscription year. With automatic renewal
    on, a new year starts by itself. Switch it off to let the year end."""

    list_display = [
        "name", "kind", "subscription_ends", "days_to_end", "auto_renew", "status",
    ]
    list_filter = ["kind", "auto_renew", "subscription_ends"]
    ordering = ["subscription_ends"]

    @admin.display(description="Days left", ordering="subscription_ends")
    def days_to_end(self, obj):
        return obj.days_left if obj.days_left >= 0 else "Ended"
    actions = ["renew_now"]

    @admin.action(description="Start a new 365-day year from today")
    def renew_now(self, request, queryset):
        from django.utils import timezone
        from .models import YEAR

        today = timezone.localdate()
        for school in queryset:
            school.subscription_started = today
            school.subscription_ends = today + YEAR
            school.renewal_noticed = None
            school.save(
                update_fields=["subscription_started", "subscription_ends", "renewal_noticed"]
            )
            audit(request.user, "subscription_renewed", "%s to %s" % (school, school.subscription_ends))
        messages.success(request, "%d institution(s) renewed for 365 days." % queryset.count())
    search_fields = ["name"]


@admin.register(Resource)
class FreeBooks(admin.ModelAdmin):
    """Free books and collections. Leave Institution empty to show an entry
    to every institution."""

    list_display = ["title", "kind", "subject", "institution", "withdrawn"]
    list_filter = ["kind", "withdrawn", "institution"]
    search_fields = ["title", "author", "subject"]

    def save_model(self, request, obj, form, change):
        if not change:
            obj.added_by = request.user
        super().save_model(request, obj, form, change)
        audit(request.user, "book_changed" if change else "book_added", obj.title)


@admin.register(Person)
class Accounts(UserAdmin):
    fieldsets = UserAdmin.fieldsets + (
        (
            "Learning access",
            {"fields": ("institution", "faculty", "department", "role", "student_id", "level", "activated", "must_change")},
        ),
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


@admin.register(Invitation)
class Invitations(admin.ModelAdmin):
    """Administrators invite lecturers, students and other administrators here."""

    list_display = ["__str__", "role", "institution", "course", "state", "expires"]
    list_filter = ["role", "institution"]
    fields = ["role", "institution", "faculty", "department", "course", "name", "email", "student_id", "level"]
    actions = ["cancel"]

    def has_change_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        from .views import invite_link, send_invitation

        invite, token = Invitation.issue(
            role=obj.role,
            institution=obj.institution,
            faculty=obj.faculty,
            department=obj.department,
            level=obj.level if obj.role == "student" else "",
            course=obj.course,
            name=obj.name,
            email=obj.email,
            student_id=clean_id(obj.student_id) if obj.role == "student" else "",
            created_by=request.user,
        )
        obj.pk = invite.pk
        link = invite_link(request, token)
        sent = send_invitation(invite, link)
        audit(request.user, "invitation_created", invite.role)
        messages.warning(
            request,
            format_html(
                "Copy this private link now. It is shown once, works once and "
                "expires in {} days{}: <strong>{}</strong>",
                Invitation.DAYS,
                ". It was also emailed" if sent else "",
                link,
            ),
        )

    @admin.action(description="Cancel selected invitations")
    def cancel(self, request, queryset):
        queryset.filter(used_at=None).update(revoked=True)


@admin.register(Faculty)
class Faculties(admin.ModelAdmin):
    """Usually added by the institution's own administrator."""

    list_display = ["name", "institution"]
    list_filter = ["institution"]
    search_fields = ["name"]


@admin.register(Department)
class Departments(admin.ModelAdmin):
    """Usually added by the Dean. Invite its Head under Invitations."""

    list_display = ["name", "faculty", "institution"]
    list_filter = ["institution"]
    search_fields = ["name"]
