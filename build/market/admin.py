from django.contrib import admin
from . import models as m

# Read-only operational records. Mutations go through domain services.
class AuditAdmin(admin.ModelAdmin):
    def has_add_permission(self,request):
        return False
    def has_change_permission(self,request,obj=None):
        return False
    def has_delete_permission(self,request,obj=None):
        return False

for model in m.Record.__subclasses__():
    admin.site.register(model,AuditAdmin)

