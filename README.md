# Arch-Repo

个人 Arch Linux pacman 软件源，通过 GitHub Actions 自动追踪上游 Release，构建并发布 `-bin` 包到 GitHub Pages。

- 仓库地址：<https://github.com/sbgxtshxt/Arch-Repo>
- 软件源地址：`https://sbgxtshxt.github.io/Arch-Repo/$arch`
- 当前仓库名（pacman 配置段名）：`archrepo`
- 当前仅支持 x86_64、上游已提供 Linux 预编译包的 `-bin` 软件；每个 `PKGBUILD` 只支持单个 `source` 归档。

> `myune_music-bin` 在 AUR 已有维护者，这里作为第一个示例包保留；可以在 `packages.toml` 中删除它，换成自己的小众软件。

## 客户端使用

导入并信任仓库签名密钥（指纹已固定在仓库中）：

```bash
curl -fsSLo /tmp/archrepo.asc \
  https://sbgxtshxt.github.io/Arch-Repo/archrepo.asc
test "$(gpg --show-keys --with-colons /tmp/archrepo.asc |
  awk -F: '$1 == "fpr" { print $10; exit }')" = \
  "CAE3A5852CCAD4B4FE4B74D1BB3FF42E5B834B1B"
sudo pacman-key --add /tmp/archrepo.asc
sudo pacman-key --lsign-key CAE3A5852CCAD4B4FE4B74D1BB3FF42E5B834B1B
rm /tmp/archrepo.asc
```

在 `/etc/pacman.conf` 末尾加入：

```ini
[archrepo]
SigLevel = Required DatabaseRequired
Server = https://sbgxtshxt.github.io/Arch-Repo/$arch
```

然后：

```bash
sudo pacman -Syu
sudo pacman -S myune_music-bin
```

仓库包和数据库都用 GPG 签名，`SigLevel = Required DatabaseRequired` 会校验数据库与包签名。GitHub Pages 缓存可能导致刚发布后短暂出现 `.db` 与 `.db.sig` 不同步，遇到一次签名错误可稍等几分钟后执行 `sudo pacman -Syyu`。

## 工作原理

`main` 分支只保存配置、`PKGBUILD`、脚本和公钥，二进制包不进入 git 历史。流水线定义在 `.github/workflows/publish.yml`：

1. **detect**：每天定时（以及 `workflow_dispatch`、推送到 `main` 时）运行 `scripts/update_pkgbuild.py`，按 `packages.toml` 查询上游最新稳定 Release，选择唯一匹配的 asset，更新 `pkgver`、`pkgrel=1` 和 `sha256sums`。
2. **build**：在 `archlinux:base-devel` 容器里以普通用户执行 `makepkg` 构建所有包，收集到 `site/x86_64/`。
3. **sign & repo-add**：用 Actions secret `PACKAGE_SIGNING_KEY` 中的私钥签名每个包，再用 `repo-add --include-sigs --sign` 生成签名数据库，并生成首页 `index.html`。
4. **deploy**：通过 `actions/upload-pages-artifact` + `actions/deploy-pages` 原子发布到 GitHub Pages。
5. **commit**：部署成功后，把更新后的 `PKGBUILD` 版本号提交回 `main`；如果构建或部署失败则不提交，下次定时任务会重试。

定时任务没有检测到新版本时会跳过构建和部署。推送到 `main`（例如新增包或修改 `PKGBUILD`）会强制重新构建发布。

## 添加新的 `-bin` 包

1. 新建 `packages/<包名>/PKGBUILD`。模板要求：

   - 包名以 `-bin` 结尾；
   - `pkgver`、`pkgrel`、`sha256sums` 各占一行，`sha256sums` 只包含一个值；
   - `source=(...)` 只有一个条目，使用上游 Release 的固定下载 URL；
   - 不要依赖 `patchelf` 等额外工具时，可参考 `myune_music-bin` 的包装脚本方式。

2. 在 `packages.toml` 追加配置：

   ```toml
   [[package]]
   name = "foo-bin"
   pkgbuild = "packages/foo-bin/PKGBUILD"
   upstream = "owner/foo"
   asset = "foo-*-linux-x86_64.tar.gz"
   tag_prefix = "v"
   ```

   `asset` 支持通配符 `*` 和 `{version}`（替换为去掉 `tag_prefix` 后的版本号）。

3. 本地检查并构建：

   ```bash
   python3 scripts/update_pkgbuild.py --check
   cd packages/foo-bin
   makepkg --noconfirm --syncdeps
   ```

4. 清理构建产物（`src/`、`pkg/`、下载的源码包和 `.pkg.tar.zst`），提交并推送。Actions 会自动构建并发布新包。

## 签名密钥

- 公钥：`keys/archrepo.asc`（发布到 Pages 根目录，供客户端导入）。
- 指纹：`signing-fingerprint.txt`，工作流会核对导入的私钥是否匹配。
- 私钥：仅保存在本地 `.secrets/arch-repo-signing-key.asc`（已被 `.gitignore` 忽略），并需要配置为 GitHub Actions secret：

  ```bash
  gh secret set PACKAGE_SIGNING_KEY -R sbgxtshxt/Arch-Repo \
    < .secrets/arch-repo-signing-key.asc
  ```

  当前 CI 密钥无口令、有效期约 3 年（至 2029-12-20），到期前应生成新密钥、更新公钥/指纹并重新配置 secret。建议妥善备份私钥和吊销证书，不要提交到仓库。

- 可选：配置 `UPSTREAM_TOKEN` secret（fine-grained PAT 或 classic PAT，仅需读取公开仓库 Release）以避免共享 runner 的 GitHub API 限流；不配置时使用 `github.token`。

## GitHub Pages 配置

在仓库 `Settings → Pages → Build and deployment` 中将 Source 设为 **GitHub Actions**。之后推送 `main` 或手动运行 `Publish pacman repository` workflow 即可发布。

## 本地验证流水线步骤

```bash
# 1. 检查上游版本（不改文件）
python3 scripts/update_pkgbuild.py --check

# 2. 本地构建（不检查运行时依赖）
cd packages/myune_music-bin
makepkg --noconfirm --nodeps --cleanbuild --clean
cd ../..

# 3. 查看 workflow 配置
sed -n '1,220p' .github/workflows/publish.yml
```

## 限制与注意

- GitHub Pages 站点容量约 1 GB、月流量约 100 GB（软限制）；当前每次发布只保留每个包的最新版本。
- 公开仓库连续 60 天无仓库活动时，GitHub 可能停用定时工作流；保留 `workflow_dispatch` 手动触发，并在需要时推送一次提交恢复。
- `-bin` 包直接复用上游预编译二进制；上游若更改打包目录结构、动态库布局或依赖，需要同步更新 `PKGBUILD`。
- 不建议把官方仓库已有的包用同名放入本仓库；自定义仓库通常只放 AUR 没有的小众软件。
