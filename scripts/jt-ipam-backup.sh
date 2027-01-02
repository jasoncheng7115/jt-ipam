#!/bin/bash
# =============================================================================
# jt-ipam backup script
#
# Backup contents:
#   1. PostgreSQL: pg_dump -Fc (all data + alembic_version)
#   2. /etc/jt-ipam/backend.env       — SECRET_KEY/ENCRYPTION_KEY
#   3. /etc/jt-ipam/tls/              — self-signed certs (if TLS_MODE=direct)
#   4. uploaded files (floor plans etc.)
#
# Encryption (2026-10-09): when a backup passphrase is set (System settings → Backup encryption),
# the dated directory is packed and encrypted into jt-ipam-<date>.jtbak and the plain copy is
# removed -- the dump and the key that decrypts its secrets no longer sit side by side in the
# clear. Decrypt: python3 /opt/jt-ipam/backend/app/services/backup_crypt.py decrypt <file> --out <dir>
#
# Run daily by jt-ipam-backup.timer. Retained for RETENTION_DAYS days; older ones auto-deleted.
#
# Every run, success or failure, writes $BACKUP_DIR/last-run (key=value lines, readable by
# the jtipam user) so the System diagnostics page can say whether backups work and why not.
# A run that fails used to leave only an empty dated directory and a line in the journal,
# which the backend cannot read: backups failed for weeks on a real site without anyone
# noticing.
#
# Security:
#   - Output files 0600; directories 0700
#   - The whole /var/backups/jt-ipam/ should be pushed off-site encrypted via ssh/s3
# =============================================================================

set -euo pipefail

BACKUP_DIR="${BACKUP_DIR:-/var/backups/jt-ipam}"
RETENTION_DAYS="${RETENTION_DAYS:-14}"
ENV_FILE="${ENV_FILE:-/etc/jt-ipam/backend.env}"
TLS_DIR="${TLS_DIR:-/etc/jt-ipam/tls}"
STATUS_FILE="$BACKUP_DIR/last-run"
APP_DIR="${APP_DIR:-/opt/jt-ipam/backend}"
ERR_FILE=""
TARGET_DIR=""
DUMP_SIZE=""
ENCRYPTED=0

# Previous successful run (kept when this one fails, so "last good backup" survives a failure)
LAST_SUCCESS=""
if [[ -r "$STATUS_FILE" ]]; then
    LAST_SUCCESS="$(sed -n 's/^last_success_at=//p' "$STATUS_FILE" | head -1)"
fi

write_status() {
    local status="$1" code="$2" now err=""
    now="$(date -Iseconds)"
    if [[ "$status" == "ok" ]]; then
        LAST_SUCCESS="$now"
    elif [[ -n "$ERR_FILE" && -s "$ERR_FILE" ]]; then
        # The last meaningful line from pg_dump etc., on one line (the file is key=value)
        err="$(grep -v '^\s*$' "$ERR_FILE" | grep -v '^pg_dump: detail:' | tail -1 | tr -d '\r' | cut -c1-500)"
    fi
    [[ -d "$BACKUP_DIR" ]] || return 0
    {
        echo "status=$status"
        echo "finished_at=$now"
        echo "exit_code=$code"
        echo "last_success_at=$LAST_SUCCESS"
        echo "dump_size=$DUMP_SIZE"
        echo "encrypted=$ENCRYPTED"
        echo "error=$err"
        # Size of the whole backup dir: the dated subdirectories are root-only (0700), so the backend
        # (jtipam) cannot measure them; System check's storage usage reads this line instead
        echo "total_bytes=$(du -sb "$BACKUP_DIR" 2>/dev/null | cut -f1)"
    } > "$STATUS_FILE.tmp"
    chgrp jtipam "$STATUS_FILE.tmp" 2>/dev/null || true
    chmod 0640 "$STATUS_FILE.tmp"
    mv -f "$STATUS_FILE.tmp" "$STATUS_FILE"
}

