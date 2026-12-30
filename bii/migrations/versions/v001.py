"""Data kerja, revisi dan inventaris awal BII."""
from alembic import op

revision='001'
down_revision=None

DDL = """
CREATE TABLE IF NOT EXISTS companies (
 code VARCHAR(8) PRIMARY KEY, name VARCHAR(100) NOT NULL, list_version BIGINT NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS spk (
 id BIGINT PRIMARY KEY AUTO_INCREMENT, cv VARCHAR(8) NOT NULL, external_id VARCHAR(100),
 number VARCHAR(160) NOT NULL, number_key VARCHAR(160) NOT NULL, issued DATE NOT NULL,
 job VARCHAR(600) NOT NULL, location VARCHAR(600) NOT NULL, supervisor VARCHAR(250) NOT NULL,
 status VARCHAR(100) NOT NULL, verified VARCHAR(60) NOT NULL DEFAULT '', listed BOOLEAN NOT NULL,
 UNIQUE(cv,external_id), UNIQUE(cv,number_key), INDEX(cv,listed,issued),
 FOREIGN KEY(cv) REFERENCES companies(code)
);
CREATE TABLE IF NOT EXISTS spk_imports (
 id BIGINT PRIMARY KEY AUTO_INCREMENT, cv VARCHAR(8) NOT NULL, list_version BIGINT NOT NULL,
 imported_at DATETIME NOT NULL, source VARCHAR(255) NOT NULL, mode VARCHAR(20) NOT NULL,
 summary JSON NOT NULL, changes JSON NOT NULL, UNIQUE(cv,list_version),
 FOREIGN KEY(cv) REFERENCES companies(code)
);
CREATE TABLE IF NOT EXISTS price_books (
 id INT PRIMARY KEY, version VARCHAR(64) NOT NULL, source VARCHAR(255) NOT NULL, sheets JSON NOT NULL
);
CREATE TABLE IF NOT EXISTS price_items (
 id VARCHAR(64) PRIMARY KEY, position_no INT NOT NULL UNIQUE, price DECIMAL(28,8) NOT NULL,
 unit VARCHAR(80) NOT NULL, details JSON NOT NULL
);
CREATE TABLE IF NOT EXISTS price_versions (
 id BIGINT PRIMARY KEY AUTO_INCREMENT, item_id VARCHAR(64) NOT NULL, book_version VARCHAR(64) NOT NULL,
 changed_at DATETIME NOT NULL, price DECIMAL(28,8) NOT NULL, unit VARCHAR(80) NOT NULL,
 FOREIGN KEY(item_id) REFERENCES price_items(id), UNIQUE(item_id,book_version)
);
CREATE TABLE IF NOT EXISTS projects (
 id BIGINT PRIMARY KEY AUTO_INCREMENT, spk_id BIGINT NOT NULL UNIQUE, path VARCHAR(240) NOT NULL UNIQUE,
 active_rab BIGINT NULL, FOREIGN KEY(spk_id) REFERENCES spk(id)
);
CREATE TABLE IF NOT EXISTS batches (
 id BIGINT PRIMARY KEY AUTO_INCREMENT, source_key CHAR(64) NOT NULL UNIQUE, project_id BIGINT NULL,
 prefix VARCHAR(24) NOT NULL, folder TEXT NOT NULL, feature VARCHAR(32) NOT NULL,
 occurred DATETIME NOT NULL, cv VARCHAR(8), spk_number VARCHAR(160), letter_number VARCHAR(160),
 location TEXT, job TEXT, reason TEXT NOT NULL, folder_rel VARCHAR(400) NOT NULL UNIQUE,
 register_info JSON, INDEX(project_id,occurred), FOREIGN KEY(project_id) REFERENCES projects(id)
);
CREATE TABLE IF NOT EXISTS documents (
 id BIGINT PRIMARY KEY AUTO_INCREMENT, batch_id BIGINT NOT NULL, kind VARCHAR(32) NOT NULL,
 path TEXT NOT NULL, source_name TEXT NOT NULL, sha256 CHAR(64) NOT NULL, size_bytes BIGINT NOT NULL,
 INDEX(sha256), FOREIGN KEY(batch_id) REFERENCES batches(id)
);
CREATE TABLE IF NOT EXISTS rab_versions (
 id BIGINT PRIMARY KEY AUTO_INCREMENT, batch_id BIGINT NOT NULL UNIQUE, project_id BIGINT NULL,
 amount BIGINT, data_raw JSON NOT NULL, draft JSON, valid BOOLEAN NOT NULL,
 FOREIGN KEY(batch_id) REFERENCES batches(id), FOREIGN KEY(project_id) REFERENCES projects(id)
);
CREATE TABLE IF NOT EXISTS rab_items (
 version_id BIGINT NOT NULL, position_no INT NOT NULL, label TEXT NOT NULL, unit VARCHAR(100) NOT NULL,
 volume DECIMAL(28,8) NOT NULL, price DECIMAL(28,8) NOT NULL, amount DECIMAL(28,8) NOT NULL,
 PRIMARY KEY(version_id,position_no), FOREIGN KEY(version_id) REFERENCES rab_versions(id)
);
CREATE TABLE IF NOT EXISTS legacy_files (
 source_key CHAR(64) PRIMARY KEY, prefix VARCHAR(24) NOT NULL, path TEXT NOT NULL,
 sha256 CHAR(64) NOT NULL, size_bytes BIGINT NOT NULL, classification VARCHAR(32) NOT NULL
);
"""

def upgrade():
    for sql in DDL.split(';'):
        if sql.strip():op.execute(sql.strip()+' ENGINE=InnoDB')
