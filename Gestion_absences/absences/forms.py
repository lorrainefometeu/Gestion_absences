from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from django.utils.text import slugify
from .models import DemandeAbsence, Responsable
from django.utils import timezone


def generer_username(prenom, nom):
    base = f"{slugify(prenom)}.{slugify(nom)}"
    username = base
    compteur = 1
    while User.objects.filter(username=username).exists():
        username = f"{base}{compteur}"
        compteur += 1
    return username


# --- Structure organigramme OAPI ---
DIRECTIONS_CHOICES = [
    ('DG','Direction Générale'),
    ('DBCT', 'Direction des Brevets et autres Techniques'),
    ('DMSD', 'Direction des Marques et autres Signes Distinctifs'),
    ('DSIP', "Direction des Systèmes d'Information et de la Publication"),
    ('DPC', 'Direction de la Prospective et de la Coopération'),
    ('DAJ', 'Direction des Affaires Juridiques'),
    ('DFP', 'Direction des Finances et du Patrimoine'),
    ('CABINET', 'Cabinet'),
    ('ACADEMIE', 'Académie D. Ekani'),
]

SERVICES_PAR_DIRECTION = {
    'DG':[],
    'DBCT': [
        "Service des brevets et des obtentions végétales",
        "Service de l'information brevet",
        "Service de l'innovation et de la valorisation",
    ],
    'DMSD': [
        "Service des marques",
        "Service des IG",
        "Service des noms commerciaux et DMI",
        "Service du suivi post délivrance",
    ],
    'DSIP': [
        "Service d'accueil",
        "Service de la production",
        "Service du développement et de l'intégration",
        "Service de la publication",
    ],
    'DPC': [
        "Service des études et de la prospective",
        "Service de la coopération internationale",
        "Service des relations SNL/OGC",
    ],
    'DAJ': [
        "Service de l'assistance et du conseil",
        "Service du contentieux et MAR",
        "Service du Greffe",
    ],
    'DFP': [
        "Service de la comptabilité et du budget",
        "Service des finances",
        "Service de gestion du patrimoine",
    ],
    'CABINET': [
        "RH",
        "Approvisionnement et logistique",
        "Communication et protocole",
    ],
    'ACADEMIE': [
        "Service des programmes et de la formation",
        "Service de la scolarité et des bourses",
    ],
}


def get_tous_les_services():
    """Aplati SERVICES_PAR_DIRECTION en choices pour validation du champ."""
    choices = [('', '---------')]
    for services in SERVICES_PAR_DIRECTION.values():
        for s in services:
            choices.append((s, s))
    return choices


class InscriptionForm(UserCreationForm):
    ROLE_CHOICES = [
        ('employe', 'Employe'),
        ('responsable', 'Responsable'),
    ]

    role = forms.ChoiceField(choices=ROLE_CHOICES, label="Role")
    matricule = forms.CharField(max_length=20, label="Matricule")
    nom = forms.CharField(max_length=100, label="Nom")
    prenom = forms.CharField(max_length=100, label="Prenom")

    sexe = forms.ChoiceField(choices=[('M', 'Masculin'), ('F', 'Feminin')], label="Sexe")
    email = forms.EmailField(label="Adresse email")
    telephone = forms.CharField(max_length=20, label="Numero de telephone")

    departement = forms.ChoiceField(
        choices=DIRECTIONS_CHOICES,
        label="Direction / Département"
    )
    service = forms.ChoiceField(
        choices=get_tous_les_services(),
        label="Service"
    )

    datePriseService = forms.DateField(
        label="Date de prise de service",
        widget=forms.DateInput(attrs={'type': 'date'})
    )

    # --- Specifique a Responsable ---
    fonction = forms.CharField(max_length=50, required=False, label="Fonction")
    niveau = forms.ChoiceField(
        choices=[('', '---------')] + Responsable.NIVEAU_CHOICES,
        required=False,
        label="Niveau hierarchique"
    )

    # --- Specifique a Employe ---
    responsable_rattachement = forms.ModelChoiceField(
        queryset=Responsable.objects.filter(niveau='chef_service'),
        required=False,
        label="Chef de service"
    )
    def __init__(self, *args, **kwargs):
      super().__init__(*args, **kwargs)
      self.fields['service'].required = False

    class Meta:
        model = User
        fields = ['password1', 'password2']

    def clean_email(self):
        email = self.cleaned_data.get('email')
        if User.objects.filter(email=email).exists():
            raise forms.ValidationError("Un compte existe deja avec cette adresse email.")
        return email

    def clean(self):
        cleaned_data = super().clean()
        role = cleaned_data.get('role')
        departement = cleaned_data.get('departement')
        service = cleaned_data.get('service')

        # --- Cohérence département/service (sécurité côté serveur, au cas où JS est contourné) ---
        if departement and service:
            services_valides = SERVICES_PAR_DIRECTION.get(departement, [])
            if service not in services_valides:
                self.add_error('service', "Ce service ne correspond pas à la direction sélectionnée.")

        if role == 'responsable':
            if not cleaned_data.get('fonction'):
                self.add_error('fonction', "Ce champ est obligatoire pour un responsable.")

            niveau = cleaned_data.get('niveau')

            if not niveau:
                self.add_error('niveau', "Ce champ est obligatoire pour un responsable.")
            elif niveau == 'directeur':
                if not Responsable.objects.filter(niveau='dg').exists():
                    self.add_error(
                        'niveau',
                        "Impossible de créer un Directeur : aucun DG n'existe encore dans le système. "
                        "Créez d'abord le compte du DG."
                    )
            elif niveau == 'chef_service':
                if departement and not Responsable.objects.filter(
                    niveau='directeur', departement__iexact=departement
                ).exists():
                    self.add_error(
                        'niveau',
                        f"Impossible de créer un Chef de service : aucun Directeur "
                        f"n'existe encore pour le département '{departement}'. "
                        "Créez d'abord ce compte."
                    )
        else:
            if not cleaned_data.get('responsable_rattachement'):
                self.add_error('responsable_rattachement', "Veuillez indiquer votre chef de service.")

        return cleaned_data

    def save(self, commit=True):
        user = super().save(commit=False)
        user.username = generer_username(self.cleaned_data['prenom'], self.cleaned_data['nom'])
        user.email = self.cleaned_data['email']
        if commit:
            user.save()
        return user


