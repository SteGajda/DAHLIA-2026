"""Record the projection palette without changing historical payload digests."""
from alembic import op
import sqlalchemy as sa

revision = "20261129_palette"
down_revision = "20261020_sql_access"
branch_labels = None
depends_on = None


def upgrade():
    if op.get_bind().dialect.name != "mssql":
        raise RuntimeError("Use SQL Server/Azure SQL for Alembic migrations.")
    op.add_column("experiment", sa.Column("color_palette", sa.Unicode(32), nullable=True), schema="dahlia")
    op.create_check_constraint(
        "CK_experiment_color_palette", "experiment",
        "color_palette IS NULL OR color_palette IN ('plasma', 'purp')", schema="dahlia",
    )
    # NULL remains the historical Plasma palette. Never rewrite payload_json/SHA256.


def downgrade():
    if op.get_bind().dialect.name != "mssql":
        raise RuntimeError("Use SQL Server/Azure SQL for Alembic migrations.")
    op.drop_constraint("CK_experiment_color_palette", "experiment", type_="check", schema="dahlia")
    op.drop_column("experiment", "color_palette", schema="dahlia")
