from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.utils import timezone
from .forms import InscriptionForm, DemandeAbsenceForm
from .models import Employe, Responsable, Solde, DemandeAbsence, Notification
from django.contrib import messages
from datetime import datetime
from django.db import transaction
from django.contrib.auth.backends import ModelBackend
from django.contrib.auth.models import User
from django.core.mail import send_mail
from django.conf import settings


SOLDE_INITIAL_JOURS = 30
SERVICE_RH ="RH"


def est_rh(employe):
    return bool(employe and employe.service == SERVICE_RH)

class FlexBackend(ModelBackend):
    def authenticate(self, request, username=None, password=None, **kwargs):
        user = None
        if not username:
            return None
        username = username.strip()

        if '@' in username:
            try:
                user = User.objects.get(email__iexact=username)
            except User.DoesNotExist:
                return None
        else:
            parts = username.split()
            if len(parts) >= 2:
                p1, p2 = parts[0], " ".join(parts[1:])
                employe = Employe.objects.filter(
                    nom__iexact=p1, prenom__iexact=p2
                ).first() or Employe.objects.filter(
                    nom__iexact=p2, prenom__iexact=p1
                ).first()
                if employe:
                    user = employe.user

        if user and user.check_password(password):
            return user
        return None

def trouver_chef_service(departement, service):
    return Responsable.objects.filter(
        niveau='chef_service',
        departement__iexact=departement,
        service__iexact=service,
    ).first()

def inscription(request):
    if request.method == 'POST':
        form = InscriptionForm(request.POST)
        if form.is_valid():
            user = form.save()

            role = form.cleaned_data['role']
            matricule = form.cleaned_data['matricule']
            nom = form.cleaned_data['nom']
            prenom = form.cleaned_data['prenom']

            if role == 'employe':
                nouvel_employe = Employe.objects.create(
                    user=user,
                    matricule=matricule,
                    nom=nom,
                    prenom=prenom,
                    sexe=form.cleaned_data['sexe'],
                    email=form.cleaned_data['email'],
                    telephone=form.cleaned_data['telephone'],
                    service=form.cleaned_data['service'],
                    departement=form.cleaned_data['departement'],
                    datePriseService=form.cleaned_data['datePriseService'],
                    responsable=trouver_chef_service( form.cleaned_data['departement'],
                                                     form.cleaned_data['service']),
                )
                Solde.objects.create(
                    employe=nouvel_employe,
                    annee=timezone.now().year,
                    reste=SOLDE_INITIAL_JOURS,
                )
            else:
                Responsable.objects.create(
                    user=user,
                    matricule=matricule,
                    nom=nom,
                    prenom=prenom,
                    sexe=form.cleaned_data['sexe'],
                    email=form.cleaned_data['email'],
                    telephone=form.cleaned_data['telephone'],
                    fonction=form.cleaned_data['fonction'],
                    departement=form.cleaned_data['departement'],
                    service=form.cleaned_data['service'],
                    niveau=form.cleaned_data['niveau'],
                    superieur=_determiner_superieur_a_inscription(
    form.cleaned_data['niveau'], form.cleaned_data['departement']
),
                )
                employe_du_responsable = Employe.objects.create(
                    user=user,
                    matricule=matricule,
                    nom=nom,
                    prenom=prenom,
                    sexe=form.cleaned_data['sexe'],
                    email=form.cleaned_data['email'],
                    telephone=form.cleaned_data['telephone'],
                    departement=form.cleaned_data['departement'],
                    datePriseService=form.cleaned_data['datePriseService'],
                )
                Solde.objects.create(
                    employe=employe_du_responsable,
                    annee=timezone.now().year,
                    reste=SOLDE_INITIAL_JOURS,
                )

            user.backend = 'absences.backends.FlexBackend'
            login(request, user)
            return redirect('accueil')
    else:
        form = InscriptionForm()

    return render(request, 'absences/inscription.html', {'form': form})


def page_accueil(request):
    return render(request, 'absences/accueil.html')


@login_required
def accueil(request):
    if hasattr(request.user, 'responsable'):
        return redirect('interface_responsable')

    if hasattr(request.user, 'employe'):
        employe = request.user.employe
        if est_rh(employe):
            return redirect('interface_responsable')
        return redirect('interface_employe')

    return redirect('/admin/')


