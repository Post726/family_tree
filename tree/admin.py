from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.models import User
from django.contrib.sessions.models import Session
from .models import Person, PersonAlias, Parentage, Partnership

@admin.action(description='Revoke all sessions for selected users')
def revoke_sessions(modeladmin, request, queryset):
    ids = {str(pk) for pk in queryset.values_list('pk', flat=True)}
    for session in Session.objects.iterator():
        if session.get_decoded().get('_auth_user_id') in ids: session.delete()

admin.site.unregister(User)
@admin.register(User)
class FamilyUserAdmin(UserAdmin):
    actions = [revoke_sessions]
    list_display = ('username', 'is_active', 'is_staff', 'date_joined')

class PersonAliasInline(admin.TabularInline):
    model = PersonAlias
    extra = 1

@admin.register(Person)
class PersonAdmin(admin.ModelAdmin):
    inlines = [PersonAliasInline]

admin.site.register([Parentage, Partnership])
