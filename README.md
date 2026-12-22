# Arch-Repo

[![Publish pacman repository](https://github.com/sbgxtshxt/Arch-Repo/actions/workflows/publish.yml/badge.svg)](https://github.com/sbgxtshxt/Arch-Repo/actions/workflows/publish.yml)
[![Arch Linux x86_64](https://img.shields.io/badge/Arch%20Linux-x86_64-1793d1?logo=archlinux&logoColor=white)](https://archlinux.org)
[![GitHub Pages](https://img.shields.io/badge/GitHub%20Pages-Arch--Repo-222?logo=githubpages&logoColor=white)](https://sbgxtshxt.github.io/Arch-Repo/)

A signed pacman repository for Arch Linux x86_64. Packages are built, signed and published automatically by GitHub Actions from upstream releases.

## Packages

| Package | Description | Upstream |
| --- | --- | --- |
| `myune_music-bin` | Flutter-based local music player | [xiaobaimc/myune_music](https://github.com/xiaobaimc/myune_music) |
| `localsend-bin` | Cross-platform local file sharing app | [localsend/localsend](https://github.com/localsend/localsend) |
| `lx-music-desktop-bin` | Electron-based music player | [lyswhut/lx-music-desktop](https://github.com/lyswhut/lx-music-desktop) |
| `piclist-bin` | Cloud storage and image hosting manager | [Kuingsmile/PicList](https://github.com/Kuingsmile/PicList) |
| `v2rayn-bin` | GUI client for Xray, sing-box and other cores | [2dust/v2rayN](https://github.com/2dust/v2rayN) |

## Usage

Import the repository signing key:

```bash
curl -fsSLo /tmp/archrepo.asc \
  https://sbgxtshxt.github.io/Arch-Repo/archrepo.asc
sudo pacman-key --add /tmp/archrepo.asc
sudo pacman-key --lsign-key CAE3A5852CCAD4B4FE4B74D1BB3FF42E5B834B1B
rm /tmp/archrepo.asc
```

Add the repository to `/etc/pacman.conf`:

```ini
[archrepo]
SigLevel = Required DatabaseRequired
Server = https://sbgxtshxt.github.io/Arch-Repo/$arch
```

Then sync and install:

```bash
sudo pacman -Syu
sudo pacman -S myune_music-bin
```

## Development

The repository only repackages upstream `-bin` releases. Package metadata lives in `packages.toml`; the workflow checks upstream releases daily, rebuilds affected packages in an Arch container, signs the package and repository database, and deploys the result to GitHub Pages.

```text
packages.toml                         package configuration
packages/<pkg>/PKGBUILD               Arch package definition
scripts/update_pkgbuild.py            upstream release check and PKGBUILD update
scripts/make_index.py                 repository landing page generator
.github/workflows/publish.yml         build, sign and publish pipeline
keys/archrepo.asc                     repository public key
```

Local checks:

```bash
python3 scripts/update_pkgbuild.py --check
cd packages/myune_music-bin && makepkg --noconfirm --nodeps
```

See the [workflow](.github/workflows/publish.yml) for the full pipeline.
