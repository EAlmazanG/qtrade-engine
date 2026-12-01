#!/bin/sh
set -eu

if [ "$#" -ne 5 ]; then
  echo "Usage: sh scripts/evaluate_holdout.sh IMAGE CANDIDATE_JSON HOLDOUT_FILE SOURCE_FORMAT LEDGER_DIR" >&2
  exit 2
fi

image=$1
candidate=$(realpath "$2")
sample=$(realpath "$3")
source_format=$4
ledger=$(realpath "$5")
case $source_format in
  kraken-ohlcvt|kraken-ohlc-rest|us-equity-session|us-equity-series) ;;
  *) echo "Unsupported source format" >&2; exit 2 ;;
esac
case $candidate$sample$ledger in
  *,*) echo "Input paths cannot contain commas" >&2; exit 2 ;;
esac
test -f "$candidate" && test -f "$sample" && test -d "$ledger" || exit 2

exec docker run --pull=never --rm --network none --read-only --cap-drop ALL \
  --tmpfs /tmp:rw,noexec,nosuid,nodev,size=32m,mode=1777 \
  --security-opt no-new-privileges --user "$(id -u):$(id -g)" \
  --mount "type=bind,src=$candidate,dst=/evaluation/candidate,readonly" \
  --mount "type=bind,src=$sample,dst=/evaluation/sample,readonly" \
  --mount "type=bind,src=$ledger,dst=/receipts" \
  -- "$image" /opt/venv/bin/python -m qtrade_research.experiments evaluate \
  --candidate /evaluation/candidate --data /evaluation/sample --source-format "$source_format" \
  --ledger /receipts/evaluations.sqlite3
