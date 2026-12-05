Ce dossier contient les PDF de connaissances utilisés par l'assistant RAG.

Les fichiers PDF doivent commencer par un préfixe numérique suivi de `_`
(par exemple `12_ISB_Marketing.pdf`). Les préfixes connus 01 à 11 indiquent
un département; les autres utilisent le slug du dossier, ou Général si aucun
département ne peut être déduit.
Ajoutez ou remplacez les PDF dans ce dossier, puis demandez à un administrateur
de recharger l'index depuis le tableau de bord. Chaque PDF doit contenir des
sections au format [IIT-001] Titre, avec une ligne de métadonnées et une date
de collecte, comme les documents fournis.

La fiche générale IIT possède une source éditable dans
filieres/general/01_IIT_General_Admission_Reglement.txt. Après sa modification,
régénérez le PDF correspondant avec le converter avant de recharger l'index.
Les fichiers texte ne sont pas indexés directement.

Le dossier peut être configuré avec RAG_DATA_DIR. Ollama doit être accessible
via OLLAMA_URL et disposer des modèles définis par RAG_LLM_MODEL et
RAG_EMBED_MODEL.
