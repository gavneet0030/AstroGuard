"""satellite_anomaly_intelligence"""
from alembic import op
import sqlalchemy as sa

revision = "8a6f2c91d4e7"
down_revision = "631d80c15b6b"
branch_labels = None
depends_on = None

def upgrade():
    op.create_table(
        "satellite_anomaly_events",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("channel", sa.String(32), nullable=False),
        sa.Column("norad_id", sa.Integer(), nullable=True),
        sa.Column("event_type", sa.String(100), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("severity", sa.Integer(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("telemetry", sa.JSON(), nullable=False),
        sa.Column("model_name", sa.String(120), nullable=False),
        sa.Column("prediction", sa.Integer(), nullable=False),
        sa.Column("anomaly_score", sa.Float(), nullable=False),
        sa.Column("correlation", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_satellite_anomaly_events_channel", "satellite_anomaly_events", ["channel"])
    op.create_index("ix_satellite_anomaly_events_norad_id", "satellite_anomaly_events", ["norad_id"])
    op.create_index("ix_satellite_anomaly_norad_observed", "satellite_anomaly_events", ["norad_id", "observed_at"])

def downgrade():
    op.drop_index("ix_satellite_anomaly_norad_observed", table_name="satellite_anomaly_events")
    op.drop_index("ix_satellite_anomaly_events_norad_id", table_name="satellite_anomaly_events")
    op.drop_index("ix_satellite_anomaly_events_channel", table_name="satellite_anomaly_events")
    op.drop_table("satellite_anomaly_events")