@login_required
def interface_employe(request):
    employe = request.user.employe
    annee_courante = timezone.now().year
    solde = employe.consulterSolde(annee_courante)

    if solde is None:
        solde = Solde.objects.create(
            employe=employe,
            annee=annee_courante,
            reste=SOLDE_INITIAL_JOURS,
        )

    return render(request, 'absences/interface_employe.html', {
        'employe': employe,
        'solde': solde,
        'annee_courante': annee_courante,
    })


def _chercher_responsable(niveau, departement):
    """Cherche le responsable actif d'un niveau donné, pour un département donné.
    Pour le DG, le département n'a pas d'importance."""
    if niveau == 'dg':
        return Responsable.objects.filter(niveau='dg').first()
    return Responsable.objects.filter(
        niveau=niveau, departement__iexact=departement
    ).first()

def _notifier_par_email(demande, statut, motif=None):
    destinataire = demande.employe.email
    if not destinataire:
        return

    if statut == 'validee':
        sujet = f"Votre demande d'absence #{demande.numeroDemande} a été validée"
        message = (
            f"Bonjour {demande.employe.civilite} {demande.employe.nom},\n\n"
            f"Votre demande d'absence du {demande.dateDebut.strftime('%d/%m/%Y')} "
            f"au {demande.dateFin.strftime('%d/%m/%Y')} ({demande.nombreJours} jour(s)) "
            f"a été validée définitivement.\n\n"
            f"Cordialement,\nOAPI - Gestion des Absences"
        )
    else:
        sujet = f"Votre demande d'absence #{demande.numeroDemande} a été rejetée"
        message = (
            f"Bonjour {demande.employe.civilite} {demande.employe.nom},\n\n"
            f"Votre demande d'absence du {demande.dateDebut.strftime('%d/%m/%Y')} "
            f"au {demande.dateFin.strftime('%d/%m/%Y')} ({demande.nombreJours} jour(s)) "
            f"a été rejetée.\n\n"
            f"Motif du refus : {motif or demande.motifRejet or 'Non précisé'}\n\n"
            f"Cordialement,\nOAPI - Gestion des Absences"
        )

    send_mail(
        sujet,
        message,
        settings.DEFAULT_FROM_EMAIL,
        [destinataire],
        fail_silently=True,
    )

@login_required
def interface_responsable(request):
    responsable = getattr(request.user, 'responsable', None)
    employe_responsable = getattr(request.user, 'employe', None)

    est_rh_flag=est_rh(employe_responsable)

    if responsable is None and not est_rh:
        messages.error(
            request,
            "Accès refusé : cette page est réservée aux responsables ou aux membres du service RH."
        )
        return redirect('accueil')

    if est_rh_flag:
        # Le RH voit TOUTES les demandes en attente, quel que soit le
        # service ou l'étape de validation en cours -- pour pouvoir
        # ajouter un reliquat en cas de besoin, sans droit de valider/refuser
        # les demandes qui ne lui sont pas assignées.
        demandes_en_attente = DemandeAbsence.objects.filter(
            statut='en_attente'
        ).select_related('employe', 'solde').order_by('-dateDepot')
    else:
        demandes_en_attente = DemandeAbsence.objects.filter(
            statut='en_attente', valideur=employe_responsable
        ).select_related('employe', 'solde').order_by('-dateDepot')

    if est_rh_flag:
        # Le RH voit tout, pour la gestion globale des reliquats
        historique = DemandeAbsence.objects.filter(
            statut__in=['validee', 'rejetee']
        ).select_related('employe', 'solde').order_by('-dateDepot')

    elif responsable and responsable.niveau in ('directeur', 'dg'):
        # Vision département entière (même les demandes traitées avant son inscription)
        if responsable.niveau == 'dg':
            historique = DemandeAbsence.objects.filter(
                statut__in=['validee', 'rejetee']
            ).select_related('employe', 'solde').order_by('-dateDepot')
        else:
            historique = DemandeAbsence.objects.filter(
                statut__in=['validee', 'rejetee'],
                employe__departement__iexact=responsable.departement
            ).select_related('employe', 'solde').order_by('-dateDepot')

    else:
        # Chef de service : historique personnel (ce qu'il a lui-même traité)
        ids_traitees = EtapeValidation.objects.filter(
            valideur=employe_responsable
        ).values_list('demande_id', flat=True)

        historique = DemandeAbsence.objects.filter(
            numeroDemande__in=ids_traitees
        ).select_related('employe', 'solde').order_by('-dateDepot')

        tous_employes = None
    if est_rh_flag:
        # Liste complète des employés (indépendamment de leurs demandes)
        # pour permettre au RH d'ajouter un reliquat même à un employé
        # dont le solde est épuisé et qui ne peut donc plus soumettre
        # de demande (et n'apparaîtrait jamais dans les listes ci-dessus).
        annee_courante = timezone.now().year
        soldes_annee = {
            s.employe_id: s
            for s in Solde.objects.filter(annee=annee_courante)
        }
        tous_employes = list(
            Employe.objects.all().order_by('nom', 'prenom')
        )
        for e in tous_employes:
            e.solde_courant = soldes_annee.get(e.matricule)

    return render(
        request,
        'absences/interface_responsable.html',
        {
            'responsable': responsable,
            'employe_responsable': employe_responsable,
            'est_rh': est_rh_flag,
            'demandes_en_attente': demandes_en_attente,
            'demandes_traitees': historique,
        }
    )
