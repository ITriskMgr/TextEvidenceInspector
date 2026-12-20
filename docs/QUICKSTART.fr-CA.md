# Text Evidence Inspector — Guide de démarrage

Tout se déroule sur votre ordinateur. Le texte n’est transmis nulle part, sauf si vous choisissez expressément **Google Docs…**.

## 1. Installer
* **macOS (Apple Silicon) :** ouvrez le fichier `.dmg` et glissez **Text Evidence Inspector** dans **Applications**. Tant que la version n’est pas notarisée, le premier lancement se fait par clic droit › **Ouvrir**.
* **Windows 11 x64 :** exécutez le programme d’installation `…-setup.exe` (aucun droit d’administrateur requis), puis lancez l’application depuis le menu Démarrer.

L’application démarre dans la langue du système (français ou anglais) et retient votre choix. Changez de langue en tout temps avec **English / Français** en haut à droite.

## 2. Ajouter un passage
* **Coller** — ou tapez directement dans la zone Passage.
* **Ouvrir un texte…** — `.txt`/`.md` (UTF-8), Word `.docx`, OpenDocument `.odt`, Apple Pages `.pages`, PDF `.pdf` (couche de texte seulement : une numérisation sans texte n’est pas lue, et un PDF chiffré doit d’abord être déverrouillé).
* **Google Drive…** — ouvre le sélecteur dans votre dossier Google Drive (installez d’abord Google Drive pour ordinateur).
* **Google Docs…** — importe un document Google Docs natif à partir de son lien, après une connexion Google. Configuration initiale : [GOOGLE_DOCS_SETUP.md](GOOGLE_DOCS_SETUP.md).
* **Essayer un exemple** — échantillons synthétiques, dont un fichier Word avec commentaires et modifications suivies.

## 3. Analyser
Cliquez sur **Analyser le texte** (⌘/Ctrl+Retour). La mise en forme, les phrases de divulgation (français et anglais) et la structure du document sont toujours examinées. Pour le test de filigrane de recherche, saisissez une clé ou cliquez sur **Utiliser la clé de démonstration publique**; donnez une étiquette à la clé si vous voulez qu’elle soit nommée dans les rapports (la clé elle-même n’est jamais enregistrée ni exportée).

Toute modification du passage ou d’un paramètre rend les résultats **périmés**; relancez l’analyse avant d’exporter.

## 4. Lire les résultats
* **Constats** — sélectionnez une ligne : l’occurrence est surlignée dans le passage et le panneau l’explique, y compris les explications ordinaires possibles.
* **Caractères** — caractères invisibles et inhabituels, par point de code.
* **Document** — parties et métadonnées. Le texte hors du corps (commentaires, suppressions, notes) a un fond gris.
* **Couverture** — ce qui a été exécuté. *Données insuffisantes* ≠ *Seuil de détection non atteint*. Les vérifications auprès des fournisseurs ne sont pas exécutées et n’ont aucun score.
* **Sommaire** — vue d’ensemble et règles d’interprétation.

À retenir : ces résultats ne permettent pas de déterminer qui a rédigé le texte; les espaces insécables relèvent de la typographie française ordinaire; une divulgation peut être une citation ou une dénégation.

## 5. Exporter et nettoyer
* **Exporter JSON… / Exporter HTML…** — choisissez d’inclure ou non des extraits, le nom du fichier et les noms de personnes (désactivé par défaut; même une empreinte peut permettre d’identifier un document).
* **Nettoyer une copie…** — enregistre un `.txt` assaini et un fichier `…cleaning-log.json`. L’original n’est jamais modifié; les déclarations d’usage de l’IA ne sont jamais retirées.

Clavier : ⌘/Ctrl+O ouvrir · ⌘/Ctrl+Retour analyser · Échap annuler · ⌘/Ctrl+E JSON · ⌘/Ctrl+Maj+E HTML · ⌘/Ctrl+K nettoyer · ⌘/Ctrl+1…5 onglets · Ctrl+Tab quitter l’éditeur du passage · F1 aide.
