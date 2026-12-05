"""Snapshot integrity for the PQR-4 attestor: the only producer of evoprov.IntegrityReport.

verify_snapshot(gz_path, sidecar_sha256, workdir) performs, in one bounded-memory streaming pass:
  1. SHA-256 over the compressed bytes, compared with the REQUIRED .sha256 sidecar value;
  2. gzip inflate with CRC32/ISIZE verification (zlib wbits=31, multi-member aware), 1 MiB chunks;
  3. writes the decompressed copy to a private 0600 file in `workdir` (O_EXCL), guarded by a size cap and a free-space
     pre-check; on Linux the written pages are dropped from the page cache (posix_fadvise DONTNEED);
  4. opens it read-only + immutable and requires PRAGMA quick_check == 'ok'.
Any failure removes the decompressed copy and raises evoprov.Refusal("snapshot_integrity" | "insufficient_temp_disk").
"""
import hashlib
import os
import sqlite3
import zlib

from evoprov import IntegrityReport, Refusal

CHUNK = 1 << 20
MAX_DB_BYTES = 64 << 30


def open_ro(path, workdir=None):
    if workdir:
        os.environ["SQLITE_TMPDIR"] = workdir
    db = sqlite3.connect("file:%s?mode=ro&immutable=1" % path, uri=True)
    db.execute("PRAGMA query_only=1")
    db.execute("PRAGMA cache_size=-8192")          # 8 MiB page cache
    db.execute("PRAGMA temp_store=1")              # sorts spill to files (SQLITE_TMPDIR), not RAM
    return db


def verify_snapshot(gz, expected_sha256, workdir, quick_check=True, out_name="snapshot.db", sidecar_over="gz"):
    """sidecar_over: "gz" = SHA-256 of the compressed file (the .sha256 sidecar delivered with the snapshot); "db" = SHA-256 of
    the decompressed database as hashed at the source (the local backup copies' SHA256SUMS, made by sha256sum on the
    production host before gzip)."""
    if sidecar_over not in ("gz", "db"):
        raise ValueError("sidecar_over")
    if not isinstance(expected_sha256, str) or len(expected_sha256) != 64:
        raise Refusal("snapshot_integrity", "sidecar .sha256 missing or malformed (required)")
    gz_bytes = os.path.getsize(gz)
    st = os.statvfs(workdir)
    free = st.f_bavail * st.f_frsize
    with open(gz, "rb") as f:                       # gzip ISIZE (decompressed size mod 2^32) of the last member
        f.seek(max(0, gz_bytes - 4))
        isize = int.from_bytes(f.read(4), "little")
    est = isize if gz_bytes <= isize < (1 << 32) - (64 << 20) else 8 * gz_bytes   # implausible/wrapped: 8x fallback
    need = est + (256 << 20)
    if free < need:
        raise Refusal("insufficient_temp_disk", "free %d < need %d bytes" % (free, need))
    out = os.path.join(workdir, out_name)
    fd = os.open(out, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    h_gz, h_db = hashlib.sha256(), hashlib.sha256()
    d = zlib.decompressobj(31)
    total = 0
    try:
        with open(gz, "rb") as f:
            while True:
                c = f.read(CHUNK)
                if not c:
                    break
                h_gz.update(c)
                while c:
                    o = d.decompress(c, CHUNK)
                    c = d.unconsumed_tail
                    if o:
                        h_db.update(o)
                        os.write(fd, o)
                        total += len(o)
                        if total > MAX_DB_BYTES:
                            raise Refusal("snapshot_integrity", "decompressed size exceeds cap")
                    if d.eof:
                        rest = d.unused_data + c
                        if rest:                       # next gzip member
                            d = zlib.decompressobj(31)
                            c = rest
                        else:
                            break
            o = d.flush()
            if o:
                h_db.update(o)
                os.write(fd, o)
                total += len(o)
            if not d.eof:
                raise Refusal("snapshot_integrity", "truncated gzip stream")
        if (h_gz if sidecar_over == "gz" else h_db).hexdigest() != expected_sha256:
            raise Refusal("snapshot_integrity", "sidecar SHA-256 mismatch")
        if hasattr(os, "posix_fadvise"):
            os.fsync(fd)
            os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
        os.close(fd)
        fd = None
        qc = True
        if quick_check:
            db = open_ro(out, workdir)
            try:
                r = db.execute("PRAGMA quick_check").fetchone()[0]
            except sqlite3.DatabaseError as e:
                raise Refusal("snapshot_integrity", "sqlite: %s" % type(e).__name__)
            finally:
                db.close()
            if r != "ok":
                raise Refusal("snapshot_integrity", "quick_check not ok")
        else:
            qc = None                                  # not checked => report.verified is False
    except BaseException as e:
        if fd is not None:
            os.close(fd)
            fd = None
        if os.path.exists(out):
            os.remove(out)
        if isinstance(e, zlib.error):
            raise Refusal("snapshot_integrity", "gzip: %s" % type(e).__name__)
        raise
    return out, IntegrityReport(True, True, qc, h_gz.hexdigest(), total)
