from django.urls import path

from . import views

app_name = 'ledger'

urlpatterns = [
    path('', views.dashboard_view, name='dashboard'),
    path('groups/new/', views.group_create_view, name='group_create'),
    path('groups/<int:group_id>/', views.group_detail_view, name='group_detail'),
    path('groups/<int:group_id>/members/add/', views.add_member_view, name='add_member'),
    path('groups/<int:group_id>/members/<int:user_id>/remove/', views.remove_member_view, name='remove_member'),
    path('groups/<int:group_id>/delete/', views.delete_group_view, name='delete_group'),
    path('groups/<int:group_id>/tasks/add/', views.add_task_view, name='add_task'),
    path('groups/<int:group_id>/tasks/<int:task_id>/toggle/', views.toggle_task_view, name='toggle_task'),
    path('groups/<int:group_id>/tasks/<int:task_id>/delete/', views.delete_task_view, name='delete_task'),
    path('groups/<int:group_id>/expenses/new/', views.add_expense_view, name='add_expense'),
    path('groups/<int:group_id>/expenses/<int:expense_id>/void/', views.void_expense_view, name='void_expense'),
    path('groups/<int:group_id>/settlements/new/', views.add_settlement_view, name='add_settlement'),
    path('groups/<int:group_id>/settlements/<int:settlement_id>/void/', views.void_settlement_view, name='void_settlement'),
]