class DemandeAbsenceForm(forms.ModelForm):
    class Meta:
        model = DemandeAbsence
        fields = ['dateDebut', 'dateFin', 'motif']
        widgets = {
            'dateDebut': forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date', 'class': 'form-input'}),
            'dateFin': forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date', 'class': 'form-input'}),
            'motif': forms.Textarea(attrs={
                'class': 'form-input', 'rows': 3,
                'placeholder': "Indiquez le motif de votre absence (ex: raison familiale, rendez-vous médical...)"
            }),
        }
        labels = {
            'dateDebut': 'Date de début',
            'dateFin': 'Date de fin',
            'motif': "Motif / Raison de l'absence",
        }
    def clean(self):
     cleaned_data = super().clean()
     role = cleaned_data.get('role')
     departement = cleaned_data.get('departement')
     service = cleaned_data.get('service')
     niveau = cleaned_data.get('niveau')

    # --- Le service n'est exigé/validé que pour Employé et Chef de service ---
     service_requis = (role == 'employe') or (role == 'responsable' and niveau == 'chef_service')

     if service_requis:
        if not service:
            self.add_error('service', "Ce champ est obligatoire pour un employé ou un chef de service.")
        elif departement:
            services_valides = SERVICES_PAR_DIRECTION.get(departement, [])
            if service not in services_valides:
                self.add_error('service', "Ce service ne correspond pas à la direction sélectionnée.")
     else:
        # Directeur ou DG : on ignore/vide le service même s'il a été envoyé
        cleaned_data['service'] = ''

     if role == 'responsable':
        if not cleaned_data.get('fonction'):
            self.add_error('fonction', "Ce champ est obligatoire pour un responsable.")

        if not niveau:
            self.add_error('niveau', "Ce champ est obligatoire pour un responsable.")
        elif niveau == 'directeur':
            if not Responsable.objects.filter(niveau='dg').exists():
                self.add_error(
                    'niveau',
                    "Impossible de créer un Directeur : aucun DG n'existe encore dans le système. "
                    "Créez d'abord le compte du DG."
                )
        elif niveau == 'chef_service':
            if departement and not Responsable.objects.filter(
                niveau='directeur', departement__iexact=departement
            ).exists():
                self.add_error(
                    'niveau',
                    f"Impossible de créer un Chef de service : aucun Directeur "
                    f"n'existe encore pour le département '{departement}'. "
                    "Créez d'abord ce compte."
                )
     else:
        if not cleaned_data.get('responsable_rattachement'):
            self.add_error('responsable_rattachement', "Veuillez indiquer votre chef de service.")

     return cleaned_data