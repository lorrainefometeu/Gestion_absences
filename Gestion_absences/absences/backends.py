from django.contrib.auth.backends import ModelBackend
from django.contrib.auth.models import User
from absences.models import Employe

class FlexBackend(ModelBackend):
    def authenticate(self, request, username=None, password=None, **kwargs):
        user = None

        if not username:
            return None

        username = username.strip()

        # 1. Tentative d'authentification par EMAIL
        if '@' in username:
            try:
                user = User.objects.get(email__iexact=username)
            except User.DoesNotExist:
                return None
        
        # 2. Tentative d'authentification par NOM et PRÉNOM
        else:
            # On découpe l'entrée (ex: "Fometeu Lorraine" ou "Lorraine Fometeu")
            parts = username.split()
            if len(parts) >= 2:
                p1, p2 = parts[0], " ".join(parts[1:])
                
                # Cherche soit (Nom=p1, Prenom=p2) soit (Nom=p2, Prenom=p1)
                employe = Employe.objects.filter(
                    nom__iexact=p1, prenom__iexact=p2
                ).first() or Employe.objects.filter(
                    nom__iexact=p2, prenom__iexact=p1
                ).first()

                if employe:
                    user = employe.user

        # 3. Validation du mot de passe
        if user and user.check_password(password):
            return user

        return None