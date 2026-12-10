# IA_g-n-rative

## Orientation personnalisée (SA-64)

Dans l’espace candidat, complétez **Mon profil**, puis ouvrez **Mon orientation**.
Dans **Assistant IA**, le bouton **Quelles formations correspondent à mon profil ?**
consulte le même catalogue. Les conseils personnalisés fonctionnent avec le
catalogue publié et le dernier profil enregistré. Les questions documentaires
dans l’assistant continuent à passer par le RAG.

L’outil `consult_published_programs` consulte uniquement les formations publiées
dans la table `programs`. Il applique les critères connus du profil, classe les
formations et indique les raisons d’exclusion sur la page d’orientation.
Le classement est indicatif et la décision d’admission revient à l’établissement.

Le réglage `ORIENTATION_MAX_RECOMMENDATIONS` dans `backend/.env` fixe le nombre
maximal de formations proposées par appel (3 par défaut, de 1 à 10).
Après un changement de cette valeur, redémarrez le backend.
