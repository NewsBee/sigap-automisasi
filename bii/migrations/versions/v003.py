"""Akun lokal, penugasan, persetujuan versi dan riwayat aktivitas."""
from alembic import op
revision='003'
down_revision='002'

DDL="""
CREATE TABLE IF NOT EXISTS users (
 id BIGINT PRIMARY KEY AUTO_INCREMENT, username VARCHAR(60) NOT NULL UNIQUE,
 full_name VARCHAR(120) NOT NULL, password_hash VARCHAR(255) NOT NULL, role VARCHAR(20) NOT NULL,
 companies JSON NOT NULL, enabled BOOLEAN NOT NULL DEFAULT 1, generation BIGINT NOT NULL DEFAULT 1,
 created_at DATETIME NOT NULL, last_login DATETIME
);
CREATE TABLE IF NOT EXISTS assignments (
 project_id BIGINT NOT NULL, user_id BIGINT NOT NULL, PRIMARY KEY(project_id,user_id),
 FOREIGN KEY(project_id) REFERENCES projects(id), FOREIGN KEY(user_id) REFERENCES users(id)
);
CREATE TABLE IF NOT EXISTS version_notes (
 batch_id BIGINT PRIMARY KEY, previous_id BIGINT, author_id BIGINT, reason TEXT NOT NULL,
 FOREIGN KEY(batch_id) REFERENCES batches(id), FOREIGN KEY(previous_id) REFERENCES batches(id),
 FOREIGN KEY(author_id) REFERENCES users(id)
);
CREATE TABLE IF NOT EXISTS approvals (
 id BIGINT PRIMARY KEY AUTO_INCREMENT, batch_id BIGINT NOT NULL, user_id BIGINT NOT NULL,
 approved BOOLEAN NOT NULL, fingerprint CHAR(64) NOT NULL, note TEXT NOT NULL, report JSON NOT NULL,
 created_at DATETIME NOT NULL, INDEX(batch_id,id), FOREIGN KEY(batch_id) REFERENCES batches(id),
 FOREIGN KEY(user_id) REFERENCES users(id)
);
CREATE TABLE IF NOT EXISTS activity (
 id BIGINT PRIMARY KEY AUTO_INCREMENT, user_id BIGINT NOT NULL, action VARCHAR(64) NOT NULL,
 cv VARCHAR(8), spk_id BIGINT, detail VARCHAR(500) NOT NULL, created_at DATETIME NOT NULL,
 INDEX(spk_id,id), INDEX(cv,id), FOREIGN KEY(user_id) REFERENCES users(id)
);
"""
def upgrade():
    for sql in DDL.split(';'):
        if sql.strip():op.execute(sql.strip()+' ENGINE=InnoDB')
