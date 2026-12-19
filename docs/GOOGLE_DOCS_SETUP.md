# Google Docs import — setup / Configuration de l’import Google Docs

Google Docs files are not stored as text on your computer: a `.gdoc` file in Google Drive for desktop only contains a document ID. To analyze one, Text Evidence Inspector asks Google to export it as `.docx`, **only when you request it**, then analyzes the export locally exactly like a Word file. Revision history reported by Drive is added to the document findings.

*Un fichier `.gdoc` ne contient qu’un identifiant. L’application demande à Google, seulement sur votre demande, d’exporter le document en `.docx`, puis l’analyse localement comme un fichier Word.*

## Without setup / Sans configuration
In Google Docs choose **File › Download › Microsoft Word (.docx)** (or **Plain text**) and open the downloaded file with **Open text…**. This keeps the application fully offline.

*Dans Google Docs : **Fichier › Télécharger › Microsoft Word (.docx)**, puis ouvrez le fichier avec **Ouvrir un texte…**.*

## One-time setup for direct import / Configuration initiale pour l’import direct
1. Sign in to <https://console.cloud.google.com/> and create (or choose) a project.
2. **APIs & Services › Library** → enable **Google Drive API**.
3. **APIs & Services › OAuth consent screen** → User type *External* (or *Internal* in a Google Workspace organization). Add the scope `https://www.googleapis.com/auth/drive.readonly`. While the app is in *Testing*, add your own Google account as a test user.
4. **APIs & Services › Credentials › Create credentials › OAuth client ID** → Application type **Desktop app**. Download the JSON file.
5. In Text Evidence Inspector: **Analysis › Research Settings… › Import OAuth client file…** and choose that JSON file. It is copied to the application configuration folder (macOS: `~/Library/Application Support/TextEvidenceInspector/`; Windows: `%APPDATA%\TextEvidenceInspector\`). Alternatively set `TEI_GOOGLE_CLIENT_FILE`.

*Étapes : activer l’API Google Drive, configurer l’écran de consentement avec la portée `drive.readonly`, créer un identifiant client OAuth de type **Application de bureau**, télécharger le JSON puis l’importer dans **Analyse › Paramètres de recherche… › Importer le fichier client OAuth…**.*

## Use / Utilisation
**Google Docs…** (or open a `.gdoc` file) → paste the link → confirm → your browser opens for Google sign-in (read-only) → the document is imported and analyzed. The access token stays in memory for the session (**Sign out of Google** forgets it); nothing is written to disk except the client file from step 5. The report states that the document was downloaded (`input.storage: google_docs_export`, `input.network_used: true`).

## Notes
* Read-only Drive access (`drive.readonly`) is a *restricted* Google scope. Personal use in *Testing* mode works for listed test users; distributing a shared client to the public requires Google’s verification.
* Google’s `.docx` export is analyzed, not the native document; suggestion mode and comments appear as Word tracked changes and comments when Google includes them.
* **Status:** the import code is unit-tested but has **not been exercised end-to-end against a real Google account** in this release (no OAuth client was available). See docs/ACCEPTANCE.md.
