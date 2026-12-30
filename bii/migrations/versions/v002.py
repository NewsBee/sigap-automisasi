"""Catatan manual input SIGAP untuk satu versi PDF gabungan."""
from alembic import op

revision='002'
down_revision='001'


def upgrade():
    op.execute('''CREATE TABLE IF NOT EXISTS project_input_events (
        id BIGINT PRIMARY KEY AUTO_INCREMENT,
        batch_id BIGINT NOT NULL,
        recorded BOOLEAN NOT NULL,
        created_at DATETIME NOT NULL,
        INDEX(batch_id,id),
        FOREIGN KEY(batch_id) REFERENCES batches(id)
    ) ENGINE=InnoDB''')
