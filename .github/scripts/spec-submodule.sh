#!/usr/bin/env bash
# Спека — приватный сабмодуль spec/: читается по read-only deploy key спеки из секрета SPEC_DEPLOY_KEY (AG-0058).
#   init    — инициализировать spec/;
#   pointer — ещё и проверить, что spec/ стоит на коммите staging спеки, а не ветки задачи (spec-repo.md §6):
#             спека мержится первой, к мержу PR бэкенда указатель поднят на её staging.
# Ключ живёт только в ssh-agent этого вызова; insteadOf — только на команду git, не в глобальном конфиге.
set -euo pipefail

mode="${1:?режим: init | pointer}"
SPEC_HTTPS=https://github.com/navruzaavazova/aliment-go-spec
SPEC_SSH=git@github.com:navruzaavazova/aliment-go-spec
# Ключ хоста github.com (docs.github.com, «GitHub's SSH key fingerprints»).
GITHUB_HOST_KEY="github.com ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIOMqqnkVzrm0SdG6UOoqKLsabgH5C9okWi0dh2l9GKJl"

if [ -z "${SPEC_DEPLOY_KEY:-}" ]; then
  echo "::error::нет секрета SPEC_DEPLOY_KEY — read-only deploy key спеки (AG-0058)"
  exit 1
fi
mkdir -p ~/.ssh
echo "$GITHUB_HOST_KEY" >> ~/.ssh/known_hosts
eval "$(ssh-agent -s)" > /dev/null
trap 'ssh-agent -k > /dev/null' EXIT
echo "$SPEC_DEPLOY_KEY" | ssh-add - 2> /dev/null

git -c "url.$SPEC_SSH.insteadOf=$SPEC_HTTPS" submodule update --init

if [ "$mode" = pointer ]; then
  git -C spec fetch --quiet "$SPEC_SSH" staging
  if ! git -C spec merge-base --is-ancestor HEAD FETCH_HEAD; then
    echo "::error::spec/ на $(git -C spec rev-parse --short HEAD) — не коммит staging спеки: сначала мерж PR спеки, затем подъём указателя (spec-repo.md §6)"
    exit 1
  fi
  echo "spec/ на $(git -C spec rev-parse --short HEAD) — в staging спеки"
fi
