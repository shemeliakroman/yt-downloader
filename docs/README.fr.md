# YT Downloader

<p align="center">
  <img src="../icon.png" width="110" alt="logo">
</p>

<p align="center">
  <a href="../README.md">🇬🇧 English</a> ·
  <a href="README.uk.md">🇺🇦 Українська</a> ·
  <a href="README.pl.md">🇵🇱 Polski</a> ·
  <a href="README.de.md">🇩🇪 Deutsch</a> ·
  <a href="README.es.md">🇪🇸 Español</a> ·
  🇫🇷 <b>Français</b>
</p>

<p align="center">
  <b>Application Windows simple pour télécharger vidéo et audio YouTube en un clic — avec bibliothèque et lecteur intégrés.</b><br>
  Collez un lien → choisissez la qualité → Télécharger → regardez ou écoutez directement dans l'application.
</p>

<p align="center">
  <a href="https://github.com/shemeliakroman/yt-downloader/releases/latest"><img src="https://img.shields.io/github/v/release/shemeliakroman/yt-downloader?label=T%C3%A9l%C3%A9charger&style=for-the-badge&color=e5383b" alt="download"></a>
  <img src="https://img.shields.io/badge/Windows-10%20%7C%2011-blue?style=for-the-badge" alt="windows">
  <img src="https://img.shields.io/github/license/shemeliakroman/yt-downloader?style=for-the-badge" alt="license">
  <a href="https://ko-fi.com/romashka12"><img src="https://img.shields.io/badge/Ko--fi-Soutenir-FF5E5B?style=for-the-badge&logo=ko-fi&logoColor=white" alt="Ko-fi"></a>
</p>

<p align="center">
  <img src="screenshot.png" width="46%" alt="download tab">
  &nbsp;
  <img src="library.png" width="46%" alt="library tab">
</p>

## ✨ Fonctionnalités

- 🎬 **Vidéo jusqu'à 4K / 8K** : MP4, MKV, WEBM
- 🎵 **Audio seul** : MP3 (jusqu'à 320 kbps), M4A, OPUS, FLAC, WAV
- 📚 **Bibliothèque intégrée** : tous vos téléchargements y apparaissent automatiquement, et vous pouvez analyser n'importe quel dossier ; pochettes, recherche, filtres (Tous / Vidéo / Audio), tri et suppression sécurisée vers la Corbeille
- ▶️ **Lecteur intégré** :
  - **Vidéo** — fenêtre HTML5 sombre dédiée (vrai plein écran sans barres fixes avec masquage automatique des contrôles et du curseur, avance, vitesse 0.5x–2x, sous-titres, PiP, playlist, raccourcis `Space`, `←/→`, `J/L`, `M`, `F`, `N/P`, remux MKV automatique)
  - **Audio** — mini-lecteur compact en bas de l'application (MP3/M4A/OPUS/FLAC/WAV avec avance instantanée via cache RAM et volume ; continue de jouer pendant les téléchargements et le changement d'onglet)
- ⚡ **Démarrage rapide** : chargement du moteur en arrière-plan, aperçu YouTube instantané (oEmbed) et mise en cache des métadonnées avant téléchargement (4 fragments simultanés)
- ⌨️ **Raccourcis clavier sur toute disposition** : `Ctrl+V/C/X/A/Z`, `Space` (lecture/pause), `Ctrl+1/2` (onglets), `Ctrl+F` (recherche)
- 🌍 **6 langues d'interface** (détection automatique) : Français, English, Українська, Polski, Deutsch, Español
- 📋 **Collage automatique** et **plusieurs liens à la fois** (séparés par des espaces)
- 🖼️ **Aperçu** : miniature, titre, chaîne, durée et résolution maximale
- 📂 **Playlists** : dossier dédié, fichiers numérotés et rapport clair en cas d'erreurs partielles
- 🏷️ Intègre **la pochette, les tags et les sous-titres**
- 📺 **Mode compatibilité** (H.264, 1080p max) pour anciens téléviseurs et téléphones
- ⏸️ Bouton **Arrêter** sûr : supprime uniquement les fichiers `.part` incomplets
- 🔔 Notifications de fin (son, clignotement dans la barre des tâches, boutons **Lire** / **Afficher dans le dossier**)
- 💬 Messages d'erreur clairs et compréhensibles
- 🔄 **Mise à jour automatique** de `yt-dlp` et alertes de nouvelles versions de l'application
- 💾 Mémorise tous vos paramètres

## 📥 Installation

1. Téléchargez **`YT-Downloader.exe`** depuis la [dernière version](https://github.com/shemeliakroman/yt-downloader/releases/latest).
2. Lancez-le — aucune installation requise.
3. Composants pour profiter de toutes les fonctions :
   - **FFmpeg** — nécessaire pour la conversion audio (MP3, M4A, OPUS, FLAC, WAV), le lecteur audio intégré, la fusion vidéo/audio, les miniatures et la qualité supérieure à 720p. Sans lui, le mode Audio est désactivé et les vidéos sont limitées à ~720p.
   - **Deno** — requis par YouTube pour accéder à tous les formats et hautes résolutions.
   S'il en manque un, un bouton **Installer** apparaît en bas (`winget`), ou installez-les manuellement :
   ```powershell
   winget install Gyan.FFmpeg DenoLand.Deno
   ```

> [!NOTE]
> L'exécutable `.exe` n'est pas signé par un certificat payant ; Windows peut donc afficher un avertissement. Téléchargez-le uniquement depuis la page officielle [Releases](https://github.com/shemeliakroman/yt-downloader/releases/latest) ; le code source est ouvert et vous pouvez le [compiler vous-même](#-compiler-depuis-le-code).

## ☕ Soutenir l'auteur

Si cette application vous est utile, vous pouvez offrir un café à l'auteur sur [Ko-fi](https://ko-fi.com/romashka12) ❤️

## 🛠️ Compiler depuis le code

Nécessite Python 3.10+.

```powershell
git clone https://github.com/shemeliakroman/yt-downloader.git
cd yt-downloader
pip install -r requirements.txt
python yt_downloader.py        # lancer sans compiler
.\build.bat                    # compiler dist\YT-Downloader.exe
```

L'icône est générée par `make_icon.py`. Les releases sont compilées automatiquement via GitHub Actions à chaque tag `v*`.

## ⚖️ Avertissement

Cette application est destinée à un **usage personnel** : sauvegarder vos propres vidéos, des contenus sous licence libre (Creative Commons, etc.) ou des médias que vous êtes autorisé à télécharger. Veuillez respecter les [Conditions d'utilisation de YouTube](https://www.youtube.com/t/terms) et le droit d'auteur de votre pays. L'auteur décline toute responsabilité quant à son utilisation.

Basé sur : [yt-dlp](https://github.com/yt-dlp/yt-dlp), [CustomTkinter](https://github.com/TomSchimansky/CustomTkinter), [FFmpeg](https://ffmpeg.org), [Deno](https://deno.com).

## 📄 Licence

[MIT](../LICENSE) © 2026 Shemeliak Roman