ORDRE_NIVEAUX = ['chef_service', 'directeur', 'dg']


def _plafond_validation(employe, type_circuit):
    """Détermine jusqu'où une demande peut monter dans la hiérarchie."""
    if est_rh:
        # RH est un service, pas une direction : juste chef de service
        return 'chef_service'
    if type_circuit == 'journalier':
        # Les journaliers ne montent jamais jusqu'au DG
        return 'directeur'
    return 'dg'


def _prochain_niveau(niveau, plafond='dg'):
    if niveau not in ORDRE_NIVEAUX or plafond not in ORDRE_NIVEAUX:
        return None
    idx = ORDRE_NIVEAUX.index(niveau)
    idx_plafond = ORDRE_NIVEAUX.index(plafond)
    if idx >= idx_plafond:
        return None
    return ORDRE_NIVEAUX[idx + 1]


def _chercher_responsable(niveau, departement):
    if niveau == 'dg':
        return Responsable.objects.filter(niveau='dg').first()
    return Responsable.objects.filter(
        niveau=niveau, departement__iexact=departement
    ).first()


def _valideur_a_partir_de(departement, niveau_depart, plafond='dg'):
    """Remonte la hiérarchie en sautant les niveaux vacants, sans jamais
    dépasser `plafond`."""
    niveau = niveau_depart
    idx_plafond = ORDRE_NIVEAUX.index(plafond)

    while niveau and ORDRE_NIVEAUX.index(niveau) <= idx_plafond:
        responsable = _chercher_responsable(niveau, departement)
        if responsable:
            return getattr(responsable.user, 'employe', None)
        niveau = _prochain_niveau(niveau, plafond)
    return None


def _determiner_valideur(employe, plafond):
    """Retourne l'Employe qui doit valider une demande faite par `employe`,
    sans jamais dépasser `plafond`."""
    responsable_profil = getattr(employe.user, 'responsable', None)

    if responsable_profil:
        niveau_suivant = _prochain_niveau(responsable_profil.niveau, plafond)
        if niveau_suivant is None:
            return None
        return _valideur_a_partir_de(responsable_profil.departement, niveau_suivant, plafond)

    return _valideur_a_partir_de(employe.departement, 'chef_service', plafond)