on_exit() {
    local code=$?
    if [[ $code -ne 0 ]]; then
        if [[ -n "$ERR_FILE" ]] && grep -q 'permission denied for table' "$ERR_FILE" 2>/dev/null; then
            local tbl
            tbl="$(grep -o 'permission denied for table [A-Za-z0-9_.]*' "$ERR_FILE" | tail -1 | awk '{print $NF}')"
            echo "HINT: table $tbl is not owned by the jt-ipam database role, so pg_dump cannot read it." >&2
            echo "      If it is a leftover copy, either drop it or give it to the app role, e.g.:" >&2
            echo "      sudo -u postgres psql -d ${PG_DB:-jt_ipam} -c 'ALTER TABLE public.$tbl OWNER TO ${PG_USER:-jt_ipam}'" >&2
        fi
        write_status fail "$code"
        # A failed run must not leave an empty dated directory behind: it looks like a backup
        if [[ -n "$TARGET_DIR" && -d "$TARGET_DIR" ]]; then
            rm -f "$TARGET_DIR"/*.partial
            rmdir "$TARGET_DIR" 2>/dev/null || true
        fi
        echo "[$(date -Iseconds)] backup FAILED (exit $code)" >&2
    fi
    [[ -n "$ERR_FILE" ]] && rm -f "$ERR_FILE"
}
trap on_exit EXIT

ERR_FILE="$(mktemp)"

if [[ ! -r "$ENV_FILE" ]]; then
    echo "FATAL: cannot read $ENV_FILE" | tee -a "$ERR_FILE" >&2
    exit 1
fi

# shellcheck disable=SC1090
set -a; source <(grep -E '^(POSTGRES_|PG)' "$ENV_FILE"); set +a

PG_DB="${POSTGRES_DB:-jt_ipam}"
PG_USER="${POSTGRES_USER:-jt_ipam}"
PG_HOST="${POSTGRES_HOST:-127.0.0.1}"
PG_PORT="${POSTGRES_PORT:-5432}"

DATE_STAMP="$(date +%F)"
TARGET_DIR="$BACKUP_DIR/$DATE_STAMP"

# Owned by root: this script writes here as root, so nobody else may be able to replace a path in it
# with a link. The jtipam group may list it and read last-run (System diagnostics).
install -d -m 0750 -o root -g jtipam "$BACKUP_DIR" 2>/dev/null || \
  install -d -m 0700 "$BACKUP_DIR"
if [[ -L "$TARGET_DIR" ]]; then
    echo "FATAL: $TARGET_DIR is a symbolic link" | tee -a "$ERR_FILE" >&2
    TARGET_DIR=""
    exit 1
fi
install -d -m 0700 "$TARGET_DIR"

echo "[$(date -Iseconds)] backup starting → $TARGET_DIR"

# ── 1. pg_dump ──
# Write to a temporary name and rename on success: a failed run later the same day
# (for example the backup an upgrade takes) must not truncate the good dump from 03:30.
DUMP_FILE="$TARGET_DIR/jt-ipam-${DATE_STAMP}.dump"
# stderr goes to a file first (synchronously, so the exit trap can quote it), then to the journal
if ! PGPASSWORD="${POSTGRES_PASSWORD:-}" pg_dump \
    -h "$PG_HOST" -p "$PG_PORT" -U "$PG_USER" \
    -Fc --no-owner --no-acl \
    -f "$DUMP_FILE.partial" "$PG_DB" 2>>"$ERR_FILE"; then
    cat "$ERR_FILE" >&2
    exit 1
fi
[[ -s "$ERR_FILE" ]] && cat "$ERR_FILE" >&2
mv -f "$DUMP_FILE.partial" "$DUMP_FILE"
chmod 0600 "$DUMP_FILE"
DUMP_SIZE="$(du -h "$DUMP_FILE" | awk '{print $1}')"
echo "  pg_dump: $DUMP_SIZE"

# ── 2. env ──
cp -p "$ENV_FILE" "$TARGET_DIR/backend.env"
chmod 0600 "$TARGET_DIR/backend.env"

# ── 3. TLS certs (if present) ──
if [[ -d "$TLS_DIR" ]]; then
    tar -czf "$TARGET_DIR/tls.tar.gz" -C "$(dirname "$TLS_DIR")" "$(basename "$TLS_DIR")" 2>/dev/null
    chmod 0600 "$TARGET_DIR/tls.tar.gz"
fi

# ── 3b. Uploaded files (data-center floor plans, etc.); stored on filesystem, must be backed up together for a full restore ──
UPLOAD_DIR="${UPLOAD_DIR:-/var/lib/jt-ipam/uploads}"
if [[ -d "$UPLOAD_DIR" ]]; then
    tar -czf "$TARGET_DIR/uploads.tar.gz" -C "$(dirname "$UPLOAD_DIR")" "$(basename "$UPLOAD_DIR")" 2>/dev/null
    chmod 0600 "$TARGET_DIR/uploads.tar.gz"
    echo "  uploads: $(du -h "$TARGET_DIR/uploads.tar.gz" 2>/dev/null | awk '{print $1}')"
fi

# ── 4. Encrypt (when a backup passphrase is set in the web UI) ──
# exit 0 = encrypted (plain directory removed), 3 = no passphrase set (stay plain; the diagnostics
# page warns), anything else = failure: keep the plain copy and fail this run so it is noticed.
# The application never runs as root, only as the account of the service: it gets the
# packed backup on stdin and returns the encrypted one on stdout; root only reads and writes the files.
as_app_owner() {
    local owner home
    owner="$(stat -c %U "$APP_DIR")"
    # since 1.0.47 the program directory belongs to root: the account is the one the backend runs as
    if [[ "$owner" == root ]]; then
        owner="$(systemctl show -p User --value jt-ipam-backend.service 2>/dev/null || true)"
        if [[ -z "$owner" || "$owner" == root ]]; then owner=jtipam; fi
        id -u "$owner" >/dev/null 2>&1 || owner=root
    fi
    if [[ $(id -u) -eq 0 && "$owner" != root && "$owner" != UNKNOWN ]]; then
        # HOME must follow: with root's, the database driver looks in /root/.postgresql and is refused
        home="$(getent passwd "$owner" | cut -d: -f6)"
        setpriv --reuid="$owner" --regid="$(id -g "$owner")" --init-groups -- env HOME="${home:-/}" "$@"
    else
        "$@"
    fi
}
if [[ -x "$APP_DIR/.venv/bin/python" ]]; then
    ENC_FILE="$BACKUP_DIR/jt-ipam-${DATE_STAMP}.jtbak"
    rm -f "$ENC_FILE.partial"
    set +e
    ( umask 077; cd "$APP_DIR" && tar -C "$BACKUP_DIR" -cf - "$DATE_STAMP" | as_app_owner env PYTHONDONTWRITEBYTECODE=1 bash -c \
        "set -a; source '$ENV_FILE'; set +a; exec .venv/bin/python -m app.cli.backup_encrypt --stdin '$DATE_STAMP'" \
        > "$ENC_FILE.partial" 2>>"$ERR_FILE"
      rc=("${PIPESTATUS[@]}")
      # "no passphrase" ends before reading everything, so tar may have failed with a broken pipe: that is fine
      [[ ${rc[1]} -eq 0 && ${rc[0]} -ne 0 ]] && exit 90
      exit "${rc[1]}" )
    ENC_RC=$?
    set -e
    # the plain copy is removed below: only when the encrypted one has really reached the disk
    if [[ $ENC_RC -eq 0 ]] && ! sync "$ENC_FILE.partial" 2>>"$ERR_FILE"; then ENC_RC=91; fi
    if [[ $ENC_RC -eq 0 ]]; then
        mv -f "$ENC_FILE.partial" "$ENC_FILE"
        rm -rf "$TARGET_DIR"
        ENCRYPTED=1
        TARGET_DIR=""          # gone; nothing for the failure trap to clean up
        echo "  encrypted: $ENC_FILE"
    else
        rm -f "$ENC_FILE.partial"
    fi
    if [[ $ENC_RC -eq 0 ]]; then
        :
    elif [[ $ENC_RC -ne 3 ]]; then
        # say why: the last line that is not tar complaining about the closed pipe
        ENC_WHY="$(grep -v "^tar: " "$ERR_FILE" | tail -n 1 | cut -c1-200)"
        echo "backup encryption failed (exit $ENC_RC${ENC_WHY:+: $ENC_WHY}); the plain copy was kept" | tee -a "$ERR_FILE" >&2
        exit 1
    fi
fi

# ── 5. Prune expired backups (plain dated directories and encrypted files) ──
find "$BACKUP_DIR" -mindepth 1 -maxdepth 1 \( -type d -o -name '*.jtbak' \) -mtime "+$RETENTION_DAYS" -exec rm -rf {} +

write_status ok 0
echo "[$(date -Iseconds)] backup OK"
