from django.db import models
from django.utils import timezone
from django.contrib.auth.models import User


class Responsable(models.Model):
    SEXE_CHOICES = [('M', 'Masculin'), ('F', 'Féminin')]
    NIVEAU_CHOICES = [
        ('chef_service', 'Chef de service'),
        ('directeur', 'Directeur'),
        ('dg', 'Directeur Général'),
    ]

    user = models.OneToOneField(User, on_delete=models.CASCADE)
    matricule = models.CharField(max_length=20, primary_key=True)
    nom = models.CharField(max_length=100)
    prenom = models.CharField(max_length=100)
    email = models.EmailField(unique=True)
    telephone = models.CharField(max_length=20)
    departement = models.CharField(max_length=100, blank=True, null=True)
    service = models.CharField(max_length=150, blank=True, null=True)
    fonction = models.CharField(max_length=50)
    sexe = models.CharField(max_length=1, choices=SEXE_CHOICES)

    # --- Nouveau : hiérarchie de validation ---
    niveau = models.CharField(max_length=20, choices=NIVEAU_CHOICES, default='chef_service')
    superieur = models.ForeignKey(
        'self', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='subordonnes'
    )

    @property
    def civilite(self):
        return "M." if self.sexe == 'M' else "Mme"

    def __str__(self):
        return f"{self.prenom} {self.nom} ({self.fonction})"


    def envoyerNotification(self, notification):
        notification.dateNotification = timezone.now().date()
        notification.save()

    def ajouterReliquat(self, solde, jours):
        solde.ajouterReliquat(jours)


class Employe(models.Model):
    SEXE_CHOICES = [('M', 'Masculin'), ('F', 'Féminin')]

    user = models.OneToOneField(User, on_delete=models.CASCADE)
    matricule = models.CharField(max_length=20, primary_key=True)
    nom = models.CharField(max_length=100)
    prenom = models.CharField(max_length=100)
    sexe = models.CharField(max_length=1, choices=SEXE_CHOICES)
    email = models.EmailField(unique=True)
    telephone = models.CharField(max_length=20)
    departement = models.CharField(max_length=100)
    service = models.CharField(max_length=150, blank=True, null=True)
    fonction = models.CharField(max_length=100, default='Agent')
    datePriseService = models.DateField()

    # --- Nouveau : chef de service direct (pour un employé simple) ---
    responsable = models.ForeignKey(
        Responsable, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='employes'
    )

    @property
    def civilite(self):
        return "M." if self.sexe == 'M' else "Mme"

    def __str__(self):
        return f"{self.civilite} {self.prenom} {self.nom} ({self.fonction} - {self.departement})"

    def soumettreDemande(self, dateDebut, dateFin, solde):
        demande = DemandeAbsence(employe=self, solde=solde, dateDebut=dateDebut, dateFin=dateFin)
        demande.choisirCircuit()
        demande.save()
        return demande
    
    @property
    def fonction_affichee(self):
        """Retourne le niveau de responsable si l'employé en a un, sinon 'Agent'."""
        responsable = Responsable.objects.filter(user=self.user).first()
        if responsable:
            return responsable.get_niveau_display()  # ex: "Directeur Général"
        return self.fonction  # "Agent" par défaut
    
    def consulterSolde(self, annee):
        return Solde.objects.filter(employe=self, annee=annee).first()


class Solde(models.Model):
    employe = models.ForeignKey(Employe, on_delete=models.CASCADE)
    annee = models.PositiveIntegerField()
    reste = models.FloatField()

    class Meta:
        unique_together = ('employe', 'annee')

    def __str__(self):
        return f"Solde {self.annee} - {self.employe}"

    def ajouterReliquat(self, jours):
        self.reste += jours
        self.save()


class DemandeAbsence(models.Model):
    STATUT_CHOICES = [
        ('brouillon', 'Brouillon'),
        ('en_attente', 'En attente'),
        ('validee', 'Validée'),
        ('rejetee', 'Rejetée'),
        ('annulee', 'Annulée'),
        ('cloturee', 'Clôturée'),
    ]

    numeroDemande = models.AutoField(primary_key=True)
    employe = models.ForeignKey(Employe, on_delete=models.CASCADE, related_name='demandes')
    valideur = models.ForeignKey(
        Employe, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='demandes_a_valider'
    )
    solde = models.ForeignKey(Solde, on_delete=models.PROTECT)
    dateDebut = models.DateField()
    dateFin = models.DateField()
    nombreJours = models.PositiveIntegerField()
    dateDepot = models.DateField(auto_now_add=True)
    statut = models.CharField(max_length=20, choices=STATUT_CHOICES, default='brouillon')
    typeCircuit = models.CharField(max_length=50)
    motif = models.TextField(
        blank=True, null=True,
        verbose_name="Motif de l'absence",
        help_text="Précisez la raison de votre demande d'absence"
    )
    motifRejet = models.TextField(
        blank=True, null=True,
        verbose_name="Motif du refus",
        help_text="Raison pour laquelle la demande a été refusée" )

    def __str__(self):
        return f"Demande #{self.numeroDemande} - {self.employe}"

    def choisirCircuit(self):
        self.nombreJours = (self.dateFin - self.dateDebut).days + 1
        self.typeCircuit = 'journalier' if self.nombreJours == 1 else 'conge'

    def changerStatut(self, nouveauStatut):
        self.statut = nouveauStatut
        self.save()


class Notification(models.Model):
    numeroPermission = models.AutoField(primary_key=True)
    demande = models.OneToOneField(DemandeAbsence, on_delete=models.CASCADE)
    responsable = models.ForeignKey(Responsable, on_delete=models.PROTECT)
    dateDecision = models.DateField(null=True, blank=True)
    dateNotification = models.DateField(null=True, blank=True)
    canal = models.CharField(max_length=20)
    destinataire = models.CharField(max_length=100)
    statut = models.CharField(max_length=20)

    def __str__(self):
        return f"Notification #{self.numeroPermission}"



class EtapeValidation(models.Model):
    ACTION_CHOICES = [
        ('validee', 'Validée'),
        ('rejetee', 'Rejetée'),
    ]

    demande = models.ForeignKey(
        DemandeAbsence, on_delete=models.CASCADE, related_name='etapes'
    )
    valideur = models.ForeignKey(Employe, on_delete=models.CASCADE)
    action = models.CharField(max_length=20, choices=ACTION_CHOICES)
    date = models.DateTimeField(auto_now_add=True)
    commentaire = models.TextField(
        blank=True, null=True,
        verbose_name="Commentaire / motif")

    class Meta:
        ordering = ['-date']

    def __str__(self):
        return f"Demande #{self.demande_id} - {self.valideur} - {self.action}"