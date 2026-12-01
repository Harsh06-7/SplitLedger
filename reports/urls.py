from django.urls import path

from . import views

app_name = 'reports'

urlpatterns = [
    path('groups/<int:group_id>/analytics/', views.monthly_analytics_view, name='monthly_analytics'),
    path('groups/<int:group_id>/export/csv/', views.export_csv_view, name='export_csv'),
    path('groups/<int:group_id>/export/pdf/', views.export_pdf_view, name='export_pdf'),
]
