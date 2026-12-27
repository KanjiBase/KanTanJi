#!/usr/bin/env bash
# Build KanTanJi and put it on the Android phone connected by USB: the app, and the
# server it talks to (compose project kantanji-phone).
#
#   scripts/phone.sh                 the last commit: app and server
#   scripts/phone.sh --folder        the folder as it is, uncommitted work too
#   scripts/phone.sh --app-only      leave the server as it is
#   scripts/phone.sh --build-only    build the APK, touch neither phone nor server
#
# From PowerShell or cmd: scripts\phone.cmd, with the same options.
# With more phones connected, name one: ANDROID_SERIAL=<serial> scripts/phone.sh
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# A short ASCII path: the Android tools fail on longer ones and on letters like ř.
WORK=/c/Android/kantanji
SOURCE=$WORK/server
BACKUPS=$WORK/backups
LOG=$WORK/gradle.log
APK=$WORK/frontend/android/app/build/outputs/apk/release/app-release.apk
ADB=/c/Android/Sdk/platform-tools/adb.exe
PACKAGE=com.kantanji.app
DB=kantanji-phone-db-1

step() { printf '\n==> %s\n' "$*"; }
die() { printf '\nStopped: %s\n' "$*" >&2; exit 1; }

# Two runs would build in the same folder and break each other.
only_one_run() {
  local lock=$WORK/running other
  mkdir -p "$WORK"
  if ! mkdir "$lock" 2>/dev/null; then
    other="$(cat "$lock/pid" 2>/dev/null || true)"
    if [[ -z $other ]] || kill -0 "$other" 2>/dev/null; then
      die "another run is building already. If none is, delete $(cygpath -w "$lock")."
    fi
  fi
  echo $$ >"$lock/pid"
  trap "rm -rf '$lock'" EXIT
}

phone_ready() {
  "$ADB" get-state >/dev/null 2>&1 || {
    "$ADB" devices >&2
    die "one phone has to be connected by USB, with debugging allowed on it."
  }
}

# App and server are built from this one copy, so a file saved meanwhile cannot end up in only one of them.
take_source() {
  rm -rf "$SOURCE"
  mkdir -p "$SOURCE" "$BACKUPS"
  cd "$REPO"
  VERSION="$(date +%F-%H%M)-$(git rev-parse --short HEAD)"
  if [[ $folder ]]; then
    VERSION+="-folder"
    { git ls-files -z; git ls-files -z --others --exclude-standard -- backend frontend kanjibase data; } |
      while IFS= read -r -d '' file; do
        if [[ -f $file ]]; then printf '%s\0' "$file"; fi
      done | tar -cf - --null -T - | tar -xf - -C "$SOURCE"
  else
    git archive HEAD | tar -xf - -C "$SOURCE"
    local left_out
    left_out="$(git status --porcelain | wc -l)"
    if ((left_out)); then echo "$left_out uncommitted files are left out (--folder takes them too)."; fi
  fi
  echo "$VERSION"
}

query() { docker exec "$DB" sh -c 'psql -U "$POSTGRES_USER" "$POSTGRES_DB" -Atc "$1"' sh "$1"; }

# A server cannot start on a database that a newer one has migrated.
knows_database() {
  local table folder_of revision
  for table in public.alembic_version:alembic/versions kb.alembic_version:kanjibase/migrations/versions; do
    folder_of="$SOURCE/backend/${table#*:}"
    revision="$(query "select version_num from ${table%%:*}")" || die "the phone's database ($DB) does not answer. Is Docker running?"
    grep -rqE --include='*.py' "^revision\b.*=.*['\"]$revision['\"]" "$folder_of" ||
      die "the phone's database is at migration $revision, which this version does not have. Commit the work that has it, or use --folder."
  done
}

build_app() {
  local dir
  for dir in src modules plugins scripts e2e public assets; do rm -rf "$WORK/frontend/$dir"; done
  rm -rf "$WORK/data"
  mkdir -p "$WORK/frontend"
  cp -a "$SOURCE/frontend/." "$WORK/frontend/"
  cp -a "$SOURCE/data" "$WORK/data"
  echo "$VERSION" >"$WORK/COMMIT"
  # Otherwise a build that made nothing would install the previous app.
  rm -f "$APK"
  MSYS_NO_PATHCONV=1 cmd.exe /c 'C:\Android\bin\android-env.cmd C:\Android\kantanji\build2.cmd' >"$LOG" 2>&1 </dev/null ||
    { tail -n 30 "$LOG" >&2; die "the app was not built; the whole log is $LOG. Phone and server are as they were."; }
  [[ -f $APK ]] || die "the build made no APK; see $LOG."
  cp "$APK" "$BACKUPS/app-$VERSION.apk"
  echo "$BACKUPS/app-$VERSION.apk"
}

back_up() {
  DUMP="$BACKUPS/phone-before-$VERSION.dump"
  docker exec "$DB" sh -c 'pg_dump -Fc -U "$POSTGRES_USER" "$POSTGRES_DB"' >"$DUMP"
  docker exec -i "$DB" pg_restore -l <"$DUMP" >/dev/null || die "the backup $DUMP cannot be read."
  echo "$DUMP"
}

update_server() {
  docker compose -p kantanji-phone --env-file "$REPO/.env.phone" -f "$SOURCE/docker-compose.yml" \
    -f "$REPO/docker-compose.phone.yml" --profile app up -d --build
  local answer
  for _ in {1..60}; do
    # Without signing in, a working server answers 401.
    answer="$(curl -s -o /dev/null -w '%{http_code}' http://localhost:3000/api/v1/preferences || true)"
    if [[ $answer == 401 ]]; then echo "The server answers."; return; fi
    sleep 3
  done
  docker logs --tail 30 kantanji-phone-backend-1 >&2
  die "the server does not answer. The app on the phone was not changed; the data from before are in $DUMP."
}

install_app() {
  phone_ready
  "$ADB" install -r "$(cygpath -w "$APK")" ||
    die "the phone refused the app. Do not uninstall the old one: practice not synced yet would be lost."
  "$ADB" shell monkey -p "$PACKAGE" -c android.intent.category.LAUNCHER 1 >/dev/null 2>&1
  sleep 10
  "$ADB" shell pidof "$PACKAGE" >/dev/null || die "the app is installed, but closed again after starting. See: $ADB logcat -d"
  echo "Installed and running."
}

main() {
  folder='' app_only='' build_only=''
  local option
  for option in "$@"; do
    case $option in
      --folder) folder=1 ;;
      --app-only) app_only=1 ;;
      --build-only) build_only=1 ;;
      *) sed -n '2,/^set /{/^#/s/^# \{0,1\}//p}' "${BASH_SOURCE[0]}"; [[ $option == --help ]] && exit 0 || exit 2 ;;
    esac
  done

  only_one_run
  if [[ ! $build_only ]]; then phone_ready; fi
  step "Taking the source"
  take_source
  if [[ ! $build_only && ! $app_only ]]; then knows_database; fi

  step "Building the app, 6 to 7 minutes (log: $LOG)"
  build_app
  if [[ $build_only ]]; then exit 0; fi

  if [[ ! $app_only ]]; then
    step "Backing up the phone's data"
    back_up
    step "Updating the server"
    update_server
  fi

  step "Installing on the phone"
  install_app
}

# Read whole before it runs, so editing the script during a build does no harm.
main "$@"; exit
