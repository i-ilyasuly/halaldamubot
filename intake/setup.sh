#!/usr/bin/env bash
# Қабылдау терезесін (halal-intake) Google Cloud-та ашу мен жүргізу. Түсіндірмесі: ортақ мидағы 11-құжат.
#   bash intake/setup.sh <қадам>     Әр қадамды қайта іске қосуға болады: бары екінші рет жасалмайды, ештеңе өшірілмейді.
#
#   test                       сынақтар (алдымен осы)
#   buckets                    екі бакет: түпнұсқа жабық, көрсетілетіні ашық
#   account                    қызмет аккаунты мен оның үш рөлі
#   secrets                    INTAKE_KEY, INTAKE_ADMIN_KEY (мәні экранға шықпайды)
#   trigger                    halal-intake деплой триггері, бірінші деплой
#   ignore                     қосымша серверінің триггері intake/ өзгерісін елемейтін болады
#   health                     қызмет тірі ме, есігі жабық па
#   load <json> <zip>          паспорттарды жіберу: json қалтасы, сурет zip-терінің қалтасы
#   pasport <арг...>                  паспортты тексеру және HTML/zip дайындау (INTAKE_GEMINI_API_KEY болса decision-2 QC қосылады)
#   tekseru <қадам> <толық жол> ...   паспортты тексеру құралы (intake/tekseru.py): салыстыр, сурет, qc, парақ, дайында
#   send <жұмыс қалтасы> <кілт> ...   тексеріліп, «дайында»-дан өткен паспорттарды жіберу
#   approve <кілт> [кілт...]   жариялау (тек тексерістен өткен кілттер)
#   audit [кілт...]            жарияланғанын тексеру, тек оқиды
#   radar [scan|seed|preview|remote]  ҚМДБ жаңару радары (Firestore + 14-құжат)
#   backup                     Firestore-дың күнделікті сақтық көшірмесі
set -euo pipefail
P=momyn-t1; R=us-central1; ORIG=momyn-t1-org-originals; PUB=momyn-t1-org-photos
SA="halal-intake@$P.iam.gserviceaccount.com"; BRANCH=claude/gracious-lovelace-bvwbi6; OLD=halal-mobile-api-test-deploy
VENV="${VENV:-/tmp/halal-intake-venv}"; PY="$VENV/bin/python"
cd "$(dirname "$0")"

have() { "$@" >/dev/null 2>&1; }
say() { printf '\n== %s\n' "$*"; }
url() { gcloud functions describe halal-intake --v2 --project=$P --region=$R --format='value(serviceConfig.uri)'; }
secret() { gcloud secrets versions access latest --secret="$1" --project=$P; }
venv() { [ -x "$PY" ] || { python3 -m venv "$VENV"; "$PY" -m pip install -q -r requirements.txt; }; }

