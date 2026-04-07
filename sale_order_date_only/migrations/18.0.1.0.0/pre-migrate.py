import logging

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    """
    Convert date_order column from timestamp (datetime) to date.
    Runs before ORM loads to avoid type mismatch errors.
    """
    _logger.info("sale_order_date_only: Altering date_order column to DATE type")
    cr.execute("""
        ALTER TABLE sale_order
        ALTER COLUMN date_order TYPE date
        USING date_order::date;
    """)
    _logger.info("sale_order_date_only: date_order column successfully converted to DATE")
