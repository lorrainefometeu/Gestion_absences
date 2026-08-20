from django.urls import path
from django.contrib.auth.views import LoginView, LogoutView
from . import views

urlpatterns = [
    path('', views.page_accueil, name='page_accueil'),
    path('inscription/', views.inscription, name='inscription'),
    path('connexion/', LoginView.as_view(template_name='absences/connexion.html'), name='connexion'),
    path('deconnexion/', LogoutView.as_view(next_page='connexion'), name='deconnexion'),
    path('accueil/', views.accueil, name='accueil'),
    path('interface_employe/', views.interface_employe, name='interface_employe'),
    path('nouvelle-demande/', views.nouvelle_demande, name='nouvelle_demande'),
    path('historique-demandes/', views.historique_demandes, name='historique_demandes'),
    path('interface_responsable/', views.interface_responsable, name='interface_responsable'),
    path('demande/<int:demande_id>/valider/', views.valider_demande, name='valider_demande'),
    path('demande/<int:demande_id>/refuser/', views.refuser_demande, name='refuser_demande'),
    path('ajouter-reliquat/<str:employe_id>/', views.ajouter_reliquat, name='ajouter_reliquat'),
    path('profil/', views.profil, name='profil'),
    path('statistiques/', views.statistiques_rh, name='statistiques_rh'),
    path('rh/employes/', views.liste_employes_rh, name='liste_employes_rh'),
]