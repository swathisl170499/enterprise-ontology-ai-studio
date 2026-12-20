"""Structured application logging without request bodies or credentials."""
import json
import logging
from datetime import datetime,timezone

class JsonFormatter(logging.Formatter):
    def format(self,record):
        data={"time":datetime.now(timezone.utc).isoformat(),"level":record.levelname,
              "logger":record.name,"message":record.getMessage()}
        for field in ("request_id","method","status","duration_ms"):
            if hasattr(record,field): data[field]=getattr(record,field)
        return json.dumps(data,default=str)

def configure():
    logger=logging.getLogger("studio")
    if not any(getattr(h,"studio_handler",False) for h in logger.handlers):
        handler=logging.StreamHandler()
        handler.studio_handler=True
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate=False
