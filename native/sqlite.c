// SQLite pointer and lifetime boundary for Blood. All statements and decisions live in Blood.
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <limits.h>
#ifdef _WIN32
#include <winsqlite/winsqlite3.h>
#else
#include <sqlite3.h>
#endif

#define DB(h) ((sqlite3 *)(uintptr_t)(h))
#define ST(h) ((sqlite3_stmt *)(uintptr_t)(h))

static char *terminated(const uint8_t *bytes, size_t len) {
    if (len > INT_MAX || !len || memchr(bytes, 0, len)) return NULL;
    char *text = malloc(len + 1);
    if (text) { memcpy(text, bytes, len); text[len] = 0; }
    return text;
}

uint64_t zdb_open(const uint8_t *path, size_t len, int32_t readonly) {
    sqlite3 *db = NULL;
    char *name = terminated(path, len);
    if (!name) return 0;
    int flags = readonly ? SQLITE_OPEN_READONLY : SQLITE_OPEN_READWRITE | SQLITE_OPEN_CREATE;
    int rc = sqlite3_open_v2(name, &db, flags | SQLITE_OPEN_PRIVATECACHE, NULL);
    free(name);
    if (rc != SQLITE_OK) { sqlite3_close(db); return 0; }
    sqlite3_busy_timeout(db, 5000);
    sqlite3_limit(db, SQLITE_LIMIT_LENGTH, 16 * 1024 * 1024);
    sqlite3_exec(db, "PRAGMA trusted_schema=OFF; PRAGMA foreign_keys=ON", NULL, NULL, NULL);
    return (uintptr_t)db;
}

void zdb_close(uint64_t db) { sqlite3_close_v2(DB(db)); }
int32_t zdb_error(uint64_t db) { return sqlite3_errcode(DB(db)); }
int64_t zdb_changes(uint64_t db) { return sqlite3_changes(DB(db)); }

int32_t zdb_script(uint64_t db, const uint8_t *bytes, size_t len) {
    char *text = terminated(bytes, len);
    if (!text) return SQLITE_MISUSE;
    int rc = sqlite3_exec(DB(db), text, NULL, NULL, NULL);
    free(text);
    return rc;
}

uint64_t zdb_prepare(uint64_t db, const uint8_t *bytes, size_t len) {
    sqlite3_stmt *stmt = NULL;
    if (len > INT_MAX || !len || memchr(bytes, 0, len)) return 0;
    int rc = sqlite3_prepare_v2(DB(db), (const char *)bytes, (int)len, &stmt, NULL);
    return rc == SQLITE_OK ? (uintptr_t)stmt : 0;
}

void zdb_finalize(uint64_t stmt) { sqlite3_finalize(ST(stmt)); }
int32_t zdb_parameters(uint64_t stmt) { return sqlite3_bind_parameter_count(ST(stmt)); }
int32_t zdb_null(uint64_t stmt, int32_t i) { return sqlite3_bind_null(ST(stmt), i); }
int32_t zdb_int(uint64_t stmt, int32_t i, int64_t value) { return sqlite3_bind_int64(ST(stmt), i, value); }
int32_t zdb_text(uint64_t stmt, int32_t i, const uint8_t *bytes, size_t len) {
    if (len > INT_MAX) return SQLITE_TOOBIG;
    return sqlite3_bind_text(ST(stmt), i, len ? (const char *)bytes : "", (int)len, SQLITE_TRANSIENT);
}
int32_t zdb_step(uint64_t stmt) { return sqlite3_step(ST(stmt)); }
int32_t zdb_columns(uint64_t stmt) { return sqlite3_column_count(ST(stmt)); }
int32_t zdb_kind(uint64_t stmt, int32_t i) { return sqlite3_column_type(ST(stmt), i); }
int64_t zdb_read_int(uint64_t stmt, int32_t i) { return sqlite3_column_int64(ST(stmt), i); }

// Two passes keep ownership of UTF-8 buffers with Blood, even on empty strings.
int32_t zdb_read_text(uint64_t stmt, int32_t i, int32_t name, uint8_t *out, size_t cap) {
    const char *p = name ? sqlite3_column_name(ST(stmt), i) : (const char *)sqlite3_column_text(ST(stmt), i);
    if (!p) return -1;
    size_t n = name ? strlen(p) : (size_t)sqlite3_column_bytes(ST(stmt), i);
    if (n && n <= cap) memcpy(out, p, n);
    return (int32_t)n;
}

int32_t zdb_snapshot(uint64_t from, uint64_t to) {
    sqlite3_backup *copy = sqlite3_backup_init(DB(to), "main", DB(from), "main");
    if (!copy) return sqlite3_errcode(DB(to));
    int rc = sqlite3_backup_step(copy, -1);
    int finish = sqlite3_backup_finish(copy);
    return rc == SQLITE_DONE ? finish : rc;
}