step="${1:-}"; [ $# -gt 0 ] && shift
case "$step" in
  test)
    venv; git log -1 --oneline; "$PY" -m unittest test_intake 2>&1 | tail -3 ;;

  buckets)
    have gcloud storage buckets describe "gs://$ORIG" || gcloud storage buckets create "gs://$ORIG" --project=$P --location=$R --uniform-bucket-level-access --public-access-prevention --soft-delete-duration=30d
    have gcloud storage buckets describe "gs://$PUB" || gcloud storage buckets create "gs://$PUB" --project=$P --location=$R --uniform-bucket-level-access
    # legacyObjectReader: сілтемесін білген адам суретті ашады, бірақ бакеттің тізімін көре алмайды
    gcloud storage buckets add-iam-policy-binding "gs://$PUB" --member=allUsers --role=roles/storage.legacyObjectReader >/dev/null
    say "дайын: $ORIG (жабық), $PUB (ашық)" ;;

  account)
    have gcloud iam service-accounts describe "$SA" --project=$P || gcloud iam service-accounts create halal-intake --project=$P --display-name="Halal intake window"
    gcloud projects add-iam-policy-binding $P --member="serviceAccount:$SA" --role=roles/datastore.user --condition=None >/dev/null
    for b in "$ORIG" "$PUB"; do gcloud storage buckets add-iam-policy-binding "gs://$b" --member="serviceAccount:$SA" --role=roles/storage.objectAdmin >/dev/null; done
    say "дайын: $SA (Firestore + екі бакет, басқа ештеңе)" ;;

  secrets)
    for s in INTAKE_KEY INTAKE_ADMIN_KEY; do
      have gcloud secrets describe $s --project=$P || openssl rand -hex 32 | tr -d '\n' | gcloud secrets create $s --project=$P --replication-policy=automatic --data-file=-
      gcloud secrets add-iam-policy-binding $s --project=$P --member="serviceAccount:$SA" --role=roles/secretmanager.secretAccessor >/dev/null
      say "дайын: $s"
    done ;;

  trigger)
    build_sa="$(gcloud builds triggers describe $OLD --project=$P --format='value(serviceAccount)')"
    say "деплойды жүргізетін аккаунт: $build_sa"
    gcloud iam service-accounts add-iam-policy-binding "$SA" --project=$P --member="serviceAccount:${build_sa##*/}" --role=roles/iam.serviceAccountUser >/dev/null
    have gcloud builds triggers describe halal-intake-deploy --project=$P || gcloud builds triggers create github --project=$P --name=halal-intake-deploy \
      --repo-owner=i-ilyasuly --repo-name=halaldamubot --branch-pattern="^$BRANCH\$" --build-config=cloudbuild-intake.yaml \
      --included-files='intake/**,cloudbuild-intake.yaml' --service-account="$build_sa"
    gcloud builds triggers run halal-intake-deploy --project=$P --branch="$BRANCH"
    say "деплой басталды: gcloud builds list --project=$P --limit=3" ;;

  ignore)
    f="$(mktemp -d)/trigger.yaml"; gcloud alpha builds triggers export $OLD --project=$P --destination="$f"; cp "$f" "$f.bak"
    if grep -q 'intake/\*\*' "$f"; then say "бұрыннан бар"; exit 0; fi
    if grep -q '^ignoredFiles:' "$f"; then sed -i "/^ignoredFiles:/a - intake/**\n- cloudbuild-intake.yaml" "$f"; else printf 'ignoredFiles:\n- intake/**\n- cloudbuild-intake.yaml\n' >> "$f"; fi
    diff "$f.bak" "$f" || true
    gcloud alpha builds triggers import --project=$P --source="$f"; say "дайын; ескісі: $f.bak" ;;

  health)
    u="$(url)"; echo "адресі: $u"; curl -s "$u/health"; echo
    printf 'кілтсіз (401 болуы керек): '; curl -s -o /dev/null -w '%{http_code}\n' "$u/status"
    printf 'жабық бакет (403 болуы керек): '; curl -s -o /dev/null -w '%{http_code}\n' "https://storage.googleapis.com/$ORIG/x"
    printf 'ашық бакеттің тізімі (401 не 403 болуы керек): '; curl -s -o /dev/null -w '%{http_code}\n' "https://storage.googleapis.com/$PUB" ;;

  load)
    [ $# -eq 2 ] || { echo "load <json қалтасы> <zip қалтасы>"; exit 2; }
    json="$(cd "$OLDPWD" && cd "$1" && pwd)"; zips="$(cd "$OLDPWD" && cd "$2" && pwd)"; venv
    INTAKE_URL="$(url)"; INTAKE_KEY="$(secret INTAKE_KEY)"; export INTAKE_URL INTAKE_KEY
    for j in "$json"/*.json; do
      k="$(basename "$j" .json)"; d="$(mktemp -d)"
      "$PY" -c 'import glob,sys,zipfile; [zipfile.ZipFile(z).extractall(sys.argv[2]) for z in glob.glob(sys.argv[1])]' "$zips/${k}_*.zip" "$d"
      "$PY" pasport.py --жіберу "$j" "$d" | grep -v '^ЕСКЕРТУ' || true
    done ;;

  pasport)
    dir="$(pwd)"; venv
    if [ -z "${INTAKE_GEMINI_API_KEY:-}" ] && have gcloud; then
      INTAKE_GEMINI_API_KEY="$(secret INTAKE_GEMINI_API_KEY 2>/dev/null || true)"
      [ -n "$INTAKE_GEMINI_API_KEY" ] && export INTAKE_GEMINI_API_KEY
    fi
    (cd "$OLDPWD" && "$PY" "$dir/pasport.py" "$@") ;;

  tekseru)
    venv
    if [ -z "${INTAKE_GEMINI_API_KEY:-}" ] && have gcloud; then
      INTAKE_GEMINI_API_KEY="$(secret INTAKE_GEMINI_API_KEY 2>/dev/null || true)"
      [ -n "$INTAKE_GEMINI_API_KEY" ] && export INTAKE_GEMINI_API_KEY
    fi
    "$PY" tekseru.py "$@" ;;

  send)
    [ $# -ge 2 ] || { echo "send <жұмыс қалтасы> <кілт> [кілт...]"; exit 2; }
    w="$(cd "$OLDPWD" && cd "$1" && pwd)"; shift; venv
    INTAKE_URL="$(url)"; INTAKE_KEY="$(secret INTAKE_KEY)"; export INTAKE_URL INTAKE_KEY
    for k in "$@"; do "$PY" pasport.py --жіберу "$w/дайын/$k.json" "$w/ph/$k" | grep -v '^ЕСКЕРТУ' || true; done ;;

  approve)
    [ $# -gt 0 ] || { echo "approve <кілт> [кілт...]"; exit 2; }
    u="$(url)"; admin="$(secret INTAKE_ADMIN_KEY)"
    for k in "$@"; do printf '%s: ' "$k"; curl -s -X POST -d '' -H "X-Intake-Admin-Key: $admin" "$u/approve?org=$k&by=Antigravity"; echo; done ;;

  audit)
    venv; GOOGLE_CLOUD_PROJECT=$P ORIGINALS_BUCKET=$ORIG PUBLIC_BUCKET=$PUB "$PY" audit.py "$@" ;;

  radar)
    if [ "${1:-}" = "remote" ]; then
      shift
      u="$(url)"; admin="$(secret INTAKE_ADMIN_KEY)"
      body="${1:-{}}"
      curl -sf -X POST -H "X-Intake-Admin-Key: $admin" -H "Content-Type: application/json" -d "$body" "$u/radar"; echo
    elif [ "${1:-}" = "seed-remote" ]; then
      shift
      [ $# -ge 1 ] || { echo "radar seed-remote <queue.csv> [qmdb_queue.csv] [doc_id]"; exit 2; }
      q_csv="$1"; qm_csv="${2:-}"; doc_id="${3:-}"
      u="$(url)"; admin="$(secret INTAKE_ADMIN_KEY)"; tmp="$(mktemp)"
      trap 'rm -f "$tmp"' EXIT
      python3 -c 'import json,sys,radar; ids,brands=radar.parse_queue_baseline(sys.argv[1], sys.argv[2] or None); json.dump({"doc_id": sys.argv[3], "seed": {"baseline_ids": ids, "baseline_brands": brands}}, open(sys.argv[4],"w",encoding="utf-8"), ensure_ascii=False)' "$q_csv" "$qm_csv" "$doc_id" "$tmp"
      curl -sf -X POST -H "X-Intake-Admin-Key: $admin" -H "Content-Type: application/json" --data-binary "@$tmp" "$u/radar"; echo
    else
      venv; GOOGLE_CLOUD_PROJECT=$P ORIGINALS_BUCKET=$ORIG PUBLIC_BUCKET=$PUB "$PY" radar.py "$@"
    fi ;;

  backup)
    got="$(gcloud firestore backups schedules list --project=$P --database='(default)' --format='value(name)')"
    if [ -n "$got" ]; then say "кесте бұрыннан бар: $got"; else gcloud firestore backups schedules create --project=$P --database='(default)' --recurrence=daily --retention=7d; fi ;;

  *) sed -n '2,19p' "$(basename "$0")"; exit 2 ;;
esac