@login_required
def nouvelle_demande(request):
    employe = request.user.employe
    annee_courante = timezone.now().year

    solde, _ = Solde.objects.get_or_create(
        employe=employe,
        annee=annee_courante,
        defaults={'reste': SOLDE_INITIAL_JOURS}
    )

    if request.method == 'POST':
        form = DemandeAbsenceForm(request.POST)

        if form.is_valid():
            demande = form.save(commit=False)
            demande.employe = employe
            demande.solde = solde
            demande.choisirCircuit()  # calcule nombreJours + typeCircuit AVANT de chercher le valideur

            plafond = _plafond_validation(employe, demande.typeCircuit)
            valideur = _determiner_valideur(employe, plafond)

            if valideur is None:
                form.add_error(
                    None,
                    "Aucun valideur n'a pu être déterminé pour votre demande. "
                    "Contactez l'administrateur."
                )
            elif demande.nombreJours > solde.reste:
                form.add_error(
                    None,
                    f"Solde insuffisant : vous demandez "
                    f"{demande.nombreJours} jour(s), alors que votre "
                    f"solde disponible est de {solde.reste} jour(s)."
                )
            else:
                demande.valideur = valideur
                demande.statut = 'en_attente'
                demande.save()

                messages.success(
                    request,
                    f"Votre demande N°{demande.numeroDemande} "
                    "a été soumise avec succès."
                )
                return redirect('interface_employe')
    else:
        form = DemandeAbsenceForm()

    return render(
        request,
        'absences/nouvelle_demande.html',
        {
            'form': form,
            'employe': employe,
            'solde': solde,
            'annee_courante': annee_courante,
        }
    )
from .models import Employe, Responsable, Solde, DemandeAbsence, Notification, EtapeValidation

def _avancer_apres_validation(demande, valideur_actuel_employe):
    EtapeValidation.objects.create(
        demande=demande, valideur=valideur_actuel_employe, action='validee'
    )

    plafond = _plafond_validation(demande.employe, demande.typeCircuit)
    prochain_valideur = _determiner_valideur(valideur_actuel_employe, plafond)

    if prochain_valideur is None:
        demande.solde.reste -= demande.nombreJours
        demande.solde.save()
        demande.statut = 'validee'
        demande.save()
        _notifier_par_email(demande, 'validee')
        return True

    demande.valideur = prochain_valideur
    demande.save()
    return False

def valider_demande(request, demande_id):
    demande = get_object_or_404(DemandeAbsence, pk=demande_id)
    employe_responsable = getattr(request.user, 'employe', None)

    if employe_responsable is None or demande.valideur != employe_responsable:
        messages.error(request, "Vous n'êtes pas le valideur désigné pour cette demande.")
        return redirect('interface_responsable')

    finalisee = _avancer_apres_validation(demande, employe_responsable)

    if finalisee:
        messages.success(request, f"La demande #{demande.numeroDemande} a été validée définitivement.")
    else:
        messages.success(
            request,
            f"La demande #{demande.numeroDemande} a été transmise à {demande.valideur} pour validation."
        )
   
    return redirect('interface_responsable')


from django.views.decorators.http import require_POST

@require_POST
def refuser_demande(request, demande_id):
    demande = get_object_or_404(DemandeAbsence, pk=demande_id)
    employe_responsable = getattr(request.user, 'employe', None)

    if employe_responsable is None or demande.valideur != employe_responsable:
        messages.error(request, "Vous n'êtes pas le valideur désigné pour cette demande.")
        return redirect('interface_responsable')

    motif = (request.POST.get('motif') or '').strip()

    if not motif:
        messages.error(request, "Vous devez indiquer un motif pour refuser cette demande.")
        return redirect('interface_responsable')

    EtapeValidation.objects.create(
        demande=demande, valideur=employe_responsable, action='rejetee',
        commentaire=motif
    )
    demande.statut = 'rejetee'
    demande.motifRejet = motif
    demande.save()

    _notifier_par_email(demande, 'rejetee', motif=motif)
    messages.info(request, f"La demande #{demande.numeroDemande} a été rejetée.")
    return redirect('interface_responsable')
    

@login_required
def ajouter_reliquat(request, employe_id):
    user_employe = getattr(request.user, 'employe', None)

    if user_employe is None:
        messages.error(request, "Accès refusé : vous n'êtes pas enregistré comme employé.")
        return redirect('accueil')

    employe_cible = get_object_or_404(Employe, pk=employe_id)

    est_rh_flag=est_rh(user_employe)
    est_valideur = DemandeAbsence.objects.filter(
        employe=employe_cible, valideur=user_employe
    ).exists()

    if not (est_rh_flag or est_valideur):
        messages.error(
            request,
            "Accès refusé : vous n'êtes pas autorisé à ajouter un reliquat pour cet employé."
        )
        return redirect('interface_responsable')

    if request.method == 'POST':
        annee = request.POST.get('annee')
        jours = request.POST.get('jours')

        if not annee or not jours:
            messages.error(request, "Veuillez renseigner l'année et le nombre de jours.")
            return redirect('interface_responsable')

        try:
            annee = int(annee)
            jours = float(jours)
        except ValueError:
            messages.error(request, "L'année ou le nombre de jours est invalide.")
            return redirect('interface_responsable')

        if jours <= 0:
            messages.error(request, "Le nombre de jours doit être supérieur à zéro.")
            return redirect('interface_responsable')

        solde = Solde.objects.filter(employe=employe_cible, annee=annee).first()

        if solde is None:
            messages.error(request, f"Aucun solde trouvé pour {employe_cible} pour l'année {annee}.")
        else:
            solde.ajouterReliquat(jours)
            messages.success(request, f"{jours} jour(s) de reliquat ajouté(s) pour {employe_cible}.")

    return redirect('interface_responsable')


