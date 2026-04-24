import logging
import logging.handlers

def init_audit_logger(logfile="/var/log/dbscanner_audit.log"):
    logger = logging.getLogger("audit")
    logger.setLevel(logging.INFO)
    handler = logging.handlers.RotatingFileHandler(
        logfile, maxBytes=2*1024*1024, backupCount=10
    )
    formatter = logging.Formatter("%(asctime)s | %(message)s")
    handler.setFormatter(formatter)
    logger.addHandler(handler)
    return logger
