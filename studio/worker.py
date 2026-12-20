"""Run one or more independent workers against the shared PostgreSQL queue."""
import asyncio
import logging
from . import config, database, service
from .telemetry import configure

async def main():
    config.validate()
    await asyncio.to_thread(database.check_schema)
    await service.worker(asyncio.Event())

if __name__=="__main__":
    configure()
    try: asyncio.run(main())
    except KeyboardInterrupt: pass
