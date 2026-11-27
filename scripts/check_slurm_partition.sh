#!/usr/bin/env bash
# Print the live partition description after checking the project's group.
set -euo pipefail

partition=${1:?Usage: check_slurm_partition.sh PARTITION}
[[ "$partition" =~ ^[A-Za-z0-9_-]+$ ]] || {
  echo "expected a single Slurm partition: $partition" >&2
  exit 2
}
description=$(scontrol show partition "$partition" -o)
groups=$(sed -n 's/.* AllowGroups=\([^ ]*\).*/\1/p' <<<"$description")
case ",$groups," in
  *,ALL,*|*,s83,*) printf '%s\n' "$description" ;;
  *) echo "partition $partition is not currently allowed for exact group s83" >&2; exit 2 ;;
esac
