from django.urls import path
from django.views.generic import RedirectView

from . import views

urlpatterns = [
    path("", views.index, name="index"),
    path(
        "gestao/",
        RedirectView.as_view(pattern_name="admin:index", permanent=False),
        name="gestao",
    ),
]
