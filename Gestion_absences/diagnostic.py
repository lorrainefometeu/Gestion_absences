from absences.models import Employe, Responsable, DemandeAbsence, Solde, EtapeValidation
from django.contrib.auth.models import User
from django.utils import timezone

print("=" * 60)
print("DIAGNOSTIC COMPLET - GESTION DES ABSENCES")
print("=" * 60)

erreurs = 0

print("\n[1] Verification des champs 'sexe'...")
for e in Employe.objects.all():
    if e.sexe not in ('M', 'F'):
        print(f"  ERREUR - Employe {e.matricule} ({e.nom} {e.prenom}) : sexe={e.sexe!r}")
        erreurs += 1

for r in Responsable.objects.all():
    if r.sexe not in ('M', 'F'):
        print(f"  ERREUR - Responsable {r.matricule} ({r.nom} {r.prenom}) : sexe={r.sexe!r}")
        erreurs += 1

print("\n[2] Verification des departements...")
for e in Employe.objects.all():
    if not e.departement:
        print(f"  ERREUR - Employe {e.matricule} ({e.nom} {e.prenom}) : departement vide")
        erreurs += 1

for r in Responsable.objects.all():
    if not r.departement:
        print(f"  ERREUR - Responsable {r.matricule} ({r.nom} {r.prenom}) : departement vide")
        erreurs += 1

print("\n[3] Verification de la hierarchie des responsables...")
dg_existants = Responsable.objects.filter(niveau='dg')
if dg_existants.count() == 0:
    print("  ATTENTION - Aucun DG n'existe dans le systeme.")
    erreurs += 1
elif dg_existants.count() > 1:
    print(f"  ERREUR - Plusieurs DG existent ({dg_existants.count()}), il ne devrait y en avoir qu'un.")
    erreurs += 1

for r in Responsable.objects.exclude(niveau='dg'):
    if r.niveau == 'directeur':
        if not Responsable.objects.filter(niveau='dg').exists():
            print(f"  ATTENTION - Directeur {r} n'a pas de DG au-dessus (aucun DG cree).")
            erreurs += 1
    elif r.niveau == 'chef_service':
        directeur = Responsable.objects.filter(niveau='directeur', departement__iexact=r.departement).first()
        if not directeur:
            print(f"  ATTENTION - Chef de service {r} (dep. {r.departement}) n'a pas de directeur assigne dans son departement.")
            erreurs += 1

print("\n[4] Verification des rattachements employe -> chef de service...")
for e in Employe.objects.all():
    if not hasattr(e.user, 'responsable'):
        if e.responsable is None:
            chef = Responsable.objects.filter(niveau='chef_service', departement__iexact=e.departement).first()
            if chef is None:
                directeur = Responsable.objects.filter(niveau='directeur', departement__iexact=e.departement).first()
                if directeur is None:
                    print(f"  ATTENTION - Employe {e.matricule} ({e.nom} {e.prenom}, dep. {e.departement}) : aucun chef de service NI directeur trouve pour son departement.")
                    erreurs += 1

print("\n[5] Verification des comptes orphelins (sans profil Employe ni Responsable)...")
for u in User.objects.filter(is_superuser=False):
    a_employe = hasattr(u, 'employe')
    a_responsable = hasattr(u, 'responsable')
    if not a_employe and not a_responsable:
        print(f"  ERREUR - User '{u.username}' n'a ni profil Employe ni profil Responsable.")
        erreurs += 1

print("\n[6] Verification que chaque Responsable a un profil Employe...")
for r in Responsable.objects.all():
    if not hasattr(r.user, 'employe'):
        print(f"  ERREUR - Responsable {r.matricule} ({r.nom} {r.prenom}) n'a pas de profil Employe -- il ne pourra pas soumettre de demande.")
        erreurs += 1

print("\n[7] Verification des demandes en attente sans valideur...")
demandes_bloquees = DemandeAbsence.objects.filter(statut='en_attente', valideur__isnull=True)
for d in demandes_bloquees:
    print(f"  ERREUR - Demande #{d.numeroDemande} ({d.employe}) est en attente mais n'a pas de valideur -- bloquee.")
    erreurs += 1

print("\n[8] Verification des soldes pour l'annee en cours...")
annee = timezone.now().year
for e in Employe.objects.all():
    if not Solde.objects.filter(employe=e, annee=annee).exists():
        print(f"  ATTENTION - Employe {e.matricule} ({e.nom} {e.prenom}) n'a pas de solde pour {annee}.")
        erreurs += 1

print("\n[9] Verification des soldes negatifs...")
for s in Solde.objects.filter(reste__lt=0):
    print(f"  ATTENTION - {s} : solde negatif ({s.reste} jours).")
    erreurs += 1

print("\n[10] Verification des emails...")
for e in Employe.objects.all():
    if not e.email:
        print(f"  ERREUR - Employe {e.matricule} ({e.nom} {e.prenom}) : email vide.")
        erreurs += 1

for r in Responsable.objects.all():
    if not r.email:
        print(f"  ERREUR - Responsable {r.matricule} ({r.nom} {r.prenom}) : email vide.")
        erreurs += 1

print("\n" + "=" * 60)
if erreurs == 0:
    print("AUCUNE INCOHERENCE DETECTEE.")
else:
    print(f"TOTAL : {erreurs} incoherence(s) detectee(s) ci-dessus.")
print("=" * 60)