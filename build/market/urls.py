from django.contrib import admin
from django.urls import path
from . import views

urlpatterns=[
    path("",views.catalog),path("admin/",admin.site.urls),
    path("products/<int:pk>/",views.product),path("orders/<int:pk>/",views.order_detail),
    path("login/",views.action,{"name":"login"}),path("action/<slug:name>/<int:pk>/",views.action),
    path("<slug:section>/",views.dashboard),
]