@login_required
def historique_demandes(request):
    employe = request.user.employe
    demandes = DemandeAbsence.objects.filter(employe=employe).order_by('-dateDepot')
    return render(request, 'absences/historique_demandes.html', {'demandes': demandes})


def _determiner_superieur_a_inscription(niveau, departement):
    if niveau == 'dg':
        return None
    if niveau == 'directeur':
        return Responsable.objects.filter(niveau='dg').first()
    if niveau == 'chef_service':
        return Responsable.objects.filter(
            niveau='directeur', departement__iexact=departement
        ).first()
    return None


@login_required
def profil(request):
    employe = getattr(request.user, 'employe', None)
    responsable = getattr(request.user, 'responsable', None)

    return render(request, 'absences/profil.html', {
        'employe': employe,
        'responsable': responsable,
        'username': request.user.username,
    })

from django.db.models import Count, Q


@login_required
def statistiques_rh(request):
    employe = getattr(request.user, 'employe', None)
    if not est_rh(employe): 
        messages.error(request, "Accès réservé au service RH.")
        return redirect('interface_responsable')

    demandes = DemandeAbsence.objects.exclude(statut='brouillon')

    total = demandes.count()
    validees = demandes.filter(statut='validee').count()
    rejetees = demandes.filter(statut='rejetee').count()
    en_attente = demandes.filter(statut='en_attente').count()

    conges = demandes.filter(typeCircuit='conge')
    journaliers = demandes.filter(typeCircuit='journalier')

    stats_conge = {
        'total': conges.count(),
        'validees': conges.filter(statut='validee').count(),
        'rejetees': conges.filter(statut='rejetee').count(),
        'en_attente': conges.filter(statut='en_attente').count(),
    }
    stats_journalier = {
        'total': journaliers.count(),
        'validees': journaliers.filter(statut='validee').count(),
        'rejetees': journaliers.filter(statut='rejetee').count(),
        'en_attente': journaliers.filter(statut='en_attente').count(),
    }

    par_departement = (
        demandes.values('employe__departement')
        .annotate(
            total=Count('numeroDemande'),
            validees=Count('numeroDemande', filter=Q(statut='validee')),
            rejetees=Count('numeroDemande', filter=Q(statut='rejetee')),
        )
        .order_by('employe__departement')
    )

    return render(request, 'absences/statistiques_rh.html', {
        'total': total,
        'validees': validees,
        'rejetees': rejetees,
        'en_attente': en_attente,
        'stats_conge': stats_conge,
        'stats_journalier': stats_journalier,
        'par_departement': par_departement,
    })

@login_required
def liste_employes_rh(request):
    employe_courant = getattr(request.user, 'employe', None)
    
    if not est_rh:
        messages.error(request, "Accès réservé au service RH.")
        return redirect('interface_responsable')

    annee_courante = timezone.now().year

    lignes = []
    for emp in Employe.objects.all().order_by('departement', 'nom', 'prenom'):
        solde_actuel = Solde.objects.filter(employe=emp, annee=annee_courante).first()
        historique_soldes = Solde.objects.filter(
            employe=emp, annee__lt=annee_courante
        ).order_by('-annee')[:3]

        lignes.append({
            'employe': emp,
            'solde_actuel': solde_actuel,
            'historique_soldes': historique_soldes,
        })

    return render(request, 'absences/liste_employes_rh.html', {
        'lignes': lignes,
        'annee_courante': annee_courante,
    })