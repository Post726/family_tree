from django.urls import path
from . import views

urlpatterns = [
    path('', views.people, name='people'),
    path('tree/', views.family_tree, name='tree'),
    path('tree/data/', views.family_tree_data, name='tree_data'),
    path('tree/my-person/', views.link_person, name='link_person'),
    path('register/', views.register, name='register'),
    path('people/new/', views.edit_person, name='person_new'),
    path('people/<int:pk>/', views.person, name='person'),
    path('people/<int:pk>/edit/', views.edit_person, name='person_edit'),
    path('people/<int:pk>/delete/', views.delete_person, name='person_delete'),
    path('people/<int:pk>/photos/', views.upload_photo, name='photo_upload'),
    path('photos/<uuid:key>/', views.photo_file, name='photo_file'),
    path('photos/<uuid:key>/thumbnail/', views.photo_file, {'thumbnail': True}, name='photo_thumbnail'),
    path('photos/<uuid:key>/crop/', views.crop_photo, name='photo_crop'),
    path('photos/<uuid:key>/primary/', views.primary_photo, name='photo_primary'),
    path('photos/<uuid:key>/delete/', views.delete_photo, name='photo_delete'),
    path('relationships/', views.relationships, name='relationships'),
    path('relationships/<str:kind>/new/', views.edit_relationship, name='relationship_new'),
    path('relationships/<str:kind>/<int:pk>/edit/', views.edit_relationship, name='relationship_edit'),
    path('relationships/<str:kind>/<int:pk>/delete/', views.delete_relationship, name='relationship_delete'),
]